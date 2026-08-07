"""ETEBS tebliğ integration endpoints (spec 019).

Staff-only endpoints for triggering ETEBS tebliğ pulls and checking
token status. The actual pull logic runs as a Procrastinate task
(`pull_etebs_notifications`) — these routes just enqueue it and
report status.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.settings import settings
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["etebs"])


class ETEBSStatus(BaseModel):
    token_configured: bool
    base_url: str


class ETEBSPullResponse(BaseModel):
    status: str
    message: str


@router.get("/etebs/status", response_model=ETEBSStatus)
def get_etebs_status(
    current_user: CurrentUser = Depends(require_staff),
):
    """Returns whether the ETEBS token is configured and the base URL
    in use. Does not reveal the token itself."""
    return ETEBSStatus(
        token_configured=settings.etebs_token is not None,
        base_url=settings.etebs_base_url,
    )


@router.post("/etebs/pull", response_model=ETEBSPullResponse, status_code=status.HTTP_202_ACCEPTED)
def trigger_etebs_pull(
    current_user: CurrentUser = Depends(require_staff),
):
    """Enqueue the ETEBS tebliğ pull task for the caller's firm.

    Returns 202 immediately — the actual pull runs asynchronously in
    a Procrastinate worker. The user sees results via WebSocket
    notifications (document.processed events) and the documents list.
    """
    if not settings.etebs_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ETEBS token yapılandırılmamış. Sistem yöneticisinden token girmesini isteyin.",
        )

    from app.tasks import pull_etebs_notifications

    pull_etebs_notifications.configure(
        queue="ocr_high",
        lock=f"etebs_pull_{current_user.firm_id}",
    ).defer(
        firm_id=str(current_user.firm_id),
    )

    return ETEBSPullResponse(
        status="accepted",
        message="ETEBS tebliğ çekme işlemi kuyruğa alındı. Tamamlandığında belgeler listesinde görünecek.",
    )
