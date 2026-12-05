
from sqlalchemy import Boolean, String, Integer, ForeignKey, false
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

    # Links an intern to their manager
    manager_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True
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
