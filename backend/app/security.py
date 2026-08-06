import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import admin_engine, get_db
from app.core.settings import settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


@dataclass
class UserCredentials:
    id: uuid.UUID
    firm_id: uuid.UUID
    email: str
    password_hash: str


def find_user_by_email(email: str) -> UserCredentials | None:
    """Login and register's duplicate-email check both need to find a user
    by email alone, before anything establishes which firm's context this
    request is in -- that's inherently a cross-tenant lookup (email
    identity is global, RLS scoping is per-firm), so it can't go through
    the RLS-restricted `engine`/`get_db` like every other query in this
    app does. Uses the admin/migration connection instead, for this one
    narrow purpose only. See docs/adr/0004-tenant-isolation-row-level-security.md."""
    with Session(admin_engine) as session:
        row = session.execute(
            text("SELECT id, firm_id, email, password_hash FROM users WHERE email = :email"),
            {"email": email},
        ).first()
    if row is None:
        return None
    return UserCredentials(
        id=row.id, firm_id=row.firm_id, email=row.email, password_hash=row.password_hash
    )


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_access_token(*, user_id: uuid.UUID, firm_id: uuid.UUID) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user_id), "firm_id": str(firm_id), "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


STAFF_ROLE = "staff"
CLIENT_ROLE = "client"


@dataclass
class CurrentUser:
    id: uuid.UUID
    firm_id: uuid.UUID
    email: str
    role: str = STAFF_ROLE

    @property
    def is_client(self) -> bool:
        return self.role == CLIENT_ROLE


def get_current_user(
    db: Session = Depends(get_db),
    token: str | None = Depends(oauth2_scheme),
) -> CurrentUser:
    """Validates the bearer token AND sets app.firm_id for RLS on this
    request's session -- this is the one place that happens, so every route
    that depends on get_current_user (directly or transitively) is
    automatically tenant-scoped. See docs/adr/0004-tenant-isolation-row-level-security.md."""
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if token is None:
        raise credentials_error
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise credentials_error from exc

    # Parse/validate as UUIDs BEFORE either value touches SQL -- a malformed
    # or crafted claim must fail here, not get used first and validated after.
    try:
        user_uuid = uuid.UUID(payload.get("sub", ""))
        firm_uuid = uuid.UUID(payload.get("firm_id", ""))
    except (ValueError, TypeError, AttributeError) as exc:
        raise credentials_error from exc

    # set_config's arguments are ordinary bind parameters (unlike a bare
    # `SET LOCAL x = <value>`, which only accepts a literal) -- this is the
    # parameterized equivalent, no string interpolation into SQL anywhere.
    db.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_uuid)})

    # Role comes from the database, never from the JWT: an authorization
    # decision must not be satisfiable by a token minted before the role
    # changed (ADR-0007). This SELECT already existed for the email.
    row = db.execute(
        text("SELECT email, role FROM users WHERE id = :uid"), {"uid": str(user_uuid)}
    ).first()
    if row is None:
        raise credentials_error

    # Set the client scope only *after* the lookup above -- scoping the query
    # that determines the scope would be circular, and under the client policy
    # the user's own row would still be readable but the ordering is not worth
    # relying on. Staff leave the setting unset, which is what makes every
    # policy's client clause short-circuit to today's behaviour (ADR-0007).
    if row.role == CLIENT_ROLE:
        db.execute(
            text("SELECT set_config('app.client_user_id', :cid, true)"),
            {"cid": str(user_uuid)},
        )

    return CurrentUser(
        id=user_uuid, firm_id=firm_uuid, email=row.email, role=row.role
    )


def require_staff(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Guards every write, plus the draft reads.

    RLS makes a client's *reads* provably safe; it does not stop a client
    inserting a row that satisfies the policy (a file owned by themselves
    would). This is what makes the portal read-only, and it returns a 403
    rather than letting the request fail somewhere less legible."""
    if current_user.role != STAFF_ROLE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için yetkiniz yok.",
        )
    return current_user
