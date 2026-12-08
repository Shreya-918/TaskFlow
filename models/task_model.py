
from datetime import date, datetime

from sqlalchemy import (
    String,
    Integer,
    ForeignKey,
    Date,
    DateTime,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base
from models.task_history_model import TaskHistory


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )

    title: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )

    # Optional checklist of what the intern is expected to deliver. Kept on
    # the task so notification messages can stay short.
    expected_deliverables: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )

    issue_type: Mapped[str] = mapped_column(
        String(20), default="task", nullable=False
    )

    priority: Mapped[str] = mapped_column(
        String(20), default="medium", nullable=False
    )

    due_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )

    issue_key: Mapped[str | None] = mapped_column(
        String(30), unique=True, nullable=True
    )

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id"), nullable=False
    )

    assigned_to: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )

    # Tasks created for several interns in one action share a group id so the
    # manager dashboard can label them as part of the same assignment.
    task_group_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )

    # Intern submission for manager review
    submission_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    submission_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Manager review
    review_feedback: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True
    )

    project = relationship(
        "Project", back_populates="tasks"
    )

    assignee = relationship(
        "User",
        back_populates="assigned_tasks",
        foreign_keys=[assigned_to]
    )

    reviewer = relationship(
        "User",
        foreign_keys=[reviewed_by]
    )

    history = relationship(
        "TaskHistory",
        back_populates="task",
        order_by="TaskHistory.created_at.desc()",
        cascade="all, delete-orphan"
    )

    submissions = relationship(
        "TaskSubmission",
        back_populates="task",
        order_by="TaskSubmission.id.desc()",
        cascade="all, delete-orphan"
    )

    reviews = relationship(
        "TaskReview",
        back_populates="task",
        order_by="TaskReview.id.desc()",
        cascade="all, delete-orphan"
    )

    notifications = relationship(
        "Notification",
        back_populates="task",
        passive_deletes=True
    )

    @property
    def latest_submission(self):
        if not self.submissions:
            return None
        return self.submissions[0]

    @property
    def latest_review(self):
        if not self.reviews:
            return None
        return self.reviews[0]

    @property
    def assignee_name(self) -> str | None:
        if self.assignee is None:
            return None
        return self.assignee.username
