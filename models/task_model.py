
from datetime import date

from sqlalchemy import (
    String,
    Integer,
    ForeignKey,
    Date,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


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

    project = relationship(
        "Project", back_populates="tasks"
    )

    assignee = relationship(
        "User", back_populates="assigned_tasks"
    )

    @property
    def assignee_name(self) -> str | None:
        if self.assignee is None:
            return None
        return self.assignee.username
