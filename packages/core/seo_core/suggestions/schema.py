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


class FaqItem(BaseModel):
    question: str
    answer: str = Field(description="Concise, direct answer (good for AEO / featured snippets).")


class ImageSuggestion(BaseModel):
    placement: str = Field(description="Where on the page this image/visual belongs.")
    alt_text: str = Field(description="Descriptive alt text for accessibility + SEO.")
    caption: str = ""
    rationale: str = ""


class DataPoint(BaseModel):
    claim: str = Field(description="A specific stat/fact to add, with a number where possible.")
    source_url: str = Field(default="", description="Citable source for the claim.")


class OptimizationSuggestion(BaseModel):
    suggested_title: str = Field(description="Rewritten <title>, <= 60 chars ideally.")
    suggested_meta: str = Field(description="Rewritten meta description, <= 155 chars ideally.")
    summary: str = Field(description="1-2 sentence rationale for why this page needs work.")
    recommendations: list[Recommendation]
    # Answer-Engine-Optimization (AEO) blocks
    key_takeaways: list[str] = Field(
        default_factory=list, description="3-6 scannable takeaways for the top of the page."
    )
    faqs: list[FaqItem] = Field(
        default_factory=list, description="FAQ Q&As drawn from People-Also-Ask / related intents."
    )
    image_suggestions: list[ImageSuggestion] = Field(default_factory=list)
    data_points: list[DataPoint] = Field(
        default_factory=list, description="Quality stats/facts (with sources) to add credibility."
    )
    schema_markup: list[str] = Field(
        default_factory=list, description="Structured-data types to add, e.g. FAQPage, Article."
    )
    internal_link_targets: list[InternalLink] = Field(default_factory=list)
