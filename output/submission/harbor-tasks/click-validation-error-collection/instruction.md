# ValidationErrorCollection Exception for Multiple Errors

When validating complex configuration objects or multiple interdependent options in Click commands, developers need a way to collect and report all validation failures simultaneously rather than failing fast on the first error. Existing Click exception classes (such as UsageError and BadParameter) represent single failure points. Adding a ValidationErrorCollection exception allows applications to aggregate multiple string messages or UsageError instances and render them formatted together in CLI output while maintaining Click's standard exit code behavior.

## Required behavior

Implement `ValidationErrorCollection` in `click.exceptions` and export it in `click` (`click.__init__`).

Class Signature & Structure:
- `class ValidationErrorCollection(click.UsageError)`
- Inherits `exit_code = 2` directly from `click.UsageError`.

Constructor:
`def __init__(self, errors: typing.Sequence[str | click.UsageError], message: str | None = None, ctx: click.Context | None = None) -> None`
- `errors`: A sequence containing strings or `UsageError` instances (or subclasses like `BadParameter`). If `errors` is empty (length 0), raise `ValueError("ValidationErrorCollection requires at least one error.")`.
- `self.errors`: List of `click.UsageError`. String items in `errors` are converted to `click.UsageError(item, ctx=ctx)`. `click.UsageError` items are kept as-is (if an item's `ctx` is `None` and `ctx` is provided to `ValidationErrorCollection`, its `ctx` is updated to `ctx`).
- `self.message`: A string representing the header line. If `message` is `None`, default to `f"{len(self.errors)} validation error(s):"`. If `message` is provided, set `self.message` to `message`.
- `self.ctx`: Set to `ctx`.

Message Formatting:
- Override `format_message(self) -> str` to return a multiline string:
  - The first line is `self.message`.
  - Each subsequent line corresponds to an error in `self.errors` formatted as `  - {err.format_message()}` (indented by 2 spaces, followed by hyphen, space, and the error's formatted message).

Exports:
- `ValidationErrorCollection` must be exported in `click.exceptions.__all__` and `click.__all__` (via `click.__init__`).

## Acceptance criteria

- **AC1:** ValidationErrorCollection is exported in click and click.exceptions, and inherits directly from click.UsageError with exit_code equal to 2.
- **AC2:** Initializing ValidationErrorCollection with an empty errors sequence raises a ValueError with the message 'ValidationErrorCollection requires at least one error.'.
- **AC3:** Initializing ValidationErrorCollection with a sequence of strings wraps each string into a click.UsageError in self.errors and sets self.message to f'{len(self.errors)} validation error(s):'.
- **AC4:** Initializing ValidationErrorCollection with existing UsageError/BadParameter instances preserves their instance types in self.errors, updating their ctx attribute if it was None and constructor ctx was provided.
- **AC5:** Initializing ValidationErrorCollection with a custom message string overrides self.message with that custom string.
- **AC6:** format_message() returns a string where the header self.message is followed on subsequent lines by bullet points indented with '  - ' for each error's formatted message.
- **AC7:** Raising ValidationErrorCollection inside a Click command invoked via CliRunner results in an exit code of 2 and outputs the header and bulleted error list to standard error/output.

## Constraints

- Must be implemented using Python standard library and existing Click internal utilities.
- Must strictly maintain backward compatibility with existing Click exceptions.
- ValidationErrorCollection must be importable from click and click.exceptions.
- Must pass all typing checks and pytest suites without warnings.

## Affected areas

- `src/click/exceptions.py`
- `src/click/__init__.py`

Implement this feature in the existing Click source tree. Do not modify or weaken tests.
