import pytest
from click.testing import CliRunner
import click
from click.formatting import format_table


def test_format_table_ascii():
    """COVERS: AC1, AC6"""
    assert hasattr(click, "format_table")
    assert callable(click.format_table)
    
    headers = ["Name", "Age"]
    rows = [["Alice", 30]]
    result = format_table(headers, rows, border_style="ascii")
    
    assert "+" in result
    assert "|" in result
    assert "=" in result
    assert "Alice" in result
    assert "30" in result


def test_format_table_unicode_and_simple():
    """COVERS: AC2"""
    headers = ["Col1", "Col2"]
    rows = [["Val1", "Val2"]]
    
    unicode_res = format_table(headers, rows, border_style="unicode")
    assert "┌" in unicode_res
    assert "╞" in unicode_res
    assert "│" in unicode_res
    
    simple_res = format_table(headers, rows, border_style="simple")
    assert "+" not in simple_res
    assert "|" not in simple_res
    assert "----" in simple_res or "---" in simple_res
    assert "Col1" in simple_res
    assert "Val2" in simple_res


def test_format_table_max_width_and_truncation():
    """COVERS: AC3"""
    headers = ["LongHeaderName"]
    rows = [["ExtremelyLongCellValueThatNeedsTruncation"]]
    
    # Should shrink and truncate
    result = format_table(headers, rows, max_width=15, border_style="ascii")
    assert "..." in result
    lines = result.splitlines()
    for line in lines:
        if line.startswith("|") or line.startswith("+"):
            assert len(line) <= 15


def test_format_table_edge_cases_types_and_padding():
    """COVERS: AC4"""
    # Empty headers and rows
    assert format_table([], []) == ""
    
    # Non-string cell conversion, short row padding, extra row cells ignored
    headers = ["A", "B", "C"]
    rows = [
        [123, True],  # Missing C gets ""
        ["X", 1.5, "ExtraCell", "Ignored"]
    ]
    result = format_table(headers, rows, border_style="simple")
    assert "123" in result
    assert "True" in result
    assert "ExtraCell" in result
    assert "Ignored" not in result


def test_format_table_exceptions():
    """COVERS: AC5"""
    headers = ["Name"]
    rows = [["Alice"]]
    
    # Invalid border style
    with pytest.raises(ValueError) as exc_info:
        format_table(headers, rows, border_style="invalid_style")
    assert "invalid_style" in str(exc_info.value)
    
    # max_width too small
    with pytest.raises(ValueError):
        format_table(headers, rows, max_width=2, border_style="ascii")
