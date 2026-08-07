"""CSV matter import: dry-run preview + confirm (spec 015).

Two-step and stateless on purpose. Preview parses and validates but writes
nothing, returning a signed short-lived token carrying only a hash of the
valid rows (no PII). Confirm re-receives the file plus the token, re-parses,
verifies the hash matches (so a file edited after preview is rejected), and
inserts the still-valid rows in one transaction. No server-side preview
cache to expire or lose.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.core.settings import settings
from app.csv_import import parse_csv, row_payload
from app.models import PatentFile
from app.schemas import (
    ImportPreview,
    ImportResult,
    ImportRowResult,
)
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["import"])


def _existing_app_nos(db: Session) -> set[str]:
    """The firm's current application_no values, for duplicate detection.
    No firm_id filter -- RLS scopes patent_files (ADR-0004)."""
    return {row[0] for row in db.query(PatentFile.application_no).all()}


def _flag_existing_duplicates(rows, existing: set[str]) -> int:
    """Mark rows whose application_no already exists in the firm. Mutates
    `row.errors` (appends "Bu başvuru no zaten kayıtlı.") and returns the
    count flagged. This is the route-level check on top of parse_csv's
    within-file check; it is time-dependent (the firm's files can change
    between preview and confirm), so it is NOT part of the preview hash."""
    count = 0
    for row in rows:
        if row.application_no and row.application_no in existing and row.valid:
            row.errors.append("Bu başvuru no zaten kayıtlı.")
            count += 1
    return count


def _valid_rows_hash(rows) -> str:
    """SHA-256 of the parse-valid rows' payloads, in row order. Only the
    parse_csv validity (within-file dup, date format, non-empty app_no) is
    hashed -- the against-existing check is time-dependent and applied
    separately, so a file created between preview and confirm does not
    invalidate the token (the race is handled by the confirm re-check, not
    by the hash)."""
    payload = json.dumps([row_payload(r) for r in rows if r.valid], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _make_session_token(valid_count: int, rows_hash: str) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.csv_import_preview_ttl_minutes)
    payload = {"count": valid_count, "hash": rows_hash, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def _verify_session_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Önizleme süresi doldu. Tekrar içe aktarın.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Önizleme süresi doldu. Tekrar içe aktarın.",
        ) from exc


def _row_result(row) -> ImportRowResult:
    return ImportRowResult(
        row_number=row.row_number,
        application_no=row.application_no,
        title=row.title,
        filing_date=row.filing_date,
        applicant=row.applicant,
        inventor=row.inventor,
        ip_type=row.ip_type,
        valid=row.valid,
        errors=row.errors,
    )


@router.post("/files/import", response_model=ImportPreview)
async def preview_import(
    file: UploadFile = File(...),
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Dry-run: parse + validate the CSV, return a preview, write nothing."""
    content_type = file.content_type or ""
    if content_type not in settings.allowed_csv_content_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Desteklenmeyen dosya türü: {content_type}.",
        )

    raw = await file.read()
    if len(raw) > settings.max_csv_import_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Dosya çok büyük. Maksimum: {settings.max_csv_import_bytes // (1024 * 1024)}MB.",
        )

    rows, whole_error = parse_csv(raw)
    if whole_error is not None:
        return ImportPreview(
            total_rows=0,
            valid_rows=0,
            invalid_rows=0,
            duplicates=0,
            rows=[],
            session_token="",
            error=whole_error,
        )

    # Hash the parse-valid rows BEFORE _flag_existing_duplicates mutates them
    # -- the against-existing check is time-dependent and must not be part of
    # the hash, or confirm (which re-parses without the existing check) would
    # compute a different hash and falsely reject as "edited after preview".
    rows_hash = _valid_rows_hash(rows)
    valid_count_before_dup_check = sum(1 for r in rows if r.valid)

    existing = _existing_app_nos(db)
    duplicates = _flag_existing_duplicates(rows, existing)

    valid_rows = [r for r in rows if r.valid]
    token = _make_session_token(valid_count_before_dup_check, rows_hash)
    return ImportPreview(
        total_rows=len(rows),
        valid_rows=len(valid_rows),
        invalid_rows=len(rows) - len(valid_rows),
        duplicates=duplicates,
        rows=[_row_result(r) for r in rows],
        session_token=token,
    )


@router.post("/files/import/confirm", response_model=ImportResult, status_code=status.HTTP_201_CREATED)
async def confirm_import(
    file: UploadFile = File(...),
    session_token: str = Form(...),
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Re-receive the file + token, verify it matches the preview, insert."""
    claims = _verify_session_token(session_token)

    raw = await file.read()
    rows, whole_error = parse_csv(raw)
    if whole_error is not None:
        # The file changed shape entirely after preview.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dosya önizlemeden sonra değiştirilmiş.",
        )

    if _valid_rows_hash(rows) != claims.get("hash"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dosya önizlemeden sonra değiştirilmiş.",
        )

    # Re-check against existing files at confirm time -- a file created between
    # preview and confirm (another tab/user) is the race the hash cannot catch.
    # parse_csv's within-file check + the hash cover file-content integrity;
    # this covers the firm-state race. Only parse-valid rows are candidates
    # (the hash already proved the parse-valid set is unchanged).
    existing = _existing_app_nos(db)
    to_insert = [r for r in rows if r.valid and r.application_no not in existing]

    file_ids: list[uuid.UUID] = []
    for row in to_insert:
        pf = PatentFile(
            firm_id=current_user.firm_id,
            application_no=row.application_no,
            title=row.title,
            filing_date=row.filing_date,
            applicant=row.applicant,
            inventor=row.inventor,
            ip_type=row.ip_type,
        )
        db.add(pf)
        db.flush()
        file_ids.append(pf.id)
        record_audit(
            db,
            firm_id=current_user.firm_id,
            actor=current_user,
            action="file.create",
            target_type="patent_file",
            target_id=pf.id,
            metadata={"application_no": pf.application_no, "source": "csv_import"},
        )

    return ImportResult(created=len(file_ids), file_ids=file_ids)
