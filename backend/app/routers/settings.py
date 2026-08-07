"""Per-firm SMTP and SMS settings endpoints (ADR-0015 / ADR-0016).

Staff-only endpoints for managing per-firm SMTP and SMS gateway
credentials. Passwords and API keys are never returned in GET
responses — only a boolean indicating whether settings are configured.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.email import encrypt_smtp_password
from app.models import FirmSmsSettings, FirmSmtpSettings
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["settings"])


class SmtpSettingsRequest(BaseModel):
    smtp_host: str
    smtp_port: int = 587
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_reply_to: str | None = None
    smtp_use_tls: bool = True


class SmtpSettingsStatus(BaseModel):
    smtp_configured: bool


class SmsSettingsRequest(BaseModel):
    api_key: str
    api_hash: str
    sender_id: str


class SmsSettingsStatus(BaseModel):
    sms_configured: bool


@router.put("/settings/smtp", response_model=SmtpSettingsStatus)
def put_smtp_settings(
    req: SmtpSettingsRequest,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Set or update per-firm SMTP credentials (ADR-0015).

    The SMTP password is encrypted with Fernet before storage. If
    SMTP_ENCRYPTION_KEY is unset, returns 500 with a clear message.
    """
    try:
        encrypted_password = encrypt_smtp_password(req.smtp_password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    existing = db.query(FirmSmtpSettings).filter_by(firm_id=current_user.firm_id).first()
    if existing:
        existing.smtp_host = req.smtp_host
        existing.smtp_port = req.smtp_port
        existing.smtp_user = req.smtp_user
        existing.smtp_password = encrypted_password
        existing.smtp_from = req.smtp_from
        existing.smtp_reply_to = req.smtp_reply_to
        existing.smtp_use_tls = req.smtp_use_tls
    else:
        db.add(
            FirmSmtpSettings(
                id=uuid.uuid4(),
                firm_id=current_user.firm_id,
                smtp_host=req.smtp_host,
                smtp_port=req.smtp_port,
                smtp_user=req.smtp_user,
                smtp_password=encrypted_password,
                smtp_from=req.smtp_from,
                smtp_reply_to=req.smtp_reply_to,
                smtp_use_tls=req.smtp_use_tls,
            )
        )

    return SmtpSettingsStatus(smtp_configured=True)


@router.get("/settings/smtp", response_model=SmtpSettingsStatus)
def get_smtp_settings(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Check whether per-firm SMTP settings are configured.

    Never returns the credentials themselves — only a boolean.
    """
    existing = db.query(FirmSmtpSettings).filter_by(firm_id=current_user.firm_id).first()
    return SmtpSettingsStatus(smtp_configured=existing is not None)


@router.delete("/settings/smtp", response_model=SmtpSettingsStatus)
def delete_smtp_settings(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Remove per-firm SMTP settings. Falls back to global env vars."""
    existing = db.query(FirmSmtpSettings).filter_by(firm_id=current_user.firm_id).first()
    if existing:
        db.delete(existing)
    return SmtpSettingsStatus(smtp_configured=False)


@router.put("/settings/sms", response_model=SmsSettingsStatus)
def put_sms_settings(
    req: SmsSettingsRequest,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Set or update per-firm SMS gateway credentials (ADR-0016)."""
    existing = db.query(FirmSmsSettings).filter_by(firm_id=current_user.firm_id).first()
    if existing:
        existing.api_key = req.api_key
        existing.api_hash = req.api_hash
        existing.sender_id = req.sender_id
    else:
        db.add(
            FirmSmsSettings(
                id=uuid.uuid4(),
                firm_id=current_user.firm_id,
                api_key=req.api_key,
                api_hash=req.api_hash,
                sender_id=req.sender_id,
            )
        )

    return SmsSettingsStatus(sms_configured=True)


@router.get("/settings/sms", response_model=SmsSettingsStatus)
def get_sms_settings(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Check whether per-firm SMS settings are configured.

    Never returns the credentials themselves — only a boolean.
    """
    existing = db.query(FirmSmsSettings).filter_by(firm_id=current_user.firm_id).first()
    return SmsSettingsStatus(sms_configured=existing is not None)


@router.delete("/settings/sms", response_model=SmsSettingsStatus)
def delete_sms_settings(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Remove per-firm SMS settings. Falls back to global env vars."""
    existing = db.query(FirmSmsSettings).filter_by(firm_id=current_user.firm_id).first()
    if existing:
        db.delete(existing)
    return SmsSettingsStatus(sms_configured=False)
