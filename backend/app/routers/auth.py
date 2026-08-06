"""Auth routes: register, login, me.

Per spec 001-auth.md: JWT-based, bcrypt password hashing.
get_current_user sets app.firm_id for RLS on every authenticated
request (ADR-0004).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Firm, User
from app.schemas import LoginRequest, MeResponse, RegisterRequest, TokenResponse
from app.security import (
    create_access_token,
    find_user_by_email,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    # find_user_by_email, not db.query(User)...: the RLS-restricted session
    # has no app.firm_id yet at this point (there's no firm to scope to
    # until below), so it would see zero rows regardless of whether the
    # email is actually taken -- see app/security.py's find_user_by_email.
    if find_user_by_email(body.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi zaten kayıtlı.",
        )

    firm = db.query(Firm).filter(Firm.name == body.firm_name).first()
    if firm is None:
        firm = Firm(name=body.firm_name)
        db.add(firm)
        db.flush()

    # Establish the tenant context for this brand-new user's own INSERT --
    # the RLS policy on `users` checks new rows the same as it filters
    # existing ones, so without this, inserting the very first user of a
    # firm is indistinguishable from a cross-tenant write and gets denied.
    db.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})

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
def login(body: LoginRequest):
    # Same reasoning as register's duplicate-email check: resolving a user
    # by email alone is inherently cross-tenant.
    creds = find_user_by_email(body.email)
    if creds is None or not verify_password(body.password, creds.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-posta veya şifre hatalı.",
        )
    token = create_access_token(user_id=creds.id, firm_id=creds.firm_id)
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
        role=current_user.role,
    )
