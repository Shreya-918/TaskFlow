"""Shared helpers for manager / intern team assignment."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.user_model import User


def get_assignable_interns(db: Session) -> list[User]:
    """Active interns who do not have a manager yet."""

    return db.query(User).filter(
        User.role == "intern",
        User.is_active.is_(True),
        User.manager_id.is_(None),
    ).order_by(User.username).all()


def assign_intern_to_manager(
    db: Session,
    intern_id: int,
    manager: User,
) -> User:
    """Attach an unassigned intern to ``manager``.

    Raises ``HTTPException`` with the same status codes used by the original
    JWT endpoint so both API and browser callers behave consistently.
    """

    intern = db.query(User).filter(User.id == intern_id).first()

    if intern is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if intern.role != "intern":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only interns can be assigned to a manager",
        )

    if not intern.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive interns cannot be assigned to a manager",
        )

    if intern.manager_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This intern already has a manager",
        )

    intern.manager_id = manager.id
    db.commit()
    db.refresh(intern)

    return intern
