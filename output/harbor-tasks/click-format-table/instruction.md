# Add format_table formatting helper function to click.formatting and click

CLI applications built with Click 8.5.1 frequently need to output tabular data (such as resource lists, status tables, or command execution results) nicely aligned in stdout. While Click provides `HelpFormatter` for formatting CLI option help pages, it lacks a lightweight, general-purpose utility for formatting arbitrary tabular data with headers and dynamic column alignments. Developers currently resort to writing custom text padding code or introducing heavy external dependencies. Adding `format_table` directly to `click.formatting` and exporting it in `click` fulfills this UI formatting requirement cleanly.

## Required behavior

Define `format_table(rows: t.Sequence[t.Sequence[t.Any]], headers: t.Sequence[str] | None = None, padding: int = 2, align: t.Sequence[str] | None = None) -> str` in `click.formatting` and export it in `click.__init__` and top-level `click`.\n\nBehavior Specification:\n1. Parameters & Default Values:\n   - `rows`: Sequence of sequences containing arbitrary values formatted via `str(cell)`.\n   - `headers`: Optional sequence of header strings. Default is `None`.\n   - `padding`: Non-negative integer specifying the number of spaces between adjacent columns. Default is `2`.\n   - `align`: Optional sequence of string alignment specifiers (`'left'`, `'right'`, `'center'`). Default is `None`.\n2. Empty Inputs:\n   - If `rows` is empty (`len(rows) == 0`) and `headers` is `None` or empty (`len(headers) == 0`), return `''` (empty string).\n   - If `headers` is provided and `rows` is empty, format and return only the header line.\n3. Ragged Rows & Column Count:\n   - Total column count `N` is calculated as `max([len(headers) if headers is not None else 0] + [len(r) for r in rows])`.\n   - Any row or header with fewer than `N` elements is deterministically padded with `''` (empty string) for missing trailing cells without raising `IndexError`.\n4. Column Widths & Alignment:\n   - Column width `W_i` for column `i` (0 <= i < N) is `max(len(str(cell)))` across the header cell at index `i` (if present) and all row cells at index `i`.\n   - Alignment for column `i` is `align[i]` if `align` is provided and `i < len(align)`, otherwise `'left'`.\n   - Left alignment pads using `str(cell).ljust(W_i)`, right alignment uses `str(cell).rjust(W_i)`, and center alignment uses `str(cell).center(W_i)`.\n5. Error Handling:\n   - If `padding` is negative (`padding < 0`), raise `ValueError`.\n   - If `padding` is not an `int` (e.g. `float` or `str`), raise `TypeError`.\n   - If any value in `align` is not one of `'left'`, `'right'`, or `'center'`, raise `ValueError`.\n6. Rendering Output:\n   - Formatted cell strings in each row are joined by `' ' * padding`.\n   - Trailing whitespace on each line is stripped (`line.rstrip()`).\n   - Output lines are joined with `\n` with no trailing newline at the end of the returned string.

## Acceptance criteria

- **AC1:** format_table is defined in click.formatting and exported in click.__init__, with signature format_table(rows: Sequence[Sequence[Any]], headers: Sequence[str] | None = None, padding: int = 2, align: Sequence[str] | None = None) -> str.
- **AC2:** format_table returns '' when rows is empty and headers is None or empty. When headers is provided with empty rows, it returns a single formatted header line with trailing whitespace stripped.
- **AC3:** format_table computes column widths dynamically based on max cell length across headers and rows, separating adjacent columns by ' ' * padding.
- **AC4:** format_table handles ragged rows and ragged headers (fewer elements than total column count) by padding missing cells with '' without raising IndexError.
- **AC5:** format_table applies column alignment according to the align sequence using 'left' (ljust), 'right' (rjust), and 'center' (center), defaulting to 'left' for unspecified columns.
- **AC6:** format_table raises ValueError when padding < 0 or when align contains values other than 'left', 'right', or 'center', and raises TypeError if padding is not an integer.
- **AC7:** Trailing whitespace is stripped from each rendered line, and lines are joined by '\n' without a trailing newline at the end of the returned string.

## Constraints

- Must use standard library Python modules only.
- Must export format_table in click.__all__ and click.formatting.__all__.
- Must preserve existing HelpFormatter API and functionality in click.formatting.
- Must execute cleanly under pytest with -W error.

## Affected areas

- `src/click/formatting.py`
- `src/click/__init__.py`

Implement this feature in the existing Click source tree. Do not modify or weaken tests.
