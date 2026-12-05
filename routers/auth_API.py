from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.db import get_db
from core.jwt_helper import create_access_token
from core.security import hash_password, verify_password
from manager_invitation_service import (
    InvitationError,
    consume_invitation,
    validate_invitation,
)
from models.user_model import User
from schemas.user_pydantic import LoginRequest, UserCreate, UserResponse

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post("/signup", response_model=UserResponse)
def signup(
    user: UserCreate,
    db: Session = Depends(get_db)
):
    username = user.username.strip()
    email = str(user.email).strip().lower()

    if not username:
        raise HTTPException(
            status_code=400,
            detail="Username is required."
        )

    existing_user = db.query(User).filter(
        or_(
            func.lower(User.username) == username.lower(),
            func.lower(User.email) == email,
        )
    ).first()

    if existing_user is not None:
        raise HTTPException(
            status_code=409,
            detail="An account with this username or email already exists."
        )

    # Hash before taking the invitation row lock so the lock is held briefly.
    hashed_password = hash_password(user.password)

    role = "intern"
    invitation = None

    if user.registration_type == "manager":
        if not user.invitation_code or not user.invitation_code.strip():
            raise HTTPException(
                status_code=400,
                detail="A manager invitation code is required."
            )

        try:
            invitation = validate_invitation(
                db,
                user.invitation_code,
                email,
            )
        except InvitationError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.message
            )

        role = "manager"

    elif user.invitation_code:
        raise HTTPException(
            status_code=400,
            detail=(
                "Invitation codes are only accepted for manager "
                "registration."
            )
        )

    new_user = User(
        username=username,
        email=email,
        password=hashed_password,
        role=role,
        is_admin=False,
    )

    db.add(new_user)

    try:
        db.flush()

        if invitation is not None:
            consume_invitation(db, invitation, new_user.id)

        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this username or email already exists."
        )
    except Exception:
        db.rollback()
        raise

    db.refresh(new_user)

    return new_user


@router.post("/login")
def login(
    user_data: LoginRequest,
    db: Session = Depends(get_db)
):
    email = str(user_data.email).strip().lower()

    existing_user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()

    if existing_user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not verify_password(
        user_data.password,
        existing_user.password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    access_token = create_access_token(
        data={"sub": str(existing_user.id)}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
