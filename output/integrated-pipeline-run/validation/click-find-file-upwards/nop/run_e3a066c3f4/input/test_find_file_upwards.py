import inspect
import os
import pathlib
import pytest
import click
import click.utils
from click.testing import CliRunner


def test_find_file_upwards_export_and_signature():
    """COVERS: AC1"""
    assert hasattr(click, "find_file_upwards")
    assert hasattr(click.utils, "find_file_upwards")
    assert click.find_file_upwards is click.utils.find_file_upwards
    assert "find_file_upwards" in click.__all__

    sig = inspect.signature(click.find_file_upwards)
    params = list(sig.parameters.keys())
    assert params == ["filename", "start_dir", "stop_dir"]
    assert sig.parameters["start_dir"].default is None
    assert sig.parameters["stop_dir"].default is None


def test_find_file_upwards_in_start_dir(tmp_path, monkeypatch):
    """COVERS: AC2"""
    target = tmp_path / "config.toml"
    target.write_text("[project]\nname = 'test'\n", encoding="utf-8")

    result = click.find_file_upwards("config.toml", start_dir=tmp_path)
    assert result == str(target.resolve())
    assert isinstance(result, str)

    result_str = click.find_file_upwards("config.toml", start_dir=str(tmp_path))
    assert result_str == str(target.resolve())

    monkeypatch.chdir(tmp_path)
    result_default = click.find_file_upwards("config.toml")
    assert result_default == str(target.resolve())


def test_find_file_upwards_parent_traversal(tmp_path):
    """COVERS: AC3"""
    parent = tmp_path / "parent"
    child = parent / "child"
    grandchild = child / "grandchild"
    grandchild.mkdir(parents=True)

    target = parent / "settings.yaml"
    target.write_text("debug: true\n", encoding="utf-8")

    result = click.find_file_upwards("settings.yaml", start_dir=grandchild)
    assert result == str(target.resolve())


def test_find_file_upwards_start_dir_is_file(tmp_path):
    """COVERS: AC4"""
    sub_dir = tmp_path / "sub_dir"
    sub_dir.mkdir()

    regular_file = sub_dir / "app.py"
    regular_file.write_text("print('hello')\n", encoding="utf-8")

    target_in_same_dir = sub_dir / "pytest.ini"
    target_in_same_dir.write_text("[pytest]\n", encoding="utf-8")

    result1 = click.find_file_upwards("pytest.ini", start_dir=regular_file)
    assert result1 == str(target_in_same_dir.resolve())

    target_in_parent = tmp_path / "root.config"
    target_in_parent.write_text("root=1\n", encoding="utf-8")

    result2 = click.find_file_upwards("root.config", start_dir=regular_file)
    assert result2 == str(target_in_parent.resolve())


def test_find_file_upwards_stop_dir(tmp_path):
    """COVERS: AC5"""
    root_dir = tmp_path / "root"
    middle_dir = root_dir / "middle"
    sub_dir = middle_dir / "sub"
    sub_dir.mkdir(parents=True)

    file_in_root = root_dir / "app.cfg"
    file_in_root.write_text("key=root\n", encoding="utf-8")

    file_in_middle = middle_dir / "middle.cfg"
    file_in_middle.write_text("key=middle\n", encoding="utf-8")

    res1 = click.find_file_upwards("middle.cfg", start_dir=sub_dir, stop_dir=middle_dir)
    assert res1 == str(file_in_middle.resolve())

    res2 = click.find_file_upwards("app.cfg", start_dir=sub_dir, stop_dir=middle_dir)
    assert res2 is None

    dummy_stop_file = middle_dir / "stop_file.txt"
    dummy_stop_file.write_text("stop\n", encoding="utf-8")
    res3 = click.find_file_upwards("app.cfg", start_dir=sub_dir, stop_dir=dummy_stop_file)
    assert res3 is None


def test_find_file_upwards_not_found(tmp_path):
    """COVERS: AC6"""
    search_dir = tmp_path / "a" / "b"
    search_dir.mkdir(parents=True)

    result = click.find_file_upwards("missing_file.txt", start_dir=search_dir)
    assert result is None


def test_find_file_upwards_invalid_filename():
    """COVERS: AC7"""
    for invalid in ["", "folder/file.txt", "folder\\file.txt", "/", "\\", "a/b/c"]:
        with pytest.raises(ValueError):
            click.find_file_upwards(invalid)


def test_find_file_upwards_cli_runner(tmp_path):
    """COVERS: AC1, AC2, AC3"""
    parent = tmp_path / "project"
    child = parent / "src"
    child.mkdir(parents=True)
    target = parent / "config.ini"
    target.write_text("[section]\n", encoding="utf-8")

    @click.command()
    @click.option("--name", default="config.ini")
    def cli(name):
        found = click.find_file_upwards(name, start_dir=child)
        click.echo(f"FOUND:{found}")

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.exit_code == 0
    assert f"FOUND:{target.resolve()}" in result.output
