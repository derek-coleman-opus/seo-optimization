"""Domain enumerations, shared by the ORM, the API DTOs, and the flagging logic.

Plain ``StrEnum`` values stored as strings — no native Postgres enum types (which
make migrations painful). Code refers to the members; the DB stores their values.
"""

from __future__ import annotations

from enum import StrEnum


class Source(StrEnum):
    GSC = "gsc"
    GA4 = "ga4"
    SEMRUSH = "semrush"
    WEBFLOW = "webflow"


class PageType(StrEnum):
    CMS_BLOG = "cms_blog"
    CMS_RESOURCE = "cms_resource"
    STATIC = "static"


class FlagType(StrEnum):
    CADENCE_30 = "cadence_30"
    CADENCE_60 = "cadence_60"
    CADENCE_90 = "cadence_90"
    CADENCE_180 = "cadence_180"
    TRAFFIC_DECAY = "traffic_decay"
    RANKING_DECAY = "ranking_decay"

    @property
    def is_cadence(self) -> bool:
        return self.value.startswith("cadence_")


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class FlagStatus(StrEnum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    ACTIONED = "actioned"
    DISMISSED = "dismissed"
    SNOOZED = "snoozed"
    AUTO_RESOLVED = "auto_resolved"


class SuggestionStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    EDITED = "edited"
    DISMISSED = "dismissed"
    SUPERSEDED = "superseded"


class ReviewAction(StrEnum):
    CREATED = "created"
    STATUS_CHANGE = "status_change"
    EDITED = "edited"
    REGENERATED = "regenerated"
    SNOOZED = "snoozed"
    DISMISSED = "dismissed"
    APPLIED = "applied"  # staged to Webflow


#: Flag statuses that count as "active" — at most one active flag of a given type
#: may exist per page (enforced by a partial unique index). Used by reconcile.
ACTIVE_FLAG_STATUSES: frozenset[FlagStatus] = frozenset(
    {FlagStatus.OPEN, FlagStatus.IN_REVIEW, FlagStatus.SNOOZED}
)
