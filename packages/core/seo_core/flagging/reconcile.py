"""Idempotent reconciliation of flag candidates against existing DB flags.

This is what makes repeated scheduled runs safe: running the pass N times on
unchanged data is a no-op after the first (only ``last_evaluated_at`` ticks).

Rules:

* An **active** flag of the same type (for cadence, the same *family*) is UPDATEd
  in place — score/evidence/severity refresh, but a human-set ``in_review`` status
  is never reset.
* A candidate with no active flag opens a fresh one (cadence is additionally gated
  by the re-flag cooldown so a page reviewed at a given freshness isn't re-opened).
* An active flag with no matching candidate (the page recovered / was refreshed) is
  ``auto_resolved`` — never deleted.
* A snoozed flag whose ``snooze_until`` has passed re-opens.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import FlaggingThresholds
from seo_core.db.models import Flag, ReviewEvent
from seo_core.enums import ACTIVE_FLAG_STATUSES, FlagStatus, FlagType, ReviewAction
from seo_core.flagging.types import FlagCandidate, PageInput


async def _emit(
    session: AsyncSession,
    *,
    flag: Flag,
    action: ReviewAction,
    from_status: str | None = None,
    to_status: str | None = None,
    detail: dict | None = None,
) -> None:
    session.add(
        ReviewEvent(
            entity_type="flag",
            entity_id=flag.id,
            page_id=flag.page_id,
            user_email="system",
            action=action.value,
            from_status=from_status,
            to_status=to_status,
            detail=detail,
        )
    )


def _apply_signals(flag: Flag, c: FlagCandidate, now: datetime) -> None:
    """Refresh the mutable fields of an existing flag from a fresh candidate."""
    flag.flag_type = c.flag_type.value  # cadence milestone may have advanced
    flag.severity = c.severity.value
    flag.score = c.score
    flag.evidence = c.evidence
    flag.last_evaluated_at = now


def _new_flag(page_id: int, c: FlagCandidate, now: datetime) -> Flag:
    return Flag(
        page_id=page_id,
        flag_type=c.flag_type.value,
        severity=c.severity.value,
        score=c.score,
        status=FlagStatus.OPEN.value,
        evidence=c.evidence,
        detected_at=now,
        last_evaluated_at=now,
    )


def _should_open_cadence(
    page: PageInput, c: FlagCandidate, as_of: date, t: FlaggingThresholds
) -> bool:
    """Re-flag avoidance: don't re-open cadence at a freshness already reviewed."""
    reference = date.fromisoformat(c.evidence["reference_date"])
    if page.last_reviewed_reference is None:
        return True
    if reference > page.last_reviewed_reference:
        return True  # content was republished → new freshness clock
    if page.last_cadence_resolved_on is not None:
        if (as_of - page.last_cadence_resolved_on).days >= t.cadence_cooldown_days:
            return True  # cooldown elapsed → re-surface an untouched stale page
    return False


async def reconcile_page(
    session: AsyncSession,
    page: PageInput,
    candidates: list[FlagCandidate],
    as_of: date,
    t: FlaggingThresholds,
) -> None:
    now = datetime.now(UTC)
    rows = (
        (
            await session.execute(
                select(Flag).where(
                    Flag.page_id == page.page_id,
                    Flag.status.in_([s.value for s in ACTIVE_FLAG_STATUSES]),
                )
            )
        )
        .scalars()
        .all()
    )
    active_by_type: dict[str, Flag] = {f.flag_type: f for f in rows}
    active_cadence = next((f for f in rows if FlagType(f.flag_type).is_cadence), None)

    def _maybe_unsnooze(flag: Flag) -> None:
        if (
            flag.status == FlagStatus.SNOOZED.value
            and flag.snooze_until is not None
            and flag.snooze_until <= as_of
        ):
            flag.status = FlagStatus.OPEN.value

    for c in candidates:
        if c.flag_type.is_cadence:
            if active_cadence is not None:
                _apply_signals(active_cadence, c, now)
                _maybe_unsnooze(active_cadence)
            elif _should_open_cadence(page, c, as_of, t):
                flag = _new_flag(page.page_id, c, now)
                session.add(flag)
                await session.flush()
                await _emit(session, flag=flag, action=ReviewAction.CREATED,
                            to_status=FlagStatus.OPEN.value)
        else:
            existing = active_by_type.get(c.flag_type.value)
            if existing is not None:
                _apply_signals(existing, c, now)
                _maybe_unsnooze(existing)
            else:
                flag = _new_flag(page.page_id, c, now)
                session.add(flag)
                await session.flush()
                await _emit(session, flag=flag, action=ReviewAction.CREATED,
                            to_status=FlagStatus.OPEN.value)

    # Auto-resolve active flags that are no longer true (recovered / refreshed).
    cadence_present = any(c.flag_type.is_cadence for c in candidates)
    candidate_types = {c.flag_type.value for c in candidates}
    for f in rows:
        is_cadence = FlagType(f.flag_type).is_cadence
        gone = (not cadence_present) if is_cadence else (f.flag_type not in candidate_types)
        if gone:
            prev = f.status
            f.status = FlagStatus.AUTO_RESOLVED.value
            f.last_evaluated_at = now
            await _emit(
                session,
                flag=f,
                action=ReviewAction.STATUS_CHANGE,
                from_status=prev,
                to_status=FlagStatus.AUTO_RESOLVED.value,
                detail={"reason": "no longer detected"},
            )
