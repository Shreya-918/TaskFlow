
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    String,
    Integer,
    ForeignKey,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False
    )

    # Display name shown on the profile page and avatar.
    full_name: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True
    )

    email: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False
    )

    password: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="intern",
        server_default="intern"
    )

    # Company administrators can create manager invitations. This is
    # separate from the manager role so existing manager permissions and
    # dashboards remain unchanged.
    is_admin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false()
    )

    # Deactivated accounts cannot sign in. Administrators can revoke a
    # pending invitation or suspend an account later.
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true()
    )

    # Managers created from an invitation start with a temporary password.
    # They must choose a new password before using the dashboard.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false()
    )

    temp_password_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    last_password_change_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Links an intern to their manager
    manager_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    # When the account joined TaskFlow. Used on the profile summary.
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    # Relative path under uploads/ for the profile photo, e.g.
    # "avatars/<uuid>.png". When empty the UI falls back to initials.
    avatar_path: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    bio: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    # Comma-separated list of skills, e.g. "Python, SQL, UI design".
    skills: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    # Projects created by this user
    projects = relationship(
        "Project",
        back_populates="owner"
    )

    # Tasks assigned to this user
    assigned_tasks = relationship(
        "Task",
        back_populates="assignee",
        foreign_keys="Task.assigned_to"
    )

    # The manager of this user
    manager = relationship(
        "User",
        remote_side=[id],
        back_populates="interns",
        foreign_keys=[manager_id]
    )

    # Interns reporting to this manager
    interns = relationship(
        "User",
        back_populates="manager",
        foreign_keys=[manager_id]
    )

    # In-app notifications for this user
    notifications = relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Notification.created_at.desc()"
    )
