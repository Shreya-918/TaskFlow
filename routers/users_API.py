
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from core.jwt_helper import get_current_user, get_db, manager_required
from models.user_model import User

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.patch("/{intern_id}/assign-manager")
def assign_intern_to_manager(
    intern_id: int,
    db: Session = Depends(get_db),
    current_manager: User = Depends(manager_required)
):
    # 1. Find the selected user
    intern = db.query(User).filter(
        User.id == intern_id
    ).first()

    if intern is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    # 2. Only interns can be assigned
    if intern.role != "intern":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only interns can be assigned to a manager"
        )

    # 3. Don't reassign an intern who already has a manager
    if intern.manager_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This intern already has a manager"
        )

    # 4. Assign the logged-in manager automatically
    intern.manager_id = current_manager.id

    db.commit()
    db.refresh(intern)

    return {
        "message": "Intern assigned successfully",
        "intern_id": intern.id,
        "intern_username": intern.username,
        "manager_id": current_manager.id
    }
