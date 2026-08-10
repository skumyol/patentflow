"""Per-firm SMTP, SMS, and reminder settings endpoints.

Staff-only endpoints for managing per-firm SMTP and SMS gateway
credentials (ADR-0015 / ADR-0016) and per-firm reminder cadence
(spec 038). Passwords and API keys are never returned in GET
responses — only a boolean indicating whether settings are configured.
All mutations are audit-logged (SYS-AUD-001).
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.email import encrypt_smtp_password
from app.models import Firm, FirmSmsSettings, FirmSmtpSettings
from app.reminders import get_reminder_days, get_sms_reminder_levels
from app.security import CurrentUser, require_staff

logger = logging.getLogger(__name__)

router = APIRouter(tags=["settings"])


class SmtpSettingsRequest(BaseModel):
    smtp_host: str = Field(..., min_length=1, max_length=255)
    smtp_port: int = Field(..., ge=1, le=65535)
    smtp_user: str = Field(..., min_length=1, max_length=255)
    smtp_password: str = Field(..., min_length=1, max_length=255)
    smtp_from: EmailStr
    smtp_reply_to: EmailStr | None = None
    smtp_use_tls: bool = True


class SmtpSettingsStatus(BaseModel):
    smtp_configured: bool


class SmsSettingsRequest(BaseModel):
    api_key: str = Field(..., min_length=1, max_length=255)
    api_hash: str = Field(..., min_length=1, max_length=255)
    sender_id: str = Field(..., min_length=1, max_length=11)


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
    SMTP_ENCRYPTION_KEY is unset, returns 500 with a generic message.
    """
    try:
        encrypted_password = encrypt_smtp_password(req.smtp_password)
    except ValueError:
        logger.exception("SMTP password encryption failed for firm %s", current_user.firm_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SMTP ayarları kaydedilemedi. Şifreleme anahtarı eksik olabilir.",
        ) from None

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

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="settings.smtp.update",
        target_type="firm",
        target_id=current_user.firm_id,
        metadata={"smtp_host": req.smtp_host, "smtp_port": req.smtp_port},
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
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="settings.smtp.delete",
        target_type="firm",
        target_id=current_user.firm_id,
        metadata={},
    )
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

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="settings.sms.update",
        target_type="firm",
        target_id=current_user.firm_id,
        metadata={"sender_id": req.sender_id},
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
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="settings.sms.delete",
        target_type="firm",
        target_id=current_user.firm_id,
        metadata={},
    )
    return SmsSettingsStatus(sms_configured=False)


# ---------------------------------------------------------------------------
# Per-firm reminder cadence (spec 038)
# ---------------------------------------------------------------------------


class ReminderSettingsOut(BaseModel):
    reminder_days: list[int]
    sms_reminder_levels: list[int]
    source: str  # "per_firm" | "global_default"


class ReminderSettingsIn(BaseModel):
    reminder_days: list[int]
    sms_reminder_levels: list[int]


def _parse_comma_ints(value: str) -> list[int]:
    """Parse a comma-separated string of ints, dropping invalid entries."""
    result: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.append(int(part))
        except ValueError:
            pass
    return result


@router.get("/settings/reminders", response_model=ReminderSettingsOut)
def get_reminder_settings(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Return the firm's reminder cadence with the resolved values and
    whether they come from per-firm config or the global default."""
    firm = db.get_one(Firm, current_user.firm_id)

    if firm.reminder_days is not None:
        reminder_days = _parse_comma_ints(firm.reminder_days)
        sms_levels = _parse_comma_ints(
            firm.sms_reminder_levels or ""
        )
        return ReminderSettingsOut(
            reminder_days=sorted(reminder_days, reverse=True),
            sms_reminder_levels=sms_levels,
            source="per_firm",
        )

    # Fall back to global env-var defaults.
    return ReminderSettingsOut(
        reminder_days=get_reminder_days(),
        sms_reminder_levels=get_sms_reminder_levels(),
        source="global_default",
    )


@router.put("/settings/reminders", response_model=ReminderSettingsOut)
def put_reminder_settings(
    req: ReminderSettingsIn,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Set or update the firm's per-firm reminder cadence (spec 038).

    Validates that sms_reminder_levels is a subset of reminder_days.
    Stores both as comma-separated strings in the firms table.
    """
    if not req.reminder_days:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="reminder_days boş olamaz.",
        )
    if any(d < 1 for d in req.reminder_days):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="reminder_days değerleri pozitif tam sayı olmalıdır.",
        )
    if len(set(req.reminder_days)) != len(req.reminder_days):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="reminder_days içinde tekrarlanan değer var.",
        )
    if len(set(req.sms_reminder_levels)) != len(req.sms_reminder_levels):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="sms_reminder_levels içinde tekrarlanan değer var.",
        )
    invalid_sms = [lvl for lvl in req.sms_reminder_levels if lvl not in req.reminder_days]
    if invalid_sms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SMS seviyeleri reminder_days içinde değil: {invalid_sms}.",
        )

    firm = db.get_one(Firm, current_user.firm_id)
    firm.reminder_days = ",".join(str(d) for d in sorted(req.reminder_days, reverse=True))
    firm.sms_reminder_levels = ",".join(str(level) for level in req.sms_reminder_levels)
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="settings.reminders.update",
        target_type="firm",
        target_id=current_user.firm_id,
        metadata={
            "reminder_days": req.reminder_days,
            "sms_reminder_levels": req.sms_reminder_levels,
        },
    )
    db.commit()

    return ReminderSettingsOut(
        reminder_days=sorted(req.reminder_days, reverse=True),
        sms_reminder_levels=req.sms_reminder_levels,
        source="per_firm",
    )


@router.delete("/settings/reminders", response_model=ReminderSettingsOut)
def delete_reminder_settings(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Revert to global env-var defaults by setting both columns to NULL."""
    firm = db.get_one(Firm, current_user.firm_id)
    firm.reminder_days = None
    firm.sms_reminder_levels = None
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="settings.reminders.delete",
        target_type="firm",
        target_id=current_user.firm_id,
        metadata={},
    )
    db.commit()

    return ReminderSettingsOut(
        reminder_days=get_reminder_days(),
        sms_reminder_levels=get_sms_reminder_levels(),
        source="global_default",
    )
