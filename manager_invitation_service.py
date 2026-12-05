"""Manager invitation creation and verification.

The plaintext invitation code is never stored. Only a SHA-256 digest is
persisted, which is sufficient because codes are generated with 256 bits of
entropy. Validation locks the invitation row so the same code cannot be
consumed by two concurrent signups.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from models.manager_invitation_model import ManagerInvitation


INVITATION_CODE_BYTES = 32
DEFAULT_EXPIRY_DAYS = 7
MAX_EXPIRY_DAYS = 90


class InvitationError(Exception):
    """A safe, user-facing invitation failure."""

    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def generate_invitation_code() -> str:
    return secrets.token_urlsafe(INVITATION_CODE_BYTES)


def hash_invitation_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def create_invitation(
    db: Session,
    *,
    email: str,
    created_by_id: int | None = None,
    expires_in_days: int = DEFAULT_EXPIRY_DAYS,
) -> tuple[ManagerInvitation, str]:
    """Create a pending invitation and return it with its one-time code."""

    email = normalize_email(email)

    if not email:
        raise InvitationError("An email address is required.")

    if expires_in_days < 1 or expires_in_days > MAX_EXPIRY_DAYS:
        raise InvitationError(
            f"Expiry must be between 1 and {MAX_EXPIRY_DAYS} days."
        )

    now = _now()

    active_invitation = (
        db.query(ManagerInvitation)
        .filter(
            ManagerInvitation.email == email,
            ManagerInvitation.used_at.is_(None),
            ManagerInvitation.revoked_at.is_(None),
            ManagerInvitation.expires_at > now,
        )
        .first()
    )

    if active_invitation is not None:
        raise InvitationError(
            "An active invitation already exists for this email.",
            status_code=409,
        )

    code = generate_invitation_code()

    invitation = ManagerInvitation(
        code_hash=hash_invitation_code(code),
        email=email,
        created_by_id=created_by_id,
        expires_at=now + timedelta(days=expires_in_days),
    )

    db.add(invitation)
    db.flush()

    return invitation, code


def find_invitation_by_code(
    db: Session,
    code: str,
    *,
    for_update: bool = False,
) -> ManagerInvitation | None:
    if not code:
        return None

    query = db.query(ManagerInvitation).filter(
        ManagerInvitation.code_hash == hash_invitation_code(code.strip())
    )

    if for_update:
        query = query.with_for_update()

    return query.first()


def validate_invitation(
    db: Session,
    code: str,
    email: str,
) -> ManagerInvitation:
    """Validate and row-lock an invitation for immediate consumption."""

    invitation = find_invitation_by_code(
        db,
        code,
        for_update=True,
    )

    if invitation is None:
        raise InvitationError("Invalid or expired invitation code.")

    if invitation.used_at is not None:
        raise InvitationError("This invitation code has already been used.")

    if invitation.revoked_at is not None:
        raise InvitationError("This invitation code has been revoked.")

    if invitation.expires_at <= _now():
        raise InvitationError("This invitation code has expired.")

    if not hmac.compare_digest(
        invitation.email,
        normalize_email(email),
    ):
        raise InvitationError(
            "This invitation was issued for a different email address."
        )

    return invitation


def consume_invitation(
    db: Session,
    invitation: ManagerInvitation,
    user_id: int,
) -> ManagerInvitation:
    invitation.used_at = _now()
    invitation.used_by_id = user_id
    db.add(invitation)
    return invitation


def revoke_invitation(
    db: Session,
    invitation: ManagerInvitation,
) -> ManagerInvitation:
    if invitation.used_at is not None:
        raise InvitationError(
            "Used invitations cannot be revoked.",
            status_code=409,
        )

    if invitation.revoked_at is None:
        invitation.revoked_at = _now()
        db.add(invitation)

    return invitation


def invitation_status(
    invitation: ManagerInvitation,
    now: datetime | None = None,
) -> str:
    now = now or _now()

    if invitation.used_at is not None:
        return "used"

    if invitation.revoked_at is not None:
        return "revoked"

    if invitation.expires_at <= now:
        return "expired"

    return "pending"


def serialize_invitation(invitation: ManagerInvitation) -> dict:
    """Return invitation metadata without the code or its hash."""

    return {
        "id": invitation.id,
        "email": invitation.email,
        "status": invitation_status(invitation),
        "created_by_id": invitation.created_by_id,
        "used_by_id": invitation.used_by_id,
        "created_at": (
            invitation.created_at.isoformat()
            if invitation.created_at else None
        ),
        "expires_at": (
            invitation.expires_at.isoformat()
            if invitation.expires_at else None
        ),
        "used_at": (
            invitation.used_at.isoformat()
            if invitation.used_at else None
        ),
        "revoked_at": (
            invitation.revoked_at.isoformat()
            if invitation.revoked_at else None
        ),
    }
