from __future__ import annotations

import asyncio
import base64
import json
import logging
import threading
from typing import Any, Dict, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class StreamHub:
    """Thread-safe WebSocket broadcaster bridging background processing threads to asyncio clients."""

    def __init__(self) -> None:
        self._clients: Set[WebSocket] = set()
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def register(self, ws: WebSocket) -> None:
        await ws.accept()
        with self._lock:
            self._clients.add(ws)

    def unregister(self, ws: WebSocket) -> None:
        with self._lock:
            self._clients.discard(ws)

    def broadcast_sync(self, payload: Dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        with self._lock:
            if not self._clients:
                return
        text = json.dumps(payload)
        asyncio.run_coroutine_threadsafe(self._broadcast_text(text), loop)

    async def _broadcast_text(self, text: str) -> None:
        with self._lock:
            targets = list(self._clients)
        stale = []
        for ws in targets:
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        if stale:
            with self._lock:
                for ws in stale:
                    self._clients.discard(ws)


def create_ws_router(
    stream_hub: StreamHub,
    camera_manager,
    video_processor,
    dashboard_service,
) -> APIRouter:
    router = APIRouter(tags=["websocket"])

    @router.websocket("/ws/stream")
    async def ws_stream(websocket: WebSocket):
        await stream_hub.register(websocket)
        try:
            # Send initial dashboard snapshot immediately on connect
            await websocket.send_text(
                json.dumps({"type": "stats", "stats": dashboard_service.get_snapshot()})
            )
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if msg.get("action") == "update_boundary":
                    video_processor.update_boundary(
                        orientation=msg.get("orientation"),
                        position=msg.get("position"),
                        direction=msg.get("direction"),
                        counting_mode=msg.get("counting_mode"),
                    )
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("Stream WebSocket closed: %s", exc)
        finally:
            stream_hub.unregister(websocket)

    @router.websocket("/ws/camera/preview")
    async def ws_camera_preview(websocket: WebSocket):
        await websocket.accept()
        last_seq = -1
        try:
            while True:
                if camera_manager.is_connected():
                    latest = camera_manager.get_latest_frame()
                    if latest is not None:
                        _, seq, _ = latest
                        if seq != last_seq:
                            last_seq = seq
                            jpeg = camera_manager.get_preview_jpeg(quality=75)
                            if jpeg is not None:
                                b64 = base64.b64encode(jpeg).decode("ascii")
                                await websocket.send_text(
                                    json.dumps(
                                        {
                                            "type": "preview_frame",
                                            "frame": b64,
                                            "camera": camera_manager.get_status(),
                                        }
                                    )
                                )
                await asyncio.sleep(0.05)
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("Camera preview WebSocket closed: %s", exc)

    return router
