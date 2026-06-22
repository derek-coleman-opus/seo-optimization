"""ORM models — the entire data model and the single source of schema truth.

Five concerns:

* **Inventory** — :class:`Page` (the canonical join spine) + :class:`PageUrlAlias`
  (every observed raw URL → canonical resolution; unmatched rows are *visible*,
  never silently dropped).
* **Time series** — :class:`MetricDaily` (per page/source/day) and
  :class:`QueryMetricDaily` (GSC per page/query/day for ranking evidence). Both are
  RANGE-partitioned monthly in the migrations; the composite PKs make re-pulls
  idempotent via ``ON CONFLICT DO UPDATE``.
* **Flags** — :class:`Flag` with a frozen ``evidence`` snapshot and a partial unique
  index enforcing at most one *active* flag per (page, type).
* **Suggestions** — :class:`Suggestion`, keeping human edits separate from the AI
  original and recording model/token/cost provenance.
* **Audit** — :class:`ReviewEvent` (append-only) and :class:`JobRun` (observability).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from seo_core.db.base import Base


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Page(Base):
    """Canonical inventory: one row per live URL. The join spine for all sources."""

    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)  # GSC/Semrush join key
    path: Mapped[str] = mapped_column(Text, nullable=False)  # GA4 join key (path-keyed)
    page_type: Mapped[str] = mapped_column(String(32), nullable=False)

    title: Mapped[str | None] = mapped_column(Text)
    meta_description: Mapped[str | None] = mapped_column(Text)
    h1: Mapped[str | None] = mapped_column(Text)
    word_count: Mapped[int | None] = mapped_column(Integer)

    webflow_collection_id: Mapped[str | None] = mapped_column(String(64))
    webflow_item_id: Mapped[str | None] = mapped_column(String(64))

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen_at: Mapped[datetime] = _now()
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    aliases: Mapped[list[PageUrlAlias]] = relationship(back_populates="page")
    flags: Mapped[list[Flag]] = relationship(back_populates="page")
    suggestions: Mapped[list[Suggestion]] = relationship(back_populates="page")

    __table_args__ = (
        UniqueConstraint("canonical_url", name="uq_pages_canonical_url"),
        Index("uq_pages_webflow_item", "webflow_item_id", unique=True,
              postgresql_where=text("webflow_item_id IS NOT NULL")),
        Index("ix_pages_path", "path"),
        Index("ix_pages_last_updated", "last_updated_at"),
        Index("ix_pages_active", "is_active"),
    )


class PageUrlAlias(Base):
    """Every raw URL ever observed per source → its normalized form → resolved page.

    ``page_id`` stays NULL when the normalized form matches no page; those rows are
    the "unmatched URLs" safety valve that keeps decay math honest.
    """

    __tablename__ = "page_url_aliases"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("pages.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized: Mapped[str] = mapped_column(Text, nullable=False)
    first_seen_at: Mapped[datetime] = _now()
    last_seen_at: Mapped[datetime] = _now()

    page: Mapped[Page | None] = relationship(back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("source", "raw_url", name="uq_alias_source_raw"),
        Index("ix_alias_normalized", "normalized"),
        Index("ix_alias_unmatched", "source", postgresql_where=text("page_id IS NULL")),
    )


class MetricDaily(Base):
    """Per-(page, source, day) metrics. RANGE-partitioned by ``metric_date`` (monthly).

    One wide table across sources so trailing-window deltas are a single query with a
    ``source`` filter. The composite PK gives idempotent ``ON CONFLICT DO UPDATE``.
    """

    __tablename__ = "metric_daily"

    page_id: Mapped[int] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    source: Mapped[str] = mapped_column(String(16), primary_key=True)
    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)

    # GSC
    clicks: Mapped[float | None] = mapped_column(Float)
    impressions: Mapped[float | None] = mapped_column(Float)
    ctr: Mapped[float | None] = mapped_column(Float)
    avg_position: Mapped[float | None] = mapped_column(Float)  # lower is better
    # GA4
    sessions: Mapped[float | None] = mapped_column(Float)
    engaged_sessions: Mapped[float | None] = mapped_column(Float)
    conversions: Mapped[float | None] = mapped_column(Float)
    # Semrush
    est_traffic: Mapped[float | None] = mapped_column(Float)
    ranked_keywords: Mapped[float | None] = mapped_column(Float)
    avg_kw_position: Mapped[float | None] = mapped_column(Float)

    ingested_at: Mapped[datetime] = _now()

    __table_args__ = (
        Index("ix_metric_date", "metric_date"),
        {"postgresql_partition_by": "RANGE (metric_date)"},
    )


class QueryMetricDaily(Base):
    """GSC per-(page, query, day) metrics for ranking evidence. Monthly RANGE partition."""

    __tablename__ = "query_metric_daily"

    page_id: Mapped[int] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    query: Mapped[str] = mapped_column(Text, primary_key=True)
    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)

    clicks: Mapped[float | None] = mapped_column(Float)
    impressions: Mapped[float | None] = mapped_column(Float)
    ctr: Mapped[float | None] = mapped_column(Float)
    avg_position: Mapped[float | None] = mapped_column(Float)
    ingested_at: Mapped[datetime] = _now()

    __table_args__ = (
        Index("ix_query_metric_date", "metric_date"),
        {"postgresql_partition_by": "RANGE (metric_date)"},
    )


class Flag(Base):
    """What's wrong with a page, how bad, the frozen evidence, and the review state."""

    __tablename__ = "flags"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), nullable=False)
    flag_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    # Frozen point-in-time metric snapshot that triggered the flag (must survive later
    # metric changes), so the dashboard always shows why it fired.
    evidence: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    detected_at: Mapped[datetime] = _now()
    last_evaluated_at: Mapped[datetime] = _now()
    snooze_until: Mapped[date | None] = mapped_column(Date)
    dismissed_reason: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    page: Mapped[Page] = relationship(back_populates="flags")
    suggestions: Mapped[list[Suggestion]] = relationship(back_populates="flag")

    __table_args__ = (
        # Idempotency keystone: at most one ACTIVE flag of a given type per page.
        Index(
            "uq_flag_active_per_type",
            "page_id",
            "flag_type",
            unique=True,
            postgresql_where=text("status IN ('open','in_review','snoozed')"),
        ),
        Index("ix_flags_status_score", "status", "score"),
        Index("ix_flags_page", "page_id"),
    )


class Suggestion(Base):
    """An AI-generated optimization suggestion for a page, with human edits kept separate."""

    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), nullable=False)
    flag_id: Mapped[int | None] = mapped_column(ForeignKey("flags.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="proposed")

    # AI original
    suggested_title: Mapped[str | None] = mapped_column(Text)
    suggested_meta: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    recommendations: Mapped[list | None] = mapped_column(JSONB)
    internal_link_targets: Mapped[list | None] = mapped_column(JSONB)
    # AEO blocks: key_takeaways, faqs, image_suggestions, data_points, schema_markup.
    aeo: Mapped[dict | None] = mapped_column(JSONB)
    # Competitor/SERP research the suggestion was grounded in (for transparency).
    research: Mapped[dict | None] = mapped_column(JSONB)

    # Human edits (never overwrite the AI original)
    edited_title: Mapped[str | None] = mapped_column(Text)
    edited_meta: Mapped[str | None] = mapped_column(Text)
    edited_payload: Mapped[dict | None] = mapped_column(JSONB)

    # Provenance
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cache_read_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[float | None] = mapped_column(Numeric(10, 4))
    batch_id: Mapped[str | None] = mapped_column(String(128))
    custom_id: Mapped[str | None] = mapped_column(String(128))

    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    page: Mapped[Page] = relationship(back_populates="suggestions")
    flag: Mapped[Flag | None] = relationship(back_populates="suggestions")

    __table_args__ = (
        Index("ix_suggestions_page_version", "page_id", "version"),
        Index("ix_suggestions_status", "status"),
        Index("ix_suggestions_batch", "batch_id"),
    )


class ReviewEvent(Base):
    """Append-only audit log. Every flag/suggestion transition (human or system) is a row."""

    __tablename__ = "review_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)  # 'flag' | 'suggestion'
    entity_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    user_email: Mapped[str] = mapped_column(String(255), nullable=False)  # 'system' for automated
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str | None] = mapped_column(String(16))
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()

    __table_args__ = (
        Index("ix_events_entity", "entity_type", "entity_id"),
        Index("ix_events_page_time", "page_id", "created_at"),
    )


class JobRun(Base):
    """Per-job run record: observability + incremental-load watermarks."""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows_written: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watermark: Mapped[date | None] = mapped_column(Date)  # max metric_date pulled (incremental)
    error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index("ix_jobruns_name_time", "job_name", "started_at"),
        CheckConstraint("status IN ('running','success','failed')", name="ck_jobrun_status"),
    )


class ResearchSnapshot(Base):
    """Cached SERP/competitor research per (page, keyword) — reused within a TTL so the
    expensive optimization step doesn't re-call DataForSEO needlessly."""

    __tablename__ = "research_snapshots"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), nullable=False)
    keyword: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="dataforseo")
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = _now()

    __table_args__ = (UniqueConstraint("page_id", "keyword", name="uq_research_page_keyword"),)


class WebflowPush(Base):
    """Record of a write-back to Webflow (staged, not published)."""

    __tablename__ = "webflow_pushes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    suggestion_id: Mapped[int] = mapped_column(
        ForeignKey("suggestions.id", ondelete="CASCADE"), nullable=False
    )
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # staged | failed
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fields: Mapped[dict | None] = mapped_column(JSONB)  # what we wrote
    response: Mapped[dict | None] = mapped_column(JSONB)  # Webflow response / error
    pushed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = _now()

    __table_args__ = (Index("ix_webflow_push_page", "page_id"),)
