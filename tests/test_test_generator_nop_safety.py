from pathlib import Path
import pytest
from task_factory.generation.test_generator import (
    _collect_baseline_symbols,
    _verify_test_code_and_coverage,
)

REPO_DIR = Path("data/repository/click")


def test_rejects_module_level_import_of_new_feature_symbol():
    baseline = _collect_baseline_symbols(REPO_DIR)
    assert "IPAddressType" not in baseline
    assert "ParamType" in baseline

    bad_code = (
        "import pytest\n"
        "from click.types import IPAddressType\n\n"
        "def test_feature():\n"
        "    \"\"\"COVERS: AC1\"\"\"\n"
        "    assert IPAddressType is not None\n"
    )
    with pytest.raises(ValueError, match="breaks pytest collection during NOP"):
        _verify_test_code_and_coverage(bad_code, ["AC1"], baseline_symbols=baseline)


def test_allows_function_level_import_of_new_feature_symbol():
    baseline = _collect_baseline_symbols(REPO_DIR)
    good_code = (
        "import click\n"
        "from click.testing import CliRunner\n\n"
        "def test_feature():\n"
        "    \"\"\"COVERS: AC1\"\"\"\n"
        "    from click.types import IPAddressType\n"
        "    assert IPAddressType is not None\n"
    )
    names, cov = _verify_test_code_and_coverage(good_code, ["AC1"], baseline_symbols=baseline)
    assert names == ["test_feature"]
    assert cov == {"test_feature": ["AC1"]}
