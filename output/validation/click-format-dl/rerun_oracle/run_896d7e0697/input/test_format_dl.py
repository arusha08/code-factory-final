import typing as t
import pytest
import click
import click.formatting
from click.formatting import HelpFormatter


def test_access_and_exports():
    """COVERS: AC1"""
    assert hasattr(click, "click.formatting.format_dl")
    assert hasattr(click.formatting, "click.formatting.format_dl")
    assert click.format_dl is click.formatting.format_dl
    if hasattr(click, "__all__"):
        assert "click.formatting.format_dl" in click.__all__
    if hasattr(click.formatting, "__all__"):
        assert "click.formatting.format_dl" in click.formatting.__all__


def test_format_dl_basic_aligned():
    """COVERS: AC2"""
    rows = [("Key", "Value"), ("LongerKey", "Another Value")]
    result = click.format_dl(rows)

    formatter = HelpFormatter()
    formatter.write_dl(rows)
    expected = formatter.getvalue().rstrip("\n")

    assert result == expected
    assert result.endswith("Another Value")


def test_format_dl_empty_sequence():
    """COVERS: AC3"""
    assert click.format_dl([]) == ""
    assert click.format_dl(()) == ""


def test_format_dl_custom_col_max_spacing():
    """COVERS: AC4"""
    rows = [("Short", "Value 1"), ("Very Long Option Key", "Value 2")]
    result = click.format_dl(rows, col_max=10, col_spacing=5)

    formatter = HelpFormatter()
    formatter.write_dl(rows, col_max=10, col_spacing=5)
    expected = formatter.getvalue().rstrip("\n")

    assert result == expected


def test_format_dl_custom_width():
    """COVERS: AC5"""
    rows = [
        (
            "Key",
            "This is a very long description that should wrap when width is constrained to a small value.",
        )
    ]
    result_narrow = click.format_dl(rows, width=40)
    result_wide = click.format_dl(rows, width=120)

    formatter_narrow = HelpFormatter(width=40)
    formatter_narrow.write_dl(rows)
    expected_narrow = formatter_narrow.getvalue().rstrip("\n")

    assert result_narrow == expected_narrow
    assert result_narrow != result_wide
    assert "\n" in result_narrow


def test_format_dl_type_annotations():
    """COVERS: AC6"""
    hints = t.get_type_hints(click.format_dl)
    assert hints.get("return") is str
    assert "rows" in hints
    assert "col_max" in hints
    assert "col_spacing" in hints
    assert "width" in hints
