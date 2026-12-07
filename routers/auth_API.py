from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.db import get_db
from core.jwt_helper import create_access_token
from core.security import hash_password, verify_password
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

    new_user = User(
        username=username,
        email=email,
        password=hash_password(user.password),
        role="intern",
        is_admin=False,
        is_active=True,
        must_change_password=False,
    )

    db.add(new_user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this username or email already exists."
        )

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

    if not existing_user.is_active:
        raise HTTPException(
            status_code=403,
            detail="This account is inactive. Contact your administrator."
        )

    if existing_user.must_change_password:
        raise HTTPException(
            status_code=403,
            detail=(
                "A password change is required. Sign in through the web "
                "login page and choose a new password."
            )
        )

    access_token = create_access_token(
        data={"sub": str(existing_user.id)}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
