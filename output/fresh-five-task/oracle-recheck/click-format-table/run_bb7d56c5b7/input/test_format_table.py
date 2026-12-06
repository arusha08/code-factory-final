import pytest


def test_format_table_ascii():
    """COVERS: AC1"""
    import click
    format_table = getattr(click, "format_table")
    headers = ["Name", "Age"]
    rows = [["Alice", 30]]
    result = format_table(headers, rows, border_style="ascii")
    expected = "+-------+-----+\n| Name  | Age |\n+=======+=====+\n| Alice | 30  |\n+-------+-----+"
    assert result == expected


def test_format_table_unicode_and_simple():
    """COVERS: AC2"""
    import click
    format_table = getattr(click, "format_table")
    headers = ["A", "B"]
    rows = [[1, 2]]
    
    unicode_res = format_table(headers, rows, border_style="unicode")
    assert "┌" in unicode_res
    assert "│" in unicode_res
    
    simple_res = format_table(headers, rows, border_style="simple")
    assert "-" in simple_res
    assert "|" not in simple_res


def test_format_table_max_width_truncation():
    """COVERS: AC3"""
    import click
    format_table = getattr(click, "format_table")
    headers = ["Description"]
    rows = [["VeryLongContentThatNeedsTruncating"]]
    result = format_table(headers, rows, max_width=15, border_style="ascii")
    assert "..." in result


def test_format_table_edge_cases_and_conversions():
    """COVERS: AC4"""
    import click
    format_table = getattr(click, "format_table")
    assert format_table([], []) == ""
    
    headers = ["Col1", "Col2", "Col3"]
    rows = [[123, 45.6]]
    result = format_table(headers, rows, border_style="simple")
    assert "Col1" in result
    assert "123" in result
    assert "45.6" in result


def test_format_table_exceptions():
    """COVERS: AC5"""
    import click
    format_table = getattr(click, "format_table")
    with pytest.raises(ValueError, match="invalid_style"):
        format_table(["H"], [["R"]], border_style="invalid_style")
        
    with pytest.raises(ValueError):
        format_table(["HeaderName"], [["Row"]], max_width=2, border_style="ascii")


def test_format_table_exports():
    """COVERS: AC6"""
    import click
    import click.formatting
    assert hasattr(click, "format_table")
    assert hasattr(click.formatting, "format_table")
    assert "format_table" in click.__all__
    assert "format_table" in click.formatting.__all__
