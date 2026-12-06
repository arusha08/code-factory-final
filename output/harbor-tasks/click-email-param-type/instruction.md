# EmailParamType for Validate and Normalize Email Parameters

CLI applications developed with Click 8.5.1 frequently accept email addresses as options or arguments. Currently, developers must write custom validation logic or regexes across different CLI commands. Click lacks a built-in `EmailParamType` class and singleton `EMAIL` instance to validate and normalize email address parameters according to standard structural rules.

## Required behavior

Implement `EmailParamType` in `click.types` and export `EmailParamType`, singleton instance `EMAIL = EmailParamType()`, and alias `Email = EmailParamType` in `click.types` and `click.__init__`.

`EmailParamType` signature:
`class EmailParamType(ParamType):` 
`  name: str = 'email'`
`  def __init__(self, allow_display_name: bool = False) -> None:`

Method signature:
`def convert(self, value: Any, param: Optional[Parameter], ctx: Optional[Context]) -> str:`

Validation and Normalization Logic:
1. If `value` is not a `str`, or is an empty/whitespace-only string, or contains control characters (ASCII 0-31, 127), fail validation via `self.fail(f"{value!r} is not a valid email address.", param, ctx)` which raises `click.BadParameter`.
2. When `allow_display_name=False`:
   - Spaces or angle brackets `<`/`>` are forbidden.
   - The string must contain exactly one `@` symbol separating the local part and domain part (`local@domain`).
3. When `allow_display_name=True`:
   - Input may be formatted either as a standard address (`user@example.com`) or with a display name and angle brackets (`Display Name <user@example.com>`).
   - If angle brackets `<...>` are present at the end of the string, the substring inside `<` and `>` is extracted as the email address to validate. Text before `<` is stripped of leading/trailing whitespace and treated as the display name. If quotes surround the display name, they are preserved/stripped cleanly. Any trailing text after `>` is invalid.
4. Local Part Rules:
   - Length must be between 1 and 64 characters (inclusive).
   - Allowed characters: ASCII letters (`a-z`, `A-Z`), digits (`0-9`), and special characters `!#$%&'*+-/=?^_`{|}~.`.
   - Dot `.` characters must not appear at the start or end of the local part, nor consecutively (`..`).
5. Domain Part Rules:
   - Total length must be between 1 and 253 characters (inclusive).
   - Must contain at least one `.` separating domain labels.
   - Domain labels: 1 to 63 characters each, containing only ASCII letters (`a-z`, `A-Z`), digits (`0-9`), and hyphens (`-`). Labels must not start or end with a hyphen.
   - TLD (top-level domain, after the last dot): must be at least 2 characters long and consist solely of ASCII letters (`a-z`, `A-Z`).
6. On validation failure, call `self.fail(f"{value!r} is not a valid email address.", param, ctx)` which raises `click.BadParameter`.

## Acceptance criteria

- AC1: EMAIL.convert('user@example.com', None, None) returns 'user@example.com' and EmailParamType().name equals 'email'.
- AC2: EmailParamType().convert raises click.BadParameter on invalid local parts such as empty local part ('@example.com'), >64 chars local part, consecutive dots ('usr..name@example.com'), or leading/trailing dots ('.user@example.com').
- AC3: EmailParamType().convert raises click.BadParameter on invalid domains such as missing TLD ('user@domain'), single-char TLD ('user@domain.c'), numeric TLD ('user@domain.123'), or domain label starting/ending with hyphen ('user@-domain.com').
- AC4: EmailParamType(allow_display_name=False).convert('John Doe <john@example.com>', None, None) raises click.BadParameter, whereas EmailParamType(allow_display_name=True).convert('John Doe <john@example.com>', None, None) succeeds and returns 'John Doe <john@example.com>'.
- AC5: EmailParamType, EMAIL, and Email (alias of EmailParamType) are exported by both click.types and click.
- AC6: Non-string input types or inputs containing control characters (e.g. '\n', '\r', '\t') raise click.BadParameter.

## Constraints

- Must use Python standard library only (re, string, etc.); no external email parser dependencies (e.g., email-validator).
- Must strictly subclass click.ParamType.
- Must be exported in both click.types and click.__init__.
- Must raise click.BadParameter via self.fail(...) on invalid input.

Implement this feature in the existing Click source tree. Do not modify or weaken tests.
