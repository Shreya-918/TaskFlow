from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session

from core.csrf import require_csrf_for_cookie
from core.db import get_db
from core.jwt_helper import admin_manager_required
from manager_invitation_service import (
    InvitationError,
    create_manager_invitation as create_manager_account,
    reset_temporary_password,
    revoke_invitation,
    serialize_invitation,
)
from models.manager_invitation_model import ManagerInvitation
from models.user_model import User

router = APIRouter(
    prefix="/manager",
    tags=["Manager Invitations"]
)


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str | None = Field(default=None, max_length=120)
    expires_in_days: int = Field(default=7, ge=1, le=90)


@router.post(
    "/invitations",
    status_code=status.HTTP_201_CREATED
)
def create_manager_invitation(
    payload: InvitationCreate,
    csrf: None = Depends(require_csrf_for_cookie),
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_manager_required),
):
    try:
        invitation, user, temporary_password = create_manager_account(
            db,
            email=str(payload.email),
            full_name=payload.full_name,
            created_by_id=current_user.id,
            expires_in_days=payload.expires_in_days,
        )
        db.commit()
        db.refresh(invitation)
        db.refresh(user)
    except InvitationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        )
    except Exception:
        db.rollback()
        raise

    data = serialize_invitation(invitation)
    data["full_name"] = user.full_name
    data["username"] = user.username

    # The plaintext temporary password is returned exactly once so the
    # administrator can share it with the manager. Only its hash is stored.
    data["temporary_password"] = temporary_password

    return data


@router.get("/invitations")
def list_manager_invitations(
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_manager_required),
):
    invitations = (
        db.query(ManagerInvitation)
        .order_by(
            ManagerInvitation.created_at.desc(),
            ManagerInvitation.id.desc(),
        )
        .all()
    )

    return [
        serialize_invitation(invitation)
        for invitation in invitations
    ]


@router.post("/invitations/{invitation_id}/reset-password")
def reset_manager_invitation_password(
    invitation_id: int,
    csrf: None = Depends(require_csrf_for_cookie),
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_manager_required),
):
    invitation = db.query(ManagerInvitation).filter(
        ManagerInvitation.id == invitation_id
    ).first()

    if invitation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation not found.",
        )

    try:
        user, temporary_password = reset_temporary_password(
            db,
            invitation,
        )
        db.commit()
        db.refresh(invitation)
        db.refresh(user)
    except InvitationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        )
    except Exception:
        db.rollback()
        raise

    data = serialize_invitation(invitation)
    data["full_name"] = user.full_name
    data["username"] = user.username
    data["temporary_password"] = temporary_password

    return data


@router.post("/invitations/{invitation_id}/revoke")
def revoke_manager_invitation(
    invitation_id: int,
    csrf: None = Depends(require_csrf_for_cookie),
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_manager_required),
):
    invitation = db.query(ManagerInvitation).filter(
        ManagerInvitation.id == invitation_id
    ).first()

    if invitation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation not found.",
        )

    try:
        revoke_invitation(db, invitation)
        db.commit()
        db.refresh(invitation)
    except InvitationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        )
    except Exception:
        db.rollback()
        raise

    return serialize_invitation(invitation)
