"""Locate the Python interpreter that runs the *target repository's* code."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def target_python() -> str:
    """Interpreter that has the target repository installed (editable).

    Order: TARGET_PYTHON environment variable, then .venv-click in the current
    folder, then the interpreter running the factory itself.
    """
    override = os.environ.get("TARGET_PYTHON")
    if override:
        return override
    for candidate in (Path(".venv-click/Scripts/python.exe"), Path(".venv-click/bin/python")):
        if candidate.is_file():
            return str(candidate.resolve())
    return sys.executable