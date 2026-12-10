from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from services.auth_service import make_user_dependencies
from services.camera_manager import CameraError, CameraLockedError, mask_rtsp_url

class CameraConnectRequest(BaseModel):
    camera_type: str = Field(..., pattern="^(usb|rtsp)$")
    device_index: Optional[int] = Field(default=0, ge=0, le=20)
    rtsp_url: Optional[str] = None
    width: int = Field(default=1280, ge=160, le=3840)
    height: int = Field(default=720, ge=120, le=2160)
    fps: int = Field(default=30, ge=1, le=120)


class CameraDisconnectRequest(BaseModel):
    force: bool = False


def create_camera_router(camera_manager, database_service=None) -> APIRouter:
    router = APIRouter(prefix="/api/camera", tags=["camera"])
    if database_service is not None:
        get_optional_user, _ = make_user_dependencies(database_service)
    else:
        def get_optional_user():
            return None

    def _audit(action: str, description: str, status: str = "Success", user=None) -> None:
        if database_service is None:
            return
        database_service.create_audit_log(
            action=action,
            module="Live Camera",
            description=description,
            status=status,
            user_id=user["id"] if user else None,
            username=user["username"] if user else "system",
            user_role=user.get("role", "operator") if user else "system",
        )

    @router.get("/detect")
    def detect_cameras():
        cameras = camera_manager.detect_cameras(max_index=5)
        return {"cameras": cameras}

    @router.get("/status")
    def camera_status():
        return camera_manager.get_status()

    @router.post("/connect")
    def connect_camera(payload: CameraConnectRequest, current_user=Depends(get_optional_user)):
        safe_label = (
            f"USB Camera #{payload.device_index}"
            if payload.camera_type == "usb"
            else f"RTSP ({mask_rtsp_url(payload.rtsp_url or '')})"
        )
        try:
            res = camera_manager.connect(
                camera_type=payload.camera_type,
                device_index=payload.device_index,
                rtsp_url=payload.rtsp_url,
                width=payload.width,
                height=payload.height,
                fps=payload.fps,
            )
            _audit("CAMERA_CONNECTED", f"Connected {safe_label}.", status="Success", user=current_user)
            return res
        except CameraLockedError as exc:
            _audit("CAMERA_CONNECTED", f"Failed to connect {safe_label}: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CameraError as exc:
            _audit("CAMERA_CONNECTED", f"Failed to connect {safe_label}: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/disconnect")
    def disconnect_camera(payload: CameraDisconnectRequest | None = None, current_user=Depends(get_optional_user)):
        try:
            force = payload.force if payload else False
            res = camera_manager.disconnect(force=force)
            _audit("CAMERA_DISCONNECTED", "Disconnected live camera feed.", status="Success", user=current_user)
            return res
        except CameraLockedError as exc:
            _audit("CAMERA_DISCONNECTED", f"Camera disconnect blocked: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @router.post("/reconnect")
    def reconnect_camera(current_user=Depends(get_optional_user)):
        try:
            res = camera_manager.reconnect()
            _audit("CAMERA_RECONNECTED", "Reconnected active camera feed.", status="Success", user=current_user)
            return res
        except CameraLockedError as exc:
            _audit("CAMERA_RECONNECTED", f"Camera reconnect locked: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CameraError as exc:
            _audit("CAMERA_RECONNECTED", f"Camera reconnect failed: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/preview.jpg")
    def preview_snapshot():
        jpeg = camera_manager.get_preview_jpeg()
        if jpeg is None:
            raise HTTPException(status_code=404, detail="No live camera preview frame available.")
        return Response(content=jpeg, media_type="image/jpeg")

    return router
