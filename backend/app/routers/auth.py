"""Auth routes: register, login, me.

Per spec 001-auth.md: JWT-based, bcrypt password hashing.
get_current_user sets app.firm_id for RLS on every authenticated
request (ADR-0004).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Firm, User
from app.schemas import LoginRequest, MeResponse, RegisterRequest, TokenResponse
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.email == body.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi zaten kayıtlı.",
        )

    firm = db.query(Firm).filter(Firm.name == body.firm_name).first()
    if firm is None:
        firm = Firm(name=body.firm_name)
        db.add(firm)
        db.flush()

    user = User(
        firm_id=firm.id,
        email=body.email,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.flush()

    token = create_access_token(user_id=user.id, firm_id=firm.id)
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-posta veya şifre hatalı.",
        )
    token = create_access_token(user_id=user.id, firm_id=user.firm_id)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=MeResponse)
def me(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    firm = db.query(Firm).filter(Firm.id == current_user.firm_id).first()
    return MeResponse(
        user_id=current_user.id,
        email=current_user.email,
        firm_id=current_user.firm_id,
        firm_name=firm.name if firm else "",
    )
