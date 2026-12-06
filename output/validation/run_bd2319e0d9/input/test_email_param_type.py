import click
import click.types
import pytest
from click.testing import CliRunner


def test_email_param_type_basic():
    """COVERS: AC1"""
    assert click.EMAIL.convert("user@example.com", None, None) == "user@example.com"
    assert click.EmailParamType().name == "email"


def test_invalid_local_parts():
    """COVERS: AC2"""
    email_type = click.EmailParamType()
    invalid_locals = [
        "@example.com",
        "a" * 65 + "@example.com",
        "usr..name@example.com",
        ".user@example.com",
        "user.@example.com",
    ]
    for invalid in invalid_locals:
        with pytest.raises(click.BadParameter):
            email_type.convert(invalid, None, None)


def test_invalid_domains():
    """COVERS: AC3"""
    email_type = click.EmailParamType()
    invalid_domains = [
        "user@domain",
        "user@domain.c",
        "user@domain.123",
        "user@-domain.com",
        "user@domain-.com",
    ]
    for invalid in invalid_domains:
        with pytest.raises(click.BadParameter):
            email_type.convert(invalid, None, None)


def test_allow_display_name():
    """COVERS: AC4"""
    strict_type = click.EmailParamType(allow_display_name=False)
    lenient_type = click.EmailParamType(allow_display_name=True)

    with pytest.raises(click.BadParameter):
        strict_type.convert("John Doe <john@example.com>", None, None)

    result = lenient_type.convert("John Doe <john@example.com>", None, None)
    assert result == "John Doe <john@example.com>"


def test_exports():
    """COVERS: AC5"""
    assert hasattr(click.types, "EmailParamType")
    assert hasattr(click.types, "EMAIL")
    assert hasattr(click.types, "Email")

    assert hasattr(click, "EmailParamType")
    assert hasattr(click, "EMAIL")
    assert hasattr(click, "Email")

    assert click.Email is click.EmailParamType
    assert click.types.Email is click.types.EmailParamType
    assert click.Email is click.types.EmailParamType
    assert click.EMAIL is click.types.EMAIL
    assert isinstance(click.EMAIL, click.EmailParamType)


def test_non_string_and_control_chars():
    """COVERS: AC6"""
    email_type = click.EmailParamType()
    invalid_inputs = [
        123,
        None,
        ["user@example.com"],
        b"user@example.com",
        "",
        "   ",
        "\nuser@example.com",
        "user\r@example.com",
        "user\t@example.com",
        "user\x00@example.com",
        "user\x1f@example.com",
        "user\x7f@example.com",
    ]
    for inp in invalid_inputs:
        with pytest.raises(click.BadParameter):
            email_type.convert(inp, None, None)


def test_cli_runner_integration():
    """COVERS: AC1, AC2, AC3, AC4"""

    @click.command()
    @click.option("--email", type=click.EMAIL)
    def cli(email):
        click.echo(f"Email: {email}")

    runner = CliRunner()

    res = runner.invoke(cli, ["--email", "user@example.com"])
    assert res.exit_code == 0
    assert "Email: user@example.com" in res.output

    res = runner.invoke(cli, ["--email", "@example.com"])
    assert res.exit_code == 2

    res = runner.invoke(cli, ["--email", "user@domain"])
    assert res.exit_code == 2

    res = runner.invoke(cli, ["--email", "John Doe <john@example.com>"])
    assert res.exit_code == 2

    @click.command()
    @click.option("--email", type=click.Email(allow_display_name=True))
    def cli_display(email):
        click.echo(f"Email: {email}")

    res = runner.invoke(cli_display, ["--email", "John Doe <john@example.com>"])
    assert res.exit_code == 0
    assert "Email: John Doe <john@example.com>" in res.output
