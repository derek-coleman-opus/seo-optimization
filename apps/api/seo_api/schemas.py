"""Response DTOs (separate from ORM models)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class QueueItem(BaseModel):
    id: int
    page_id: int
    path: str
    title: str | None
    page_type: str
    flag_type: str
    severity: str
    score: float
    status: str
    detected_at: datetime
    evidence: dict
    latest_suggestion_status: str | None = None


class FlagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    flag_type: str
    severity: str
    score: float
    status: str
    evidence: dict
    detected_at: datetime
    last_evaluated_at: datetime
    snooze_until: date | None = None
    dismissed_reason: str | None = None


class SuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    flag_id: int | None
    version: int
    status: str
    suggested_title: str | None
    suggested_meta: str | None
    summary: str | None
    recommendations: list[Any] | None
    internal_link_targets: list[Any] | None
    aeo: dict | None = None
    research: list[Any] | None = None
    edited_title: str | None
    edited_meta: str | None
    edited_payload: dict | None
    model: str | None
    cost_usd: float | None
    generated_at: datetime | None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    entity_type: str
    entity_id: int
    user_email: str
    action: str
    from_status: str | None
    to_status: str | None
    detail: dict | None
    created_at: datetime


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    canonical_url: str
    path: str
    page_type: str
    title: str | None
    meta_description: str | None
    h1: str | None
    word_count: int | None
    published_at: datetime | None
    last_updated_at: datetime | None


class WebflowPushOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    suggestion_id: int
    page_id: int
    status: str
    published: bool
    fields: dict | None
    response: dict | None
    pushed_by: str
    created_at: datetime


class PageDetailOut(BaseModel):
    page: PageOut
    metrics: dict[str, list[dict]]
    flags: list[FlagOut]
    suggestions: list[SuggestionOut]
    events: list[EventOut]
    webflow_pushes: list[WebflowPushOut] = []


class OptimizeBody(BaseModel):
    page_ids: list[int]


class DismissBody(BaseModel):
    reason: str = ""


class SnoozeBody(BaseModel):
    until: date


class EditBody(BaseModel):
    title: str | None = None
    meta: str | None = None
    payload: dict | None = None


class MeOut(BaseModel):
    user: str
    is_admin: bool
