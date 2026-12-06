import pytest
import click
import click.exceptions
from click.exceptions import UsageError, BadParameter
from click.testing import CliRunner


def test_export_and_inheritance():
    """COVERS: AC1"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    assert hasattr(click, "ValidationErrorCollection")
    assert hasattr(click.exceptions, "ValidationErrorCollection")
    assert click.ValidationErrorCollection is ValidationErrorCollection
    assert "ValidationErrorCollection" in click.__all__
    assert "ValidationErrorCollection" in click.exceptions.__all__
    assert issubclass(ValidationErrorCollection, UsageError)
    assert ValidationErrorCollection.exit_code == 2


def test_empty_errors_raises_value_error():
    """COVERS: AC2"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    with pytest.raises(ValueError, match=r"^ValidationErrorCollection requires at least one error\.$"):
        ValidationErrorCollection([])

    with pytest.raises(ValueError, match=r"^ValidationErrorCollection requires at least one error\.$"):
        ValidationErrorCollection(())


def test_string_errors_wrapping():
    """COVERS: AC3"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    errors = ["Error one", "Error two", "Error three"]
    vec = ValidationErrorCollection(errors)
    assert len(vec.errors) == 3
    for err, orig_str in zip(vec.errors, errors):
        assert type(err) is UsageError
        assert err.format_message() == orig_str
    assert vec.message == "3 validation error(s):"


def test_existing_usage_errors_and_ctx_propagation():
    """COVERS: AC4"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    ctx = click.Context(click.Command("test_cmd"))
    u_err = UsageError("Usage failure")
    b_err = BadParameter("Bad param", ctx=ctx)
    b_err_no_ctx = BadParameter("Bad param no ctx")

    vec = ValidationErrorCollection([u_err, b_err, b_err_no_ctx], ctx=ctx)

    assert type(vec.errors[0]) is UsageError
    assert type(vec.errors[1]) is BadParameter
    assert type(vec.errors[2]) is BadParameter

    assert vec.errors[0].ctx is ctx
    assert vec.errors[1].ctx is ctx
    assert vec.errors[2].ctx is ctx


def test_custom_message_override():
    """COVERS: AC5"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    vec = ValidationErrorCollection(["err1", "err2"], message="Multiple issues detected:")
    assert vec.message == "Multiple issues detected:"


def test_format_message():
    """COVERS: AC6"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    vec = ValidationErrorCollection(["First issue", "Second issue"])
    expected = "2 validation error(s):\n  - First issue\n  - Second issue"
    assert vec.format_message() == expected

    vec_custom = ValidationErrorCollection(["Single issue"], message="Validation summary:")
    expected_custom = "Validation summary:\n  - Single issue"
    assert vec_custom.format_message() == expected_custom


def test_clirunner_integration():
    """COVERS: AC7"""
    ValidationErrorCollection = getattr(click.exceptions, "ValidationErrorCollection")
    @click.command()
    def cli():
        raise ValidationErrorCollection([
            "Option --foo is invalid",
            UsageError("Option --bar is required"),
        ])

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.exit_code == 2
    assert "2 validation error(s):" in result.output
    assert "  - Option --foo is invalid" in result.output
    assert "  - Option --bar is required" in result.output
