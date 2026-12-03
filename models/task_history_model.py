from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


class TaskHistory(Base):
    __tablename__ = "task_history"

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

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    action: Mapped[str] = mapped_column(
        String(40),
        nullable=False
    )

    from_status: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    to_status: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    submission_id: Mapped[int | None] = mapped_column(
        ForeignKey("task_submissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False
    )

    task = relationship(
        "Task",
        back_populates="history"
    )

    submission = relationship(
        "TaskSubmission",
        foreign_keys=[submission_id]
    )

    user = relationship(
        "User",
        foreign_keys=[user_id]
    )
