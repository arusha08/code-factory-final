import click
import click.types
from click.testing import CliRunner

def test_secret_value_and_type_imports_and_all():
    """COVERS: AC6"""
    assert hasattr(click, "SecretValue")
    assert hasattr(click, "SecretType")
    assert hasattr(click, "SECRET")
    assert hasattr(click.types, "SecretValue")
    assert hasattr(click.types, "SecretType")
    assert hasattr(click.types, "SECRET")
    assert "SecretValue" in click.__all__
    assert "SecretType" in click.__all__
    assert "SECRET" in click.__all__
    assert "SecretValue" in click.types.__all__
    assert "SecretType" in click.types.__all__
    assert "SECRET" in click.types.__all__

def test_secret_value_string_and_repr_and_access():
    """COVERS: AC2, AC3"""
    sv = click.SecretValue("super-secret-token", mask="#####")
    assert str(sv) == "#####"
    assert repr(sv) == "SecretValue('#####')"
    assert sv.value == "super-secret-token"
    assert sv.get_value() == "super-secret-token"

    sv_default = click.SecretValue("default-val")
    assert str(sv_default) == "*****"
    assert repr(sv_default) == "SecretValue('*****')"

def test_secret_value_equality():
    """COVERS: AC3"""
    sv1 = click.SecretValue("secret1", mask="*****")
    sv2 = click.SecretValue("secret1", mask="*****")
    sv3 = click.SecretValue("secret2", mask="*****")
    sv4 = click.SecretValue("secret1", mask="#####")

    assert sv1 == sv2
    assert sv1 != sv3
    assert sv1 != sv4
    assert sv1 != "secret1"

def test_secret_type_conversion_and_defaults():
    """COVERS: AC1"""
    st = click.SecretType()
    assert st.name == "secret"
    
    res = st.convert("my-password", None, None)
    assert isinstance(res, click.SecretValue)
    assert res.value == "my-password"
    assert str(res) == "*****"

    # Passing existing SecretValue returns it as is
    res2 = st.convert(res, None, None)
    assert res2 is res

def test_secret_type_none_value():
    """COVERS: AC5"""
    st = click.SecretType()
    assert st.convert(None, None, None) is None

def test_secret_type_inner_type_and_custom_mask():
    """COVERS: AC4"""
    st = click.SecretType(inner_type=int, mask="[HIDDEN]")
    assert isinstance(st.inner_type, click.IntParamType)
    
    res = st.convert("42", None, None)
    assert isinstance(res, click.SecretValue)
    assert res.value == 42
    assert str(res) == "[HIDDEN]"
    assert repr(res) == "SecretValue('[HIDDEN]')"

    # Test metavar fallback and inner metavar
    class CustomType(click.ParamType):
        name = "custom"
        def get_metavar(self, param, ctx):
            return "CUSTOM"

    st_custom = click.SecretType(inner_type=CustomType())
    assert st_custom.get_metavar(None, None) == "CUSTOM"

    st_default_metavar = click.SecretType(inner_type=click.Choice(["a"]))
    # If inner get_metavar returns None or standard behavior applies
    assert isinstance(st.get_metavar(None, None), str)

def test_cli_integration_with_prompt_and_hide(monkeypatch):
    """COVERS: AC7"""
    @click.command()
    @click.option("--password", prompt=True, hide_input=True, type=click.SECRET)
    def cli(password):
        click.echo(f"Type: {type(password).__name__}")
        click.echo(f"Value: {password.get_value()}")
        click.echo(f"Masked: {password}")

    runner = CliRunner()
    result = runner.invoke(cli, input="secret123\n")
    assert result.exit_code == 0
    assert "Type: SecretValue" in result.output
    assert "Value: secret123" in result.output
    assert "Masked: *****" in result.output
