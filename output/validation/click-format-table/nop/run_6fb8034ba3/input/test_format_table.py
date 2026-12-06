import inspect
import pytest
import click
import click.formatting
from click.testing import CliRunner


def test_format_table_export_and_signature():
    """COVERS: AC1"""
    assert hasattr(click, "format_table")
    assert hasattr(click.formatting, "format_table")
    assert click.format_table is click.formatting.format_table

    sig = inspect.signature(click.format_table)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["rows", "headers", "padding", "align"]
    assert params[1].default is None
    assert params[2].default == 2
    assert params[3].default is None


def test_format_table_empty_inputs():
    """COVERS: AC2"""
    assert click.format_table([], None) == ""
    assert click.format_table([], []) == ""
    assert click.format_table((), None) == ""
    assert click.format_table([], headers=["Name", "Status"]) == "Name  Status"
    assert click.format_table([], headers=["Header"]) == "Header"


def test_format_table_column_widths_and_padding():
    """COVERS: AC3"""
    headers = ["ID", "Name", "Score"]
    rows = [
        [1, "Alice", 95.5],
        [100, "Bob", 80],
    ]
    expected = (
        "ID   Name   Score\n"
        "1    Alice  95.5\n"
        "100  Bob    80"
    )
    assert click.format_table(rows, headers=headers) == expected

    expected_p4 = (
        "ID     Name     Score\n"
        "1      Alice    95.5\n"
        "100    Bob      80"
    )
    assert click.format_table(rows, headers=headers, padding=4) == expected_p4

    res_p0 = click.format_table(rows, headers=headers, padding=0)
    lines_p0 = res_p0.split("\n")
    assert lines_p0[0] == "ID Name Score"
    assert lines_p0[1] == "1  Alice95.5"
    assert lines_p0[2] == "100Bob  80"


def test_format_table_ragged_rows_and_headers():
    """COVERS: AC4"""
    headers = ["Col1", "Col2"]
    rows = [
        ["A", "B", "C", "D"],
        ["E"],
        ["F", "G", "H"],
    ]
    result = click.format_table(rows, headers=headers)
    lines = result.split("\n")
    assert lines[0] == "Col1  Col2"
    assert lines[1] == "A     B     C  D"
    assert lines[2] == "E"
    assert lines[3] == "F     G     H"

    rows_no_header = [
        [1, 2, 3],
        [4],
    ]
    res_no_h = click.format_table(rows_no_header)
    assert res_no_h == "1  2  3\n4"


def test_format_table_alignments():
    """COVERS: AC5"""
    headers = ["Left", "Right", "Center", "Default"]
    rows = [
        ["a", "b", "c", "d"],
        ["longval", "longval", "longval", "longval"],
    ]
    align = ["left", "right", "center"]
    result = click.format_table(rows, headers=headers, align=align)
    lines = result.split("\n")

    assert lines[0] == f"{'Left'.ljust(7)}  {'Right'.rjust(7)}  {'Center'.center(7)}  {'Default'.ljust(7)}".rstrip()
    assert lines[1] == f"{'a'.ljust(7)}  {'b'.rjust(7)}  {'c'.center(7)}  {'d'.ljust(7)}".rstrip()
    assert lines[2] == "longval  longval  longval  longval"


def test_format_table_error_handling():
    """COVERS: AC6"""
    with pytest.raises(ValueError):
        click.format_table([["a"]], padding=-1)

    with pytest.raises(TypeError):
        click.format_table([["a"]], padding=1.5)

    with pytest.raises(TypeError):
        click.format_table([["a"]], padding="2")

    with pytest.raises(ValueError):
        click.format_table([["a"]], align=["left", "invalid"])

    with pytest.raises(ValueError):
        click.format_table([["a"]], align=["justify"])


def test_format_table_whitespace_and_newlines():
    """COVERS: AC7"""
    headers = ["H1", "H2"]
    rows = [
        ["val1", ""],
        ["", "val2"],
    ]
    result = click.format_table(rows, headers=headers)
    assert not result.endswith("\n")
    lines = result.split("\n")
    for line in lines:
        assert line == line.rstrip()

    assert lines[0] == "H1    H2"
    assert lines[1] == "val1"
    assert lines[2] == "      val2"


def test_format_table_cli_runner_integration():
    """COVERS: AC1, AC3, AC7"""
    @click.command()
    def cli():
        table = click.format_table(
            rows=[["foo", "bar"], ["hello", "world"]],
            headers=["Col A", "Col B"]
        )
        click.echo(table)

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.exit_code == 0
    assert result.output == "Col A  Col B\nfoo    bar\nhello  world\n"