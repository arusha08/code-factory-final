import pytest
import click
import click.types
from click.testing import CliRunner


def test_ac1():
    """COVERS: AC1"""
    assert issubclass(click.KeyValue, click.ParamType)
    assert issubclass(click.types.KeyValue, click.ParamType)
    assert click.KeyValue.name == "key-value"
    assert click.types.KeyValue.name == "key-value"
    assert click.KeyValue is click.types.KeyValue


def test_ac2():
    """COVERS: AC2"""
    kv = click.KeyValue()
    res = kv.convert("FOO=BAR", None, None)
    assert res == ("FOO", "BAR")


def test_ac3():
    """COVERS: AC3"""
    kv = click.KeyValue(delimiter=":")
    res = kv.convert("host:8080", None, None)
    assert res == ("host", "8080")
    
    with pytest.raises(ValueError, match="delimiter cannot be empty"):
        click.KeyValue(delimiter="")


def test_ac4():
    """COVERS: AC4"""
    kv = click.KeyValue(value_type=int)
    res = kv.convert("count=42", None, None)
    assert res == ("count", 42)
    
    kv_click = click.KeyValue(value_type=click.INT)
    assert kv_click.convert("count=100", None, None) == ("count", 100)

    with pytest.raises(click.BadParameter):
        kv.convert("count=not-an-int", None, None)


def test_ac5():
    """COVERS: AC5"""
    kv = click.KeyValue()
    ctx = click.Context(click.Command("test"))
    param = click.Option(["--set"])
    with pytest.raises(click.BadParameter) as exc_info:
        kv.convert("INVALID", param, ctx)
    assert "'INVALID' is not a valid key-value pair" in str(exc_info.value)
    assert exc_info.value.ctx is ctx
    assert exc_info.value.param is param


def test_ac6():
    """COVERS: AC6"""
    kv = click.KeyValue(value_type=int)
    res = kv.convert(("KEY", "123"), None, None)
    assert res == ("KEY", 123)


def test_ac7():
    """COVERS: AC7"""
    assert "KeyValue" in click.__all__
    assert "KeyValue" in click.types.__all__


def test_cli_integration():
    """COVERS: AC1, AC2, AC4, AC5"""
    @click.command()
    @click.option("-e", "--env", type=click.KeyValue(value_type=int))
    def cli(env):
        click.echo(f"{env[0]}:{env[1]}:{type(env[1]).__name__}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-e", "port=8080"])
    assert result.exit_code == 0
    assert result.output.strip() == "port:8080:int"

    result_err = runner.invoke(cli, ["-e", "badparam"])
    assert result_err.exit_code == 2
    assert "Missing '='" in result_err.output or "not a valid key-value pair" in result_err.output
