"""FastAPI application entry point.

Wires routers, CORS, WebSocket endpoint, and a Postgres LISTEN
loop that forwards notifications from Procrastinate tasks to
WebSocket clients (spec 007).
"""

import asyncio
import json
import logging

import jwt
import psycopg
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.core.settings import settings
from app.routers.auth import router as auth_router
from app.routers.drafts import router as drafts_router
from app.routers.files import router as files_router
from app.websocket import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="PatentFlow TR API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(files_router)
app.include_router(drafts_router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001)
        return

    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        await websocket.close(code=4001)
        return

    firm_id = payload.get("firm_id")
    if not firm_id:
        await websocket.close(code=4001)
        return

    await manager.connect(websocket, firm_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket)


async def _listen_pg_notifications() -> None:
    """Background task: listens on Postgres NOTIFY channel
    'patentflow_events' and forwards messages to WebSocket clients
    via the connection manager."""
    conn = psycopg.connect(settings.procrastinate_database_url, autocommit=True)
    conn.execute("LISTEN patentflow_events")
    logger.info("Listening on Postgres channel 'patentflow_events'")

    loop = asyncio.get_running_loop()

    def _consume() -> dict | None:
        try:
            notify = next(conn.notifies(timeout=1.0))
            return json.loads(notify.payload)
        except StopIteration:
            return None

    while True:
        try:
            msg = await loop.run_in_executor(None, _consume)
            if msg:
                firm_id = msg.pop("firm_id", None)
                if firm_id:
                    await manager.send_to_firm(firm_id, msg)
        except Exception:
            logger.exception("Error in PG notification listener")
            await asyncio.sleep(1)


@app.on_event("startup")
async def startup_event():
    asyncio.create_task(_listen_pg_notifications())
    from app.tasks import procrastinate_app
    procrastinate_app.open()
