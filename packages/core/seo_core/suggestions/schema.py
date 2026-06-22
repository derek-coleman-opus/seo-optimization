"""Structured-output schema for an optimization suggestion.

Used as the Claude ``output_config.format`` so the model returns machine-parseable
JSON that maps 1:1 onto the ``suggestions`` table columns.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RecommendationType = Literal[
    "title", "meta", "heading", "content_gap", "internal_link", "freshness", "keyword"
]


class Recommendation(BaseModel):
    type: RecommendationType
    priority: Literal["high", "medium", "low"]
    detail: str = Field(description="Concrete, actionable instruction for the editor.")
    target_queries: list[str] = Field(
        default_factory=list, description="Search queries this recommendation targets."
    )


class InternalLink(BaseModel):
    anchor_text: str
    target_url: str
    rationale: str = ""


class OptimizationSuggestion(BaseModel):
    suggested_title: str = Field(description="Rewritten <title>, <= 60 chars ideally.")
    suggested_meta: str = Field(description="Rewritten meta description, <= 155 chars ideally.")
    summary: str = Field(description="1-2 sentence rationale for why this page needs work.")
    recommendations: list[Recommendation]
    internal_link_targets: list[InternalLink] = Field(default_factory=list)
