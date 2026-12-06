"""Tests for generic lightweight-import validation in `solution_generator.py`."""
from __future__ import annotations

import pytest

from task_factory.generation.solution_generator import (
    CodeHunk,
    REPO_DIR,
    _apply_hunks,
    _ensure_clean_baseline,
    _extract_allowed_light_imports,
    _git,
    _validate_patch_light_imports,
)


def test_extract_allowed_light_imports():
    allowed = _extract_allowed_light_imports(REPO_DIR)
    assert allowed is not None
    assert "typing" in allowed
    assert "ipaddress" not in allowed


def test_rejects_disallowed_top_level_import_in_types_py():
    allowed = _extract_allowed_light_imports(REPO_DIR)
    _ensure_clean_baseline(REPO_DIR)
    target_rel = "src/click/types.py"
    lines = (REPO_DIR / target_rel).read_text(encoding="utf-8").splitlines()
    anchor = "\n".join(lines[:4])
    try:
        hunk = CodeHunk(
            file_path=target_rel,
            search_block=anchor,
            replace_block=f"{anchor}\nimport ipaddress",
        )
        _apply_hunks(REPO_DIR, [target_rel], [hunk])
        with pytest.raises(ValueError, match="ALLOWED_IMPORTS"):
            _validate_patch_light_imports(REPO_DIR, [target_rel], allowed)
    finally:
        _git(REPO_DIR, "checkout", "--", ".")


def test_allows_lazy_method_level_import_in_types_py():
    allowed = _extract_allowed_light_imports(REPO_DIR)
    _ensure_clean_baseline(REPO_DIR)
    target_rel = "src/click/types.py"
    lines = (REPO_DIR / target_rel).read_text(encoding="utf-8").splitlines()
    anchor = "\n".join(lines[-4:])
    try:
        hunk = CodeHunk(
            file_path=target_rel,
            search_block=anchor,
            replace_block=(
                f"{anchor}\n\n\n"
                "def _verify_lazy_import() -> None:\n"
                "    import ipaddress\n"
            ),
        )
        _apply_hunks(REPO_DIR, [target_rel], [hunk])
        _validate_patch_light_imports(REPO_DIR, [target_rel], allowed)
    finally:
        _git(REPO_DIR, "checkout", "--", ".")