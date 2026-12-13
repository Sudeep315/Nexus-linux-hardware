"""WebSocket endpoint for live CPU, memory, thermal, and battery telemetry."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.hardware.aggregator import get_live_telemetry

logger = logging.getLogger("nexus.api.ws")
ws_router = APIRouter()


@ws_router.websocket("/ws/telemetry")
async def telemetry_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            payload = get_live_telemetry()
            await websocket.send_json(payload)
            await asyncio.sleep(2.0)
    except WebSocketDisconnect:
        logger.debug("Telemetry WebSocket client disconnected.")
    except Exception as exc:
        logger.warning("Telemetry WebSocket error: %s", exc)
