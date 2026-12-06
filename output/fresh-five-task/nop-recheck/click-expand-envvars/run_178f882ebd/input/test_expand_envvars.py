import pytest

def test_expand_envvars_exports():
    """COVERS: AC7"""
    import click
    import click.utils
    assert hasattr(click, "expand_envvars")
    assert hasattr(click.utils, "expand_envvars")
    assert click.expand_envvars is click.utils.expand_envvars

def test_expand_envvars_basic():
    """COVERS: AC1"""
    import click
    env = {"FOO": "bar", "BAZ": "qux"}
    res1 = click.expand_envvars("hello $FOO and ${BAZ}!", env=env)
    assert res1 == "hello bar and qux!"

    res2 = click.expand_envvars("unset $UNSET_VAR_XYZ here", env=env)
    assert res2 == "unset  here"

    import os
    os.environ["CLICK_TEST_ENVVAR"] = "success"
    try:
        res3 = click.expand_envvars("env: $CLICK_TEST_ENVVAR", env=None)
        assert res3 == "env: success"
    finally:
        os.environ.pop("CLICK_TEST_ENVVAR", None)

def test_expand_envvars_default_fallback():
    """COVERS: AC2"""
    import click
    env = {"EMPTY": ""}
    res1 = click.expand_envvars("${UNSET:-default_val}", env=env)
    assert res1 == "default_val"

    res2 = click.expand_envvars("${EMPTY:alt_val}", env=env)
    assert res2 == "alt_val"

def test_expand_envvars_non_empty_ignores_default():
    """COVERS: AC3"""
    import click
    env = {"MYVAR": "custom_value"}
    res = click.expand_envvars("${MYVAR:-fallback}", env=env, allow_defaults=True)
    assert res == "custom_value"

def test_expand_envvars_escaped_dollar():
    """COVERS: AC4"""
    import click
    res = click.expand_envvars("Cost is $$100 and $VAR", env={"VAR": "test"})
    assert res == "Cost is $100 and test"

def test_allow_defaults_false():
    """COVERS: AC5"""
    import click
    env = {"VAR:-default": "literal_match"}
    res = click.expand_envvars("${VAR:-default}", env=env, allow_defaults=False)
    assert res == "literal_match"

def test_expand_envvars_type_error():
    """COVERS: AC6"""
    import click
    with pytest.raises(TypeError):
        click.expand_envvars(123)  # type: ignore[arg-type]
