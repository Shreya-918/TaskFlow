from fastapi import APIRouter, Depends,HTTPException
from sqlalchemy.orm import Session

from core.db import SessionLocal
from core.db import get_db
from core.security import hash_password
from models.user_model import User
from schemas.user_pydantic import UserCreate, UserResponse,LoginRequest
from core.security import verify_password
from core.jwt_helper import create_access_token

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)




@router.post("/signup", response_model=UserResponse)
def signup(
    user: UserCreate,
    db: Session = Depends(get_db)
):
    # Hash the password before storing it
    hashed_password = hash_password(user.password)

    # Public signup always creates an intern
    new_user = User(
        username=user.username,
        email=user.email,
        password=hashed_password,
        role="intern"
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user


@router.post("/login") 
def login( user_data: LoginRequest, db: Session = Depends(get_db) ): 
    # Find user by email 
    existing_user = db.query(User).filter( 
        User.email == user_data.email ).first()
    # Check whether user exists 
    if existing_user is None:
        raise HTTPException( 
            status_code=401,
              detail="Invalid email or password" ) 
    
    # Verify password 
    if not verify_password(
         user_data.password, 
         existing_user.password
     ): 
        raise HTTPException(
             status_code=401, 
             detail="Invalid email or password" ) 
    
    # Generate JWT token 
    access_token = create_access_token( 
        data={"sub": str(existing_user.id)}
          )
    return { "access_token": access_token, "token_type": "bearer" }


