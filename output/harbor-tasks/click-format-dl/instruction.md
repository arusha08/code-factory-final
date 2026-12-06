# format_dl Key-Value Definition List Formatter

CLI commands frequently need to format and display key-value definition lists (such as configuration summaries, status reports, or metadata listings) outside of standard command help pages. Currently, Click's HelpFormatter class provides write_dl internally for formatting definition lists, but there is no public standalone utility function to quickly format key-value pairs without manually instantiating HelpFormatter, calling write_dl on its buffer, and stripping the resulting output string. Adding format_dl solves this requirement cleanly.

## Required behavior

Implement and export the standalone helper function format_dl in click.formatting and top-level click (src/click/__init__.py).

Signature:
def format_dl(rows: t.Sequence[tuple[str, str]], col_max: int = 30, col_spacing: int = 2, width: int | None = None) -> str

Behavior:
1. Instantiates HelpFormatter(width=width) internally. When width is None, HelpFormatter uses its standard default width calculation.
2. Calls formatter.write_dl(rows, col_max=col_max, col_spacing=col_spacing).
3. Returns formatter.getvalue().rstrip('\n'). If rows is empty (e.g., []), returns empty string ''.
4. Preserves all layout, alignment, and wrapping behavior of HelpFormatter.write_dl.
5. Is exported in click.formatting.__all__ and click.__all__ if export lists exist.

## Acceptance criteria

- **AC1:** `click.format_dl` and `click.formatting.format_dl` are accessible as public functions with identical behavior.
- **AC2:** Calling `format_dl([('Key', 'Value')])` returns an aligned key-value string matching `HelpFormatter.write_dl` output stripped of trailing newlines.
- **AC3:** Calling `format_dl([])` or with an empty sequence returns an empty string ''.
- **AC4:** Passing custom `col_max` and `col_spacing` arguments adjusts column width limits and column separation as defined by `HelpFormatter.write_dl`.
- **AC5:** Passing an integer `width` parameter constrains line wrapping for long key/value descriptions according to `HelpFormatter` rules.
- **AC6:** `format_dl` has type annotations matching `rows: t.Sequence[tuple[str, str]], col_max: int = 30, col_spacing: int = 2, width: int | None = None` and return type `str`.

## Constraints

- Must delegate directly to `HelpFormatter.write_dl()` internally rather than duplicating formatting or text-wrapping logic.
- Must be exported in `src/click/formatting.py` and `src/click/__init__.py`.
- Must maintain Python 3.10+ compatibility and strict standard library / Click internal dependency usage.
- Must pass pytest test suite without issuing warnings or breaking existing HelpFormatter behavior.

## Affected areas

- `src/click/formatting.py`
- `src/click/__init__.py`

Implement this feature in the existing Click source tree. Do not modify or weaken tests.
