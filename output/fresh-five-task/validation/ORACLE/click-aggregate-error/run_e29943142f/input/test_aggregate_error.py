import pytest
import click
from click.exceptions import ClickException, AggregateError, UsageError, BadParameter
from click.testing import CliRunner


def test_aggregate_error_inheritance_and_export():
    """COVERS: AC1"""
    assert issubclass(AggregateError, ClickException)
    assert hasattr(click, "AggregateError")
    assert click.AggregateError is AggregateError
    assert "AggregateError" in click.exceptions.__all__
    assert "AggregateError" in click.__all__


def test_aggregate_error_defaults():
    """COVERS: AC2"""
    err = AggregateError()
    assert err.message == "Multiple errors occurred:"
    assert err.errors == []


def test_aggregate_error_stores_children():
    """COVERS: AC3"""
    child1 = BadParameter("Invalid value for '--foo': Missing parameter")
    child2 = BadParameter("Invalid value for '--bar': Must be an integer")
    err = AggregateError(errors=[child1, child2], message="Custom message:")
    assert err.message == "Custom message:"
    assert err.errors == [child1, child2]


def test_aggregate_error_format_message_empty():
    """COVERS: AC4"""
    err = AggregateError(errors=[])
    assert err.format_message() == "Multiple errors occurred:"


def test_aggregate_error_format_message_with_children():
    """COVERS: AC5"""
    child1 = BadParameter("Invalid value for '--foo': Missing parameter")
    child2 = BadParameter("Invalid value for '--bar': Must be an integer")
    err = AggregateError(errors=[child1, child2])
    expected = (
         "Multiple errors occurred:\n"
         "  - Invalid value for '--foo': Missing parameter\n"
         "  - Invalid value for '--bar': Must be an integer"
    )
    assert err.format_message() == expected


def test_aggregate_error_type_validation():
    """COVERS: AC6"""
    with pytest.raises(TypeError, match="All items in 'errors' must be instances of ClickException."):
        AggregateError(errors=["not a click exception"])


def test_aggregate_error_exit_code_and_show(capsys):
    """COVERS: AC7"""
    err = AggregateError(errors=[BadParameter("bad parameter")])
    assert err.exit_code == 1
    
    err.show()
    captured = capsys.readouterr()
    assert "Multiple errors occurred:" in captured.err
    assert "- bad parameter" in captured.err
