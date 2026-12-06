import click
import click.exceptions
from click.testing import CliRunner

def test_aggregate_error_inheritance_and_export():
    """COVERS: AC1"""
    assert hasattr(click, "AggregateError")
    assert hasattr(click.exceptions, "AggregateError")
    assert issubclass(click.AggregateError, click.exceptions.ClickException)
    assert "AggregateError" in click.__all__
    assert "AggregateError" in click.exceptions.__all__

def test_aggregate_error_default_initialization():
    """COVERS: AC2"""
    exc = click.exceptions.AggregateError()
    assert exc.message == "Multiple errors occurred:"
    assert exc.errors == []

def test_aggregate_error_with_valid_child_exceptions():
    """COVERS: AC3"""
    err1 = click.exceptions.BadParameter("Missing parameter")
    err2 = click.exceptions.BadParameter("Must be an integer")
    exc = click.exceptions.AggregateError(errors=[err1, err2], message="Custom title:")
    assert exc.message == "Custom title:"
    assert exc.errors == [err1, err2]

def test_aggregate_error_format_message_empty():
    """COVERS: AC4"""
    exc = click.exceptions.AggregateError(errors=[], message="No errors here")
    assert exc.format_message() == "No errors here"

def test_aggregate_error_format_message_with_children():
    """COVERS: AC5"""
    err1 = click.exceptions.BadParameter("Missing parameter", param_hint="--foo")
    err2 = click.exceptions.BadParameter("Must be an integer", param_hint="--bar")
    exc = click.exceptions.AggregateError(errors=[err1, err2])
    formatted = exc.format_message()
    expected = (
        "Multiple errors occurred:\n"
        "  - Invalid value for '--foo': Missing parameter\n"
        "  - Invalid value for '--bar': Must be an integer"
    )
    assert formatted == expected

def test_aggregate_error_type_validation_error():
    """COVERS: AC6"""
    try:
        click.exceptions.AggregateError(errors=["not a ClickException"])
    except TypeError as e:
        assert "All items in 'errors' must be instances of ClickException." in str(e)
    else:
        raise AssertionError("TypeError was not raised for non-ClickException elements.")

def test_aggregate_error_exit_code_and_show():
    """COVERS: AC7"""
    err1 = click.exceptions.BadParameter("Invalid foo", param_hint="--foo")
    exc = click.exceptions.AggregateError(errors=[err1])
    assert exc.exit_code == 1

    @click.command()
    def cli():
        raise exc

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.exit_code == 1
    assert "Multiple errors occurred:" in result.output
    assert "  - Invalid value for '--foo': Invalid foo" in result.output
