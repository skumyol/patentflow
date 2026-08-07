"""Client portal + client account management (spec 010).

Two audiences in one module because they are two ends of the same feature:
staff create client logins and attach them to files; clients read back the
files attached to them, and nothing else.

The read scoping here is RLS, not route logic (ADR-0007) -- `GET
/portal/files` issues an unfiltered query and relies on the policy to narrow
it, exactly as the staff routes rely on the firm policy. Anything that looks
like `WHERE client_user_id = current_user.id` in this file would be hiding
whether the policy actually works.
"""

import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.models import Deadline, PatentFile, User
from app.schemas import (
    AssignClientRequest,
    ClientCreate,
    ClientOut,
    DeadlineOut,
    PatentFileOut,
    PortalFileOut,
)
from app.security import (
    CLIENT_ROLE,
    STAFF_ROLE,
    CurrentUser,
    find_user_by_email,
    get_current_user,
    hash_password,
    require_staff,
)

router = APIRouter(tags=["portal"])


@router.post("/clients", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    body: ClientCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Staff create client logins; clients never self-register (spec 010
    non-goal) -- self-registration goes through /auth/register, which creates
    a firm, which a client must never do."""
    # Cross-tenant by necessity: email identity is global. Same reasoning as
    # /auth/register's duplicate check -- see security.find_user_by_email.
    if find_user_by_email(body.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi zaten kayıtlı.",
        )

    client = User(
        firm_id=current_user.firm_id,
        email=body.email,
        password_hash=hash_password(body.password),
        role=CLIENT_ROLE,
    )
    db.add(client)
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="client.create",
        target_type="user",
        target_id=client.id,
        metadata={"email": client.email},
    )
    return client


@router.get("/clients", response_model=list[ClientOut])
def list_clients(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    return db.query(User).filter(User.role == CLIENT_ROLE).order_by(User.email).all()


@router.patch("/files/{file_id}/client", response_model=PatentFileOut)
def assign_client(
    file_id: uuid.UUID,
    body: AssignClientRequest,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Attach a client login to a file, or detach with a null body value.

    Attaching is what makes the file visible in that client's portal, so the
    target is validated rather than trusted: a staff id here would hand a
    colleague's account client-shaped access, and an id from another firm
    would silently do nothing (RLS hides it) while appearing to succeed.
    """
    file = db.get(PatentFile, file_id)
    if file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")

    if body.client_user_id is not None:
        # RLS scopes this lookup to the caller's firm, so a foreign id
        # returns None here and is rejected below rather than being stored.
        target = db.get(User, body.client_user_id)
        if target is None or target.role != CLIENT_ROLE:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Geçerli bir müvekkil hesabı seçilmedi.",
            )

    file.client_user_id = body.client_user_id
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="file.assign_client",
        target_type="patent_file",
        target_id=file.id,
        metadata={"client_user_id": str(body.client_user_id) if body.client_user_id else None},
    )
    return file


@router.get("/portal/files", response_model=list[PortalFileOut])
def portal_files(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The signed-in client's own files, with their deadlines.

    No client_user_id filter on purpose -- `app.client_user_id` is set on this
    session and the RLS policy narrows both tables (ADR-0007). Staff get a 403
    rather than the full firm list, which is what an unscoped query would
    otherwise return for them.
    """
    if current_user.role == STAFF_ROLE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Müvekkil portalı yalnızca müvekkil hesapları içindir.",
        )

    files = db.query(PatentFile).order_by(PatentFile.created_at.desc()).all()

    # One query for all the deadlines rather than one per file: this list is
    # unpaginated, so a per-file query would be an N+1 that grows with the
    # client's portfolio. No file_id filter needed -- the same policy that
    # narrowed `files` narrows this.
    deadlines_by_file: dict[uuid.UUID, list[DeadlineOut]] = defaultdict(list)
    for deadline in db.query(Deadline).order_by(Deadline.due_date.asc()).all():
        deadlines_by_file[deadline.file_id].append(DeadlineOut.model_validate(deadline))

    return [
        PortalFileOut(
            id=file.id,
            application_no=file.application_no,
            title=file.title,
            status=file.status,
            filing_date=file.filing_date,
            deadlines=deadlines_by_file[file.id],
        )
        for file in files
    ]
