from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import models
from app.database.db_setup import get_db
from app.services.security import get_current_user
from app.services.image_service import (
    generate_reminder,
    generate_reminder_set,
    create_placeholder_reminder,
    FALLBACK_CUE,
)

router = APIRouter(prefix="/api/extension", tags=["Extension"])

# In-memory set of users currently in an active study session. The extension
# gates its overlay on THIS (fetched from the backend) rather than on a
# website→extension message, so tab-switch reminders don't depend on the
# extension ID or message delivery. Single-process study server → fine;
# ephemeral by design (a restart just means no session is active).
_ACTIVE_STUDY_USERS: set[int] = set()


def default_image_url_for_user(user_id: int) -> str:
    return f"https://picsum.photos/seed/moirai-user-{user_id}/900/600"


@router.post("/session")
def set_session_active(
    data: dict | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Marks the current user's study session active/inactive. The extension
    reads this to decide whether to show reminders on tab switches."""
    active = bool((data or {}).get("active", False))
    if active:
        _ACTIVE_STUDY_USERS.add(current_user.id)
    else:
        _ACTIVE_STUDY_USERS.discard(current_user.id)
    return {"ok": True, "study_active": active}


@router.get("/status")
def extension_status(
    current_user: models.User = Depends(get_current_user),
):
    """Lightweight poll for the extension: is a study session active for this
    (token's) user right now?"""
    return {
        "ok": True,
        "user_id": current_user.id,
        "study_active": current_user.id in _ACTIVE_STUDY_USERS,
    }


def _is_generated(reminder: models.ExtensionReminder | None) -> bool:
    return reminder is not None and (reminder.image_url or "").startswith("/static/")


@router.post("/ensure-reminder")
def ensure_reminder(
    data: dict | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Ensures the user has a personalized reminder (AI image + cue) generated
    from their confirmed EFT episode. Idempotent: if a generated reminder
    already exists it is returned as-is, unless `{"regenerate": true}` is
    passed in the body.
    """
    regenerate = bool((data or {}).get("regenerate", False))
    # Work step 8 debugging: {"placeholder": true} stores a placeholder image
    # under the user's id — tests the full pipeline without OpenAI cost.
    placeholder = bool((data or {}).get("placeholder", False))
    # Work step 10: {"generate_set": true} → 3 real images + cues.
    generate_set = bool((data or {}).get("generate_set", False))

    reminder = (
        db.query(models.ExtensionReminder)
        .filter(models.ExtensionReminder.user_id == current_user.id)
        .first()
    )

    if generate_set:
        # Debug phase: 1 image per participant (configurable; the real study
        # flow requests 3 for rotation without repetition).
        # Keep image-generation cost bounded even if a client sends a larger
        # value manually.
        count = max(1, min(int((data or {}).get("count", 1)), 3))
        existing = (
            db.query(models.ReminderAsset)
            .filter(models.ReminderAsset.user_id == current_user.id)
            .count()
        )
        if existing >= count and not regenerate:
            assets = (
                db.query(models.ReminderAsset)
                .filter(models.ReminderAsset.user_id == current_user.id)
                .order_by(models.ReminderAsset.asset_index)
                .all()
            )
        else:
            assets = generate_reminder_set(db, current_user, count=count)
        return {
            "ok": True,
            "user_id": current_user.id,
            "generated": len(assets) > 0,
            "assets": [
                {"index": a.asset_index, "image_url": a.image_url, "cue": a.cue}
                for a in assets
            ],
        }

    if placeholder:
        reminder = create_placeholder_reminder(db, current_user)
        generated = _is_generated(reminder)
    elif _is_generated(reminder) and not regenerate:
        generated = True
    else:
        reminder = generate_reminder(db, current_user)
        generated = _is_generated(reminder)

    return {
        "ok": True,
        "user_id": current_user.id,
        "image_url": reminder.image_url,
        "cue": reminder.cue,
        "generated": generated,
    }


@router.get("/reminder-set")
def reminder_set(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """All reminder assets for this user (the extension + in-app overlay
    rotate through them). Falls back to the single active reminder."""
    assets = (
        db.query(models.ReminderAsset)
        .filter(models.ReminderAsset.user_id == current_user.id)
        .order_by(models.ReminderAsset.asset_index)
        .all()
    )
    if assets:
        return {
            "ok": True,
            "assets": [
                {"index": a.asset_index, "image_url": a.image_url, "cue": a.cue}
                for a in assets
            ],
        }

    reminder = (
        db.query(models.ExtensionReminder)
        .filter(models.ExtensionReminder.user_id == current_user.id)
        .first()
    )
    if reminder is None:
        return {"ok": True, "assets": []}
    return {
        "ok": True,
        "assets": [{"index": 0, "image_url": reminder.image_url,
                    "cue": reminder.cue}],
    }


@router.get("/active-reminder")
def active_reminder(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    reminder = (
        db.query(models.ExtensionReminder)
        .filter(models.ExtensionReminder.user_id == current_user.id)
        .first()
    )

    if reminder is None:
        # Fallback so the extension always has something to show; the real
        # personalized reminder is created via /ensure-reminder.
        reminder = models.ExtensionReminder(
            user_id=current_user.id,
            image_url=default_image_url_for_user(current_user.id),
            cue=FALLBACK_CUE,
        )
        db.add(reminder)
        db.commit()
        db.refresh(reminder)

    return {
        "ok": True,
        "user_id": current_user.id,
        "participant_code": current_user.participant_code,
        "image_url": reminder.image_url,
        "cue": reminder.cue,
        "generated": (reminder.image_url or "").startswith("/static/"),
    }
