"""Event-level research data (work step 11).

One ResearchEvent row PER TRIGGER (tab_switch / idle). Rows are created at
trigger time — if the participant closes everything mid-session, the data up
to that moment is already persisted. Return info is patched onto the latest
open row; each new trigger (and session end) closes out the previous row's
reading-time window.
"""

from __future__ import annotations

import random
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import ADMIN_EXPORT_KEY, NEUTRAL_RATIO
from app.database import models
from app.database.db_setup import get_db
from app.services.security import get_current_user

router = APIRouter(prefix="/api/research", tags=["Research"])


def pick_condition() -> str:
    """Per-trigger condition. NEUTRAL_RATIO of triggers get 'neutral'
    (currently 0.0 → everything 'personalized')."""
    return "neutral" if random.random() < NEUTRAL_RATIO else "personalized"


def _active_session_id(db: Session, user_id: int) -> int | None:
    s = (
        db.query(models.Session)
        .filter(models.Session.user_id == user_id,
                models.Session.ended_at.is_(None))
        .order_by(models.Session.started_at.desc())
        .first()
    )
    return s.id if s else None


def _latest_open_event(db: Session, user_id: int) -> models.ResearchEvent | None:
    """The most recent trigger that hasn't been marked returned yet."""
    return (
        db.query(models.ResearchEvent)
        .filter(models.ResearchEvent.participant_id == user_id,
                models.ResearchEvent.returned_to_reading == 0)
        .order_by(models.ResearchEvent.event_timestamp.desc())
        .first()
    )


def _close_previous_window(db: Session, user_id: int, now: datetime) -> None:
    """A new trigger arrived: the previous returned event's reading window
    ends now → fill reading_time_after_return + repeated_disengagement."""
    prev = (
        db.query(models.ResearchEvent)
        .filter(models.ResearchEvent.participant_id == user_id,
                models.ResearchEvent.returned_to_reading == 1,
                models.ResearchEvent.reading_time_after_return.is_(None))
        .order_by(models.ResearchEvent.event_timestamp.desc())
        .first()
    )
    if prev is not None and prev.return_timestamp is not None:
        delta = (now - prev.return_timestamp).total_seconds()
        prev.reading_time_after_return = max(0.0, delta)
        prev.repeated_disengagement_after_return = 1


@router.post("/event", status_code=status.HTTP_201_CREATED)
def create_event(
    data: dict,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Creates one trigger row. Body:
      { "event_type": "tab_switch" | "idle",
        "reminder_shown": bool (optional — in-app overlays know immediately) }
    """
    event_type = (data.get("event_type") or "").strip()
    if event_type not in ("tab_switch", "idle"):
        raise HTTPException(status_code=422, detail="event_type must be tab_switch or idle")

    now = datetime.utcnow()
    _close_previous_window(db, current_user.id, now)

    event = models.ResearchEvent(
        participant_id=current_user.id,
        session_id=_active_session_id(db, current_user.id),
        event_type=event_type,
        event_timestamp=now,
        condition_assigned=pick_condition(),
        reminder_shown_timestamp=now if data.get("reminder_shown") else None,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return {"ok": True, "event_id": event.id,
            "condition": event.condition_assigned}


@router.post("/event/reminder-shown", status_code=status.HTTP_200_OK)
def mark_reminder_shown(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Called (by the extension) when its overlay is actually displayed —
    stamps reminder_shown_timestamp on the latest open trigger."""
    event = _latest_open_event(db, current_user.id)
    if event is None:
        return {"ok": False, "detail": "no open trigger"}
    if event.reminder_shown_timestamp is None:
        event.reminder_shown_timestamp = datetime.utcnow()
        db.commit()
    return {"ok": True, "event_id": event.id}


@router.post("/event/return", status_code=status.HTTP_200_OK)
def mark_return(
    data: dict | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    The participant is back at the reading. Patches the latest open trigger:
      { "dismissed": bool (tapped the overlay away),
        "clicked_return": bool (used the overlay's return button) }
    Latency is computed server-side.
    """
    event = _latest_open_event(db, current_user.id)
    if event is None:
        return {"ok": False, "detail": "no open trigger"}

    now = datetime.utcnow()
    event.returned_to_reading = 1
    event.return_timestamp = now
    event.return_latency_seconds = max(
        0.0, (now - event.event_timestamp).total_seconds())
    if (data or {}).get("dismissed"):
        event.dismissed = 1
    if (data or {}).get("clicked_return"):
        event.clicked_return = 1
    db.commit()
    return {"ok": True, "event_id": event.id,
            "latency": event.return_latency_seconds}


@router.post("/session-closed", status_code=status.HTTP_200_OK)
def session_closed(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Session ended: close the last returned event's reading window with
    repeated_disengagement = false (no further trigger followed)."""
    now = datetime.utcnow()
    prev = (
        db.query(models.ResearchEvent)
        .filter(models.ResearchEvent.participant_id == current_user.id,
                models.ResearchEvent.returned_to_reading == 1,
                models.ResearchEvent.reading_time_after_return.is_(None))
        .order_by(models.ResearchEvent.event_timestamp.desc())
        .first()
    )
    if prev is not None and prev.return_timestamp is not None:
        prev.reading_time_after_return = max(
            0.0, (now - prev.return_timestamp).total_seconds())
        prev.repeated_disengagement_after_return = 0
        db.commit()
    return {"ok": True}


# ─────────────────────────────
# EXPORT (research data dump)
# ─────────────────────────────
@router.get("/export")
def export_data(key: str, db: Session = Depends(get_db)):
    """Dumps all research-relevant tables as JSON. Protected by
    ADMIN_EXPORT_KEY (config/env). Usage: /api/research/export?key=..."""
    if key != ADMIN_EXPORT_KEY:
        raise HTTPException(status_code=403, detail="Invalid export key")

    def rows(model, exclude=()):
        out = []
        for r in db.query(model).all():
            d = {}
            for c in model.__table__.columns:
                if c.name in exclude:
                    continue
                v = getattr(r, c.name)
                d[c.name] = v.isoformat() if isinstance(v, datetime) else v
            out.append(d)
        return out

    return {
        "exported_at": datetime.utcnow().isoformat(),
        "users": rows(models.User, exclude=("password_hash",)),
        "participant_profiles": rows(models.ParticipantProfile),
        "eft_episodes": rows(models.EFTEpisode),
        "sessions": rows(models.Session),
        "research_events": rows(models.ResearchEvent),
        "study_feedback": rows(models.StudyFeedback),
        "event_logs": rows(models.EventLog),
        "reminder_assets": rows(models.ReminderAsset),
    }
