"""Manager account creation and temporary-password handling.

Administrators create manager accounts by entering an email address. The
backend generates a one-time temporary password, stores only its hash on the
user, and returns the plaintext password once so the administrator can share
it with the manager. The manager must choose a new password on first login.

No invitation code is sent by email. ``code_hash`` remains as an internal
reference so invitations stay unique and auditable.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from core.security import hash_password
from models.manager_invitation_model import ManagerInvitation
from models.user_model import User


DEFAULT_EXPIRY_DAYS = 7
MAX_EXPIRY_DAYS = 90
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128
TEMP_PASSWORD_LENGTH = 14

_UPPERCASE = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LOWERCASE = "abcdefghijkmnopqrstuvwxyz"
_DIGITS = "23456789"
_SYMBOLS = "!@#$%&*"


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
    """Generate the internal reference stored hashed on the invitation."""

    return secrets.token_urlsafe(32)


def hash_invitation_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def generate_temporary_password() -> str:
    """Create a readable, strong temporary password."""

    required = [
        secrets.choice(_UPPERCASE),
        secrets.choice(_LOWERCASE),
        secrets.choice(_DIGITS),
        secrets.choice(_SYMBOLS),
    ]
    alphabet = _UPPERCASE + _LOWERCASE + _DIGITS + _SYMBOLS
    remainder = [
        secrets.choice(alphabet)
        for _ in range(TEMP_PASSWORD_LENGTH - len(required))
    ]

    characters = required + remainder
    secrets.SystemRandom().shuffle(characters)
    return "".join(characters)


def validate_password_strength(
    password: str,
    *,
    email: str | None = None,
    username: str | None = None,
) -> str | None:
    """Return a user-facing error message, or None when the password is ok."""

    if password is None or len(password) < MIN_PASSWORD_LENGTH:
        return (
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )

    if len(password) > MAX_PASSWORD_LENGTH:
        return (
            f"Password must be {MAX_PASSWORD_LENGTH} characters or fewer."
        )

    if not any(character.isalpha() for character in password):
        return "Password must include at least one letter."

    if not any(character.isdigit() for character in password):
        return "Password must include at least one number."

    lowered = password.lower()

    if email and lowered == email.lower():
        return "Password cannot be the same as your email address."

    if username and lowered == username.lower():
        return "Password cannot be the same as your username."

    return None


def _display_name_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0]
    cleaned = re.sub(r"[._-]+", " ", local_part).strip()
    name = cleaned.title() if cleaned else "Manager"
    return name[:120]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9._-]+", ".", value.lower())
    slug = re.sub(r"\.+", ".", slug).strip("._-")
    return slug[:40] or "manager"


def _unique_username(
    db: Session,
    *,
    full_name: str,
    email: str,
) -> str:
    base = _slugify(full_name) if full_name else _slugify(
        email.split("@", 1)[0]
    )
    candidate = base
    suffix = 2

    while True:
        existing = db.query(User).filter(
            func.lower(User.username) == candidate.lower()
        ).first()

        if existing is None:
            return candidate

        suffix_text = str(suffix)
        trimmed = base[: max(1, 50 - len(suffix_text) - 1)]
        candidate = f"{trimmed}-{suffix_text}"
        suffix += 1


def create_manager_invitation(
    db: Session,
    *,
    email: str,
    full_name: str | None = None,
    created_by_id: int | None = None,
    expires_in_days: int = DEFAULT_EXPIRY_DAYS,
) -> tuple[ManagerInvitation, User, str]:
    """Create a manager account and return its one-time temporary password."""

    email = normalize_email(email)

    if not email:
        raise InvitationError("An email address is required.")

    if expires_in_days < 1 or expires_in_days > MAX_EXPIRY_DAYS:
        raise InvitationError(
            f"Expiry must be between 1 and {MAX_EXPIRY_DAYS} days."
        )

    full_name = (full_name or "").strip() or None

    existing_user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()

    if existing_user is not None:
        raise InvitationError(
            "An account with this email already exists.",
            status_code=409,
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

    display_name = full_name or _display_name_from_email(email)
    username = _unique_username(
        db,
        full_name=display_name,
        email=email,
    )
    temporary_password = generate_temporary_password()
    expires_at = now + timedelta(days=expires_in_days)

    user = User(
        username=username,
        full_name=display_name,
        email=email,
        password=hash_password(temporary_password),
        role="manager",
        is_admin=False,
        is_active=True,
        must_change_password=True,
        temp_password_expires_at=expires_at,
    )

    db.add(user)
    db.flush()

    invitation = ManagerInvitation(
        code_hash=hash_invitation_code(generate_invitation_code()),
        email=email,
        created_by_id=created_by_id,
        created_user_id=user.id,
        expires_at=expires_at,
    )

    db.add(invitation)
    db.flush()

    return invitation, user, temporary_password


def get_invitation_user(
    db: Session,
    invitation: ManagerInvitation,
) -> User | None:
    if invitation.created_user_id is None:
        return None

    return db.query(User).filter(
        User.id == invitation.created_user_id
    ).first()


def reset_temporary_password(
    db: Session,
    invitation: ManagerInvitation,
    *,
    expires_in_days: int = DEFAULT_EXPIRY_DAYS,
) -> tuple[User, str]:
    """Generate a new temporary password and re-enable the account."""

    if expires_in_days < 1 or expires_in_days > MAX_EXPIRY_DAYS:
        raise InvitationError(
            f"Expiry must be between 1 and {MAX_EXPIRY_DAYS} days."
        )

    user = get_invitation_user(db, invitation)

    if user is None:
        raise InvitationError(
            "The manager account for this invitation no longer exists.",
            status_code=404,
        )

    if user.role != "manager":
        raise InvitationError(
            "Resetting this account is not allowed.",
            status_code=409,
        )

    now = _now()
    temporary_password = generate_temporary_password()
    expires_at = now + timedelta(days=expires_in_days)

    user.password = hash_password(temporary_password)
    user.must_change_password = True
    user.temp_password_expires_at = expires_at
    user.is_active = True

    # A reset revives a pending, expired, accepted, or revoked account.
    invitation.expires_at = expires_at
    invitation.used_at = None
    invitation.used_by_id = None
    invitation.revoked_at = None

    db.add(user)
    db.add(invitation)

    return user, temporary_password


def mark_invitation_accepted(
    db: Session,
    user: User,
) -> ManagerInvitation | None:
    """Mark the manager's invitation as accepted after a password change."""

    invitation = (
        db.query(ManagerInvitation)
        .filter(
            ManagerInvitation.created_user_id == user.id,
            ManagerInvitation.used_at.is_(None),
        )
        .order_by(ManagerInvitation.id.desc())
        .first()
    )

    if invitation is None:
        return None

    invitation.used_at = _now()
    invitation.used_by_id = user.id
    db.add(invitation)
    return invitation


def revoke_invitation(
    db: Session,
    invitation: ManagerInvitation,
) -> ManagerInvitation:
    if invitation.used_at is not None:
        raise InvitationError(
            "Accepted invitations cannot be revoked. Reset the manager's "
            "password instead.",
            status_code=409,
        )

    if invitation.revoked_at is None:
        now = _now()
        invitation.revoked_at = now

        user = get_invitation_user(db, invitation)

        if user is not None:
            user.is_active = False
            user.temp_password_expires_at = now
            user.must_change_password = True
            db.add(user)

        db.add(invitation)

    return invitation


def invitation_status(
    invitation: ManagerInvitation,
    now: datetime | None = None,
) -> str:
    now = now or _now()

    if invitation.revoked_at is not None:
        return "revoked"

    if invitation.used_at is not None:
        return "accepted"

    if invitation.expires_at <= now:
        return "expired"

    return "pending"


def serialize_invitation(invitation: ManagerInvitation) -> dict:
    """Return invitation metadata without any password or code hash."""

    user = invitation.created_user

    return {
        "id": invitation.id,
        "email": invitation.email,
        "full_name": user.full_name if user is not None else None,
        "username": user.username if user is not None else None,
        "status": invitation_status(invitation),
        "created_by_id": invitation.created_by_id,
        "created_user_id": invitation.created_user_id,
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
