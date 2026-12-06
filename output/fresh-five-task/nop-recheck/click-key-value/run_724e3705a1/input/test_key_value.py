import pytest
import click

def test_key_value_existence_and_name():
    """COVERS: AC1, AC7"""
    import click.types
    assert hasattr(click, "KeyValue")
    assert hasattr(click.types, "KeyValue")
    assert issubclass(click.KeyValue, click.ParamType)
    assert "KeyValue" in click.__all__
    assert "KeyValue" in click.types.__all__
    
    kv = click.KeyValue()
    assert kv.name == "key-value"

def test_key_value_default_delimiter():
    """COVERS: AC2"""
    kv = click.KeyValue()
    res = kv.convert("FOO=BAR", None, None)
    assert res == ("FOO", "BAR")

def test_key_value_custom_delimiter_and_validation():
    """COVERS: AC3"""
    kv = click.KeyValue(delimiter=":")
    res = kv.convert("host:8080", None, None)
    assert res == ("host", "8080")
    
    with pytest.raises(ValueError, match="delimiter cannot be empty"):
        click.KeyValue(delimiter="")

def test_key_value_with_value_type():
    """COVERS: AC4"""
    kv = click.KeyValue(value_type=int)
    res = kv.convert("count=42", None, None)
    assert res == ("count", 42)
    
    kv_click = click.KeyValue(value_type=click.INT)
    res2 = kv_click.convert("count=100", None, None)
    assert res2 == ("count", 100)

    with pytest.raises(click.BadParameter):
        kv.convert("count=not-an-int", None, None)

def test_key_value_missing_delimiter_error():
    """COVERS: AC5"""
    kv = click.KeyValue()
    ctx = click.Context(click.Command("test"))
    param = click.Option(["--opt"])
    with pytest.raises(click.BadParameter) as exc_info:
        kv.convert("INVALID", param, ctx)
    assert "missing '='" in str(exc_info.value)
    assert exc_info.value.ctx is ctx
    assert exc_info.value.param is param

def test_key_value_tuple_input():
    """COVERS: AC6"""
    kv = click.KeyValue(value_type=int)
    res = kv.convert(("KEY", "123"), None, None)
    assert res == ("KEY", 123)
    
    kv_str = click.KeyValue()
    res_str = kv_str.convert((123, "val"), None, None)
    assert res_str == ("123", "val")

def test_key_value_cli_integration():
    """COVERS: AC1, AC2, AC3, AC4, AC5, AC6, AC7"""
    @click.command()
    @click.option("--set", "-s", type=click.KeyValue(value_type=int), multiple=True)
    def cli(set):
        for k, v in set:
            click.echo(f"{k}:{v+1}")
            
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, ["-s", "a=1", "-s", "b=2"])
    assert result.exit_code == 0
    assert "a:2" in result.output
    assert "b:3" in result.output
