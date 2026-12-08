
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from core.avatars import avatar_media_type, resolve_avatar_path
from core.jwt_helper import (
    get_current_user_from_cookie_allow_password_change,
    get_db,
    manager_required,
)
from core.team import assign_intern_to_manager
from models.user_model import User

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.patch("/{intern_id}/assign-manager")
def assign_intern_to_manager_endpoint(
    intern_id: int,
    db: Session = Depends(get_db),
    current_manager: User = Depends(manager_required)
):
    intern = assign_intern_to_manager(db, intern_id, current_manager)

    return {
        "message": "Intern assigned successfully",
        "intern_id": intern.id,
        "intern_username": intern.username,
        "manager_id": current_manager.id
    }


@router.get("/{user_id}/avatar")
def get_user_avatar(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_user_from_cookie_allow_password_change
    ),
):
    user = db.query(User).filter(User.id == user_id).first()

    if user is None or not user.avatar_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile photo not found",
        )

    try:
        path = resolve_avatar_path(user.avatar_path)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile photo not found",
        )

    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile photo not found",
        )

    return FileResponse(
        path=path,
        media_type=avatar_media_type(user.avatar_path),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=3600",
        },
    )
