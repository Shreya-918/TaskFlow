from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


class TaskSubmission(Base):
    __tablename__ = "task_submissions"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    intern_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    work_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    deliverables: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    github_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    additional_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False
    )

    task = relationship(
        "Task",
        back_populates="submissions"
    )

    intern = relationship(
        "User",
        foreign_keys=[intern_id]
    )

    attachments = relationship(
        "TaskAttachment",
        back_populates="submission",
        order_by="TaskAttachment.created_at",
        cascade="all, delete-orphan"
    )

    reviews = relationship(
        "TaskReview",
        back_populates="submission",
        order_by="TaskReview.created_at.desc()"
    )
