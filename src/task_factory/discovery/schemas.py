"""Pydantic schemas for candidate generation and selection (Member B internal contracts)."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ProposedSymbol(BaseModel):
    name: str = Field(description="Exact symbol name, e.g. 'IPAddressType' or 'format_table'")
    kind: Literal["class", "function", "method", "constant", "parameter"]
    module: str = Field(description="Target dotted module path, e.g. 'click.types'")
    signature: str = Field(description="Clean Python signature with type annotations")
    summary: str = Field(description="One-sentence description of what this symbol does")


class FeatureCandidate(BaseModel):
    candidate_id: str = Field(description="Unique ID like 'CAND_001'")
    title: str = Field(description="Short, clear feature title")
    category: Literal[
        "param_type",
        "formatting_ui",
        "utility",
        "exception_handling",
        "decorator_extension",
    ]
    difficulty: Literal["medium", "hard"]
    problem_statement: str = Field(
        description="Clear user/developer problem this feature solves in Click"
    )
    proposed_api_summary: str = Field(
        description="How developers use the new feature, including export locations (e.g. click.__init__)"
    )
    new_symbols: list[ProposedSymbol] = Field(
        description="1 to 4 new classes, functions, or parameters introduced by this feature",
    )
    target_files: list[str] = Field(
        description="Relative source file paths in Click to modify (e.g. ['src/click/types.py', 'src/click/__init__.py'])",
    )
    acceptance_criteria: list[str] = Field(
        description="3 to 6 concrete, testable behavioral requirements (AC1, AC2, ...)",
    )
    novelty_rationale: str = Field(
        description="Why this feature does not duplicate any existing Click 8.5.1 API or recent changelog entry"
    )


class CandidateBatch(BaseModel):
    candidates: list[FeatureCandidate] = Field(
        description="Exactly 12 distinct feature candidates (CAND_001 through CAND_012)"
    )