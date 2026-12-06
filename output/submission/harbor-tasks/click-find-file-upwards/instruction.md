# Add find_file_upwards utility for hierarchical config file discovery

CLI applications built with Click often need to discover configuration files (such as pyproject.toml, .git, or custom config files) by searching the current directory and traversing parent directories up to the filesystem root or a stopping boundary. Currently, Click provides get_app_dir for user/system config directories, but lacks a utility function to discover local project-level configuration files upwards from a given directory.

## Required behavior

Export find_file_upwards(filename: str, start_dir: str | os.PathLike[str] | None = None, stop_dir: str | os.PathLike[str] | None = None) -> str | None in click.utils and re-export it in click.__init__ (and include in click.__all__). Parameters: filename (str) is the target file name to find (exact match only; no glob or wildcard expansion). Raise ValueError if filename is empty or contains path separators ('/' or '\\'). start_dir defaults to os.getcwd() if None; it is resolved to an absolute path via os.path.abspath(os.fspath(start_dir)). If start_dir points to an existing regular file, its parent directory (os.path.dirname(start_dir)) is used as the starting search directory. stop_dir (optional) specifies the boundary directory for traversal. If provided, stop_dir is resolved to an absolute path (if pointing to a file, its parent directory is used). Search traversal: starting at current = start_dir, check if os.path.isfile(os.path.join(current, filename)) is True. If found, return the absolute path as str. If stop_dir is set and current == stop_dir, stop searching after checking current and return None. Otherwise, move to parent = os.path.dirname(current). If parent == current (filesystem root reached), stop searching and return None. Set current = parent and repeat.

## Acceptance criteria

- **AC1:** Function find_file_upwards is accessible via click.find_file_upwards and click.utils.find_file_upwards with signature (filename: str, start_dir=None, stop_dir=None) -> str | None.
- **AC2:** Returns the absolute path of filename as a string when present in start_dir.
- **AC3:** Recursively walks up parent directories and returns the absolute path of filename when found in a parent directory above start_dir.
- **AC4:** When start_dir is a path pointing to an existing file, search begins from the directory containing that file.
- **AC5:** Respects stop_dir (inclusive), returning the file path if found in or below stop_dir, but returning None if the file only exists in directories above stop_dir.
- **AC6:** Returns None when filename does not exist in start_dir or any parent directory up to the filesystem root.
- **AC7:** Raises ValueError when filename is empty or contains path separator characters ('/' or '\\').

## Constraints

- Standard library modules only (os, pathlib, typing).
- Must re-export find_file_upwards in click/__init__.py and include in __all__.
- Must not alter existing behavior of click.utils or other click exports.
- All pytest tests must pass under warning-as-error (filterwarnings = error).

## Affected areas

- `src/click/utils.py`
- `src/click/__init__.py`

Implement this feature in the existing Click source tree. Do not modify or weaken tests.
