from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


class ManagerInvitation(Base):
    """A one-time, email-bound invitation for creating a manager account.

    Only a SHA-256 hash of the invitation code is stored. The plaintext code
    is returned exactly once when the invitation is created.
    """

    __tablename__ = "manager_invitations"
    __table_args__ = (
        Index("ix_manager_invitations_email", "email"),
        Index("ix_manager_invitations_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    code_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False
    )

    # The invitation can only be used with this email address.
    email: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    # NULL means the invitation was created through the server-side
    # bootstrap script rather than by an administrator.
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    used_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False
    )

    created_by = relationship(
        "User",
        foreign_keys=[created_by_id]
    )

    used_by = relationship(
        "User",
        foreign_keys=[used_by_id]
    )
