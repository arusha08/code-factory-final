import os
import pytest
import click
from click.utils import expand_envvars

def test_expand_envvars_basic():
    """COVERS: AC1"""
    env = {"FOO": "bar"}
    assert expand_envvars("hello $FOO", env) == "hello bar"
    assert expand_envvars("hello ${FOO}", env) == "hello bar"
    assert expand_envvars("hello $UNSET", env) == "hello "
    
    # Test os.environ fallback when env is None
    os.environ["CLICK_TEST_ENV"] = "testval"
    try:
        assert expand_envvars("val: $CLICK_TEST_ENV") == "val: testval"
    finally:
        del os.environ["CLICK_TEST_ENV"]

def test_expand_envvars_default_fallback():
    """COVERS: AC2"""
    env_empty = {"EMPTY": ""}
    assert expand_envvars("${UNSET:-default}", env={}) == "default"
    assert expand_envvars("${UNSET:default}", env={}) == "default"
    assert expand_envvars("${EMPTY:-fallback}", env=env_empty) == "fallback"
    assert expand_envvars("${EMPTY:fallback}", env=env_empty) == "fallback"

def test_expand_envvars_non_empty():
    """COVERS: AC3"""
    env = {"FOO": "val"}
    assert expand_envvars("${FOO:-default}", env=env, allow_defaults=True) == "val"
    assert expand_envvars("${FOO:default}", env=env, allow_defaults=True) == "val"

def test_expand_envvars_escaped():
    """COVERS: AC4"""
    assert expand_envvars("cost is $$100") == "cost is $100"
    assert expand_envvars("$$FOO") == "$FOO"

def test_expand_envvars_allow_defaults_false():
    """COVERS: AC5"""
    env = {"VAR:-default": "literal_match"}
    assert expand_envvars("${VAR:-default}", env=env, allow_defaults=False) == "literal_match"

def test_expand_envvars_type_error():
    """COVERS: AC6"""
    with pytest.raises(TypeError):
        expand_envvars(123)  # type: ignore

def test_expand_envvars_exported():
    """COVERS: AC7"""
    assert hasattr(click, "expand_envvars")
    assert hasattr(click.utils, "expand_envvars")
    assert click.expand_envvars is click.utils.expand_envvars
