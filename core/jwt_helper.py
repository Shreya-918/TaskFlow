
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import Request

from jose import JWTError, jwt
from core.db import get_db
from sqlalchemy.orm import Session

from core.db import SessionLocal
from models.user_model import User


# JWT configuration
SECRET_KEY = "replace-with-a-long-random-secret-key"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

bearer_scheme = HTTPBearer()
optional_bearer_scheme = HTTPBearer(auto_error=False)


def _require_active_user(user: User) -> None:
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive. Contact your administrator."
        )


def _require_password_changed(user: User) -> None:
    if getattr(user, "must_change_password", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "A password change is required before using the dashboard."
            )
        )


# Create JWT access token
def create_access_token(data: dict) -> str:
    to_encode = data.copy()

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    to_encode.update({"exp": expire})

    return jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


# Verify JWT token
def verify_access_token(token: str):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            return None

        return int(user_id)

    except (JWTError, ValueError, TypeError):
        return None


# Get the currently authenticated user
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    user_id = verify_access_token(token)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    current_user = db.query(User).filter(
        User.id == user_id
    ).first()

    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    _require_active_user(current_user)
    _require_password_changed(current_user)

    return current_user

#This dependency checks the user's current database role. A regular intern should receive 403 Forbidden when trying to use a manager-only endpoint.
def manager_required(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Fetch the current role from the database
    db.refresh(current_user)

    _require_active_user(current_user)
    _require_password_changed(current_user)

    if current_user.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only managers can perform this action"
        )

    return current_user


def get_current_user_from_cookie(
    request: Request,
    db: Session = Depends(get_db)
):
    # Read JWT from the browser cookie
    token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    # Verify JWT and extract user ID
    user_id = verify_access_token(token)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    # Find the user in the database
    current_user = db.query(User).filter(
        User.id == user_id
    ).first()

    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    _require_active_user(current_user)
    _require_password_changed(current_user)

    return current_user


def get_current_user_from_cookie_allow_password_change(
    request: Request,
    db: Session = Depends(get_db)
):
    """Cookie auth for the profile page while a password change is pending."""

    token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    user_id = verify_access_token(token)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    current_user = db.query(User).filter(
        User.id == user_id
    ).first()

    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    _require_active_user(current_user)

    return current_user


def get_current_user_from_bearer_or_cookie(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(
        optional_bearer_scheme
    ),
    db: Session = Depends(get_db)
):
    """Authenticate API clients with Bearer JWT or browser cookie auth.

    The notification API is used by both the dashboards (cookie) and JSON
    clients (Bearer), so this dependency accepts either one.
    """

    token = (
        credentials.credentials
        if credentials is not None
        else request.cookies.get("access_token")
    )

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user_id = verify_access_token(token)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    current_user = db.query(User).filter(
        User.id == user_id
    ).first()

    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    _require_active_user(current_user)
    _require_password_changed(current_user)

    return current_user


def admin_manager_required(
    current_user: User = Depends(get_current_user_from_bearer_or_cookie),
):
    """Require a verified manager who is also a company administrator.

    Accepts either a Bearer token (API clients) or the browser cookie used
    by the manager dashboard.
    """

    if current_user.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only managers can manage manager invitations"
        )

    if not getattr(current_user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Only company administrators can manage manager "
                "invitations"
            )
        )

    return current_user

