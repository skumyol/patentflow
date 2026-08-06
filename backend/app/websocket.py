"""WebSocket connection manager + Postgres LISTEN/NOTIFY bridge.

Single backend instance at MVP scale (ADR-0003), so there's no
cross-instance fan-out problem. Procrastinate tasks NOTIFY on a
Postgres channel; a listener loop forwards those notifications to
the appropriate WebSocket connections.
"""

import asyncio
import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

from app.core.settings import settings

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Tracks WebSocket connections by firm_id so notifications can
    be fanned out only to the right tenant's sessions."""

    def __init__(self) -> None:
        self._connections: dict[WebSocket, str] = {}  # ws -> firm_id
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, firm_id: str) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[websocket] = firm_id

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(websocket, None)

    async def send_to_firm(self, firm_id: str, message: dict) -> None:
        payload = json.dumps(message)
        stale: list[WebSocket] = []
        async with self._lock:
            targets = [
                ws for ws, fid in self._connections.items() if fid == firm_id
            ]
        for ws in targets:
            try:
                await ws.send_text(payload)
            except (WebSocketDisconnect, RuntimeError, ConnectionError):
                stale.append(ws)
        for ws in stale:
            await self.disconnect(ws)


manager = ConnectionManager()


def _send_notify(payload: dict) -> None:
    """pg_notify() is an ordinary function, so its arguments are real bind
    parameters -- unlike the bare `NOTIFY channel, 'literal'` command, which
    only accepts a string literal and would need the payload interpolated
    into the SQL text directly. A payload containing a quote character (an
    error message, a filename) would have broken that syntax at best and
    been an injection point at worst."""
    import psycopg

    conn = psycopg.connect(settings.procrastinate_database_url)
    try:
        conn.autocommit = True
        conn.execute("SELECT pg_notify(%s, %s)", ("patentflow_events", json.dumps(payload)))
    finally:
        conn.close()


def notify_document_processed(firm_id: str, document_id: str, processed_status: str) -> None:
    """Called from a Procrastinate task (sync context) to push a
    notification via Postgres NOTIFY. The listener loop in main.py
    picks it up and forwards to WebSocket clients."""
    _send_notify({
        "type": "document_processed",
        "document_id": document_id,
        "processed_status": processed_status,
        "firm_id": firm_id,
    })


def notify_draft_ready(
    firm_id: str, draft_id: str, file_id: str, status: str = "ready"
) -> None:
    """Fires for a finished draft whether it succeeded or failed -- same as
    notify_document_processed. Without the failure call, a draft that errors
    out sends nothing and the UI sits on "pending" forever with no way to
    learn otherwise (spec 007: no silently stuck pending states)."""
    _send_notify({
        "type": "draft_ready",
        "draft_id": draft_id,
        "file_id": file_id,
        "status": status,
        "firm_id": firm_id,
    })
