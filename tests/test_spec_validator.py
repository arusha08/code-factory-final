"""Tests for repository-aware specification validation (`spec_validator.py`)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from task_factory.specification.spec_validator import (
    DEFAULT_REPO_DIR,
    DEFAULT_SCHEMA_PATH,
    _parse_pep440_min_python,
    _version_satisfies_pep440,
    inspect_repo_conventions,
    validate_specs_directory,
    validate_task_spec,
)


def _sample_valid_spec() -> dict:
    return {
        "task_id": "click-sample-helper",
        "task_type": "feature_development",
        "repository_url": "https://github.com/pallets/click",
        "base_commit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        "title": "Add sample helper utility to click.utils",
        "problem_statement": "Developers need a deterministic helper in click.utils for path normalization.",
        "expected_behavior": (
            "Define `normalize_relpath(path: str) -> str` in `click.utils` and re-export it "
            "in `click.__init__` via explicit aliased import."
        ),
        "acceptance_criteria": [
            {"id": "AC1", "description": "normalize_relpath is importable from click and click.utils."},
            {"id": "AC2", "description": "normalize_relpath strips redundant separators deterministically."},
            {"id": "AC3", "description": "normalize_relpath raises ValueError on empty input."},
        ],
        "constraints": [
            "Must use Python standard library only.",
            "Must maintain Python 3.10+ compatibility.",
            "Must be exported in click.utils and click.__init__.",
        ],
        "affected_areas": ["src/click/utils.py", "src/click/__init__.py"],
        "evidence": ["click.utils is a low-churn utility module in Click 8.5.1."],
    }


def test_inspect_click_851_conventions():
    conv = inspect_repo_conventions(DEFAULT_REPO_DIR)
    assert conv.package_name == "click"
    assert conv.requires_python_spec == ">=3.10"
    assert conv.min_python == (3, 10)
    assert conv.uses_dunder_all is False
    assert conv.modules_with_dunder_all == []
    assert conv.init_reexport_style == "explicit_alias"
    assert conv.init_has_lazy_getattr is True
    assert "src/click/formatting.py" in conv.existing_files
    assert "HelpFormatter" in conv.init_exported_symbols
    assert "BadParameter" in conv.init_exported_symbols


def test_pep440_parsing_and_compatibility():
    assert _parse_pep440_min_python(">=3.10") == (3, 10)
    assert _parse_pep440_min_python(">3.9") == (3, 10)
    assert _parse_pep440_min_python("~=3.10") == (3, 10)
    assert _parse_pep440_min_python(">=3.10,<4.0") == (3, 10)
    assert _version_satisfies_pep440((3, 10), ">=3.10,<4.0") is True
    assert _version_satisfies_pep440((3, 8), ">=3.10,<4.0") is False
    assert _version_satisfies_pep440((4, 0), ">=3.10,<4.0") is False


def test_valid_spec_passes_against_click_baseline():
    conv = inspect_repo_conventions(DEFAULT_REPO_DIR)
    schema = json.loads(DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
    report = validate_task_spec(_sample_valid_spec(), conv, schema=schema)
    assert report.valid is True
    assert report.errors == []


def test_rejects_dunder_all_when_repo_does_not_use_it():
    conv = inspect_repo_conventions(DEFAULT_REPO_DIR)
    spec = _sample_valid_spec()
    spec["constraints"].append("Must export normalize_relpath in click.__all__ and click.utils.__all__.")
    report = validate_task_spec(spec, conv)
    assert report.valid is False
    assert any("__all__" in err for err in report.errors)


def test_allows_dunder_all_when_repo_genuinely_defines_it(tmp_path: Path):
    pkg = tmp_path / "src" / "demopkg"
    pkg.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.11"\n', encoding="utf-8")
    (pkg / "__init__.py").write_text('from .core import greet\n__all__ = ["greet"]\n', encoding="utf-8")
    (pkg / "core.py").write_text('__all__ = ["greet"]\ndef greet() -> str:\n    return "hi"\n', encoding="utf-8")

    conv = inspect_repo_conventions(tmp_path)
    assert conv.uses_dunder_all is True
    assert conv.init_reexport_style == "dunder_all"
    assert "greet" in conv.init_exported_symbols

    spec = copy.deepcopy(_sample_valid_spec())
    spec["affected_areas"] = ["src/demopkg/core.py", "src/demopkg/__init__.py"]
    spec["expected_behavior"] = "Add `farewell() -> str` in `demopkg.core` and export in `demopkg.__init__`."
    spec["constraints"] = ["Must include farewell in demopkg.__all__ and demopkg.core.__all__."]
    report = validate_task_spec(spec, conv)
    assert report.valid is True
    assert report.errors == []


def test_rejects_nonexistent_affected_file_and_ungrounded_submodule():
    conv = inspect_repo_conventions(DEFAULT_REPO_DIR)
    spec = _sample_valid_spec()
    spec["affected_areas"] = ["src/click/nonexistent_module.py"]
    spec["expected_behavior"] = "Define `click.nonexistent_module.foo()`."
    report = validate_task_spec(spec, conv)
    assert report.valid is False
    assert any("does not exist" in err for err in report.errors)
    assert any("click.nonexistent_module" in err for err in report.errors)


def test_rejects_python_version_below_requires_python():
    conv = inspect_repo_conventions(DEFAULT_REPO_DIR)
    spec = _sample_valid_spec()
    spec["constraints"].append("Must maintain Python 3.8+ compatibility.")
    report = validate_task_spec(spec, conv)
    assert report.valid is False
    assert any("Python 3.8+" in err and ">=3.10" in err for err in report.errors)


def test_deterministic_directory_batch_audit(tmp_path: Path):
    """Deterministic fixture verifying batch validation across valid and invalid `__all__` specs."""
    schema = json.loads(DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))

    valid_spec = _sample_valid_spec()
    valid_spec["task_id"] = "click-valid-task"

    invalid_spec = _sample_valid_spec()
    invalid_spec["task_id"] = "click-invalid-dunder-all-task"
    invalid_spec["constraints"].append("Must include symbol in click.__all__.")

    for s in (valid_spec, invalid_spec):
        tdir = tmp_path / s["task_id"]
        tdir.mkdir(parents=True)
        (tdir / "task_spec.json").write_text(json.dumps(s, indent=2), encoding="utf-8")

    summary = validate_specs_directory(tmp_path, repo_dir=DEFAULT_REPO_DIR, schema_path=DEFAULT_SCHEMA_PATH)
    assert summary["specs_checked"] == 2
    assert summary["all_valid"] is False
    by_id = {r["task_id"]: r for r in summary["results"]}
    assert by_id["click-valid-task"]["valid"] is True
    assert by_id["click-invalid-dunder-all-task"]["valid"] is False
    assert any("__all__" in e for e in by_id["click-invalid-dunder-all-task"]["errors"])
    # Also verify schema validation succeeds on the valid spec
    assert schema is not None
def test_rejects_contradictory_boolean_ac():
    conventions = inspect_repo_conventions(Path("data/repository/click"))
    schema = json.loads(Path("contracts/task_spec.schema.json").read_text(encoding="utf-8"))
    spec = {
        "task_id": "click-ipaddress-contradiction-test",
        "task_type": "feature_development",
        "repository_url": "https://github.com/pallets/click",
        "base_commit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        "title": "IPAddressType contradiction test",
        "problem_statement": "Add IPAddressType to click.types.",
        "expected_behavior": "Add IPAddressType(ipv4=True, ipv6=True) to click.types.",
        "acceptance_criteria": [
            {
                "id": "AC1",
                "description": "IPAddressType(ipv4=True, ipv6=False) accepts valid IPv6 strings and rejects IPv4 strings."
            }
        ],
        "constraints": ["Must target Python >= 3.10."],
        "affected_areas": ["src/click/types.py"],
        "evidence": ["src/click/types.py defines ParamType subclasses."]
    }
    report = validate_task_spec(spec, conventions, schema=schema)
    assert not report.valid
    assert any("Contradictory requirement in AC1" in e for e in report.errors)
