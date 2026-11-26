from sqlalchemy import String, Integer, ForeignKey,Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False
    )

    owner = relationship(
        "User",
        back_populates="projects"
    )

    tasks = relationship(
            "Task", 
            back_populates="project"
    )

    is_completed: Mapped[bool] = mapped_column(
    Boolean,
    default=False,
    nullable=False
)

    

    