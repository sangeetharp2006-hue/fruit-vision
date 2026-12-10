from __future__ import annotations

from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from config import ALLOWED_IMAGE_EXTENSIONS, MAX_UPLOAD_SIZE_MB
from services.auth_service import make_user_dependencies
from services.camera_manager import CameraError, CameraLockedError
from services.video_manager import VideoError

class BoundaryPayload(BaseModel):
    orientation: str = Field(default="vertical", pattern="^(vertical|horizontal)$")
    position: float = Field(default=0.60, ge=0.10, le=0.90)
    direction: str = Field(
        default="any",
        pattern="^(left_to_right|right_to_left|top_to_bottom|bottom_to_top|any)$",
    )
    counting_mode: str = Field(
        default="all_detected",
        pattern="^(all_detected|boundary_crossing)$",
    )


class StartProcessingRequest(BaseModel):
    source_type: str = Field(..., pattern="^(camera|video)$")
    video_id: Optional[str] = None
    boundary: Optional[BoundaryPayload] = None


class DetectionSettingsPayload(BaseModel):
    conf_threshold: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    iou_threshold: Optional[float] = Field(default=None, ge=0.10, le=0.95)
    boundary: Optional[BoundaryPayload] = None


def create_processing_router(video_processor, database_service=None) -> APIRouter:
    router = APIRouter(prefix="/api/processing", tags=["processing"])
    if database_service is not None:
        get_optional_user, _ = make_user_dependencies(database_service)
    else:
        def get_optional_user():
            return None

    def _audit(
        action: str,
        module: str,
        description: str,
        status: str = "Success",
        user=None,
        record_id: Optional[str] = None,
    ) -> None:
        if database_service is None:
            return
        database_service.create_audit_log(
            action=action,
            module=module,
            description=description,
            status=status,
            user_id=user["id"] if user else None,
            username=user["username"] if user else "system",
            user_role=user.get("role", "operator") if user else "system",
            record_id=record_id,
        )

    @router.get("/status")
    def get_status():
        return video_processor.get_status()

    @router.post("/start")
    def start_processing(payload: StartProcessingRequest, current_user=Depends(get_optional_user)):
        module_name = "Live Camera" if payload.source_type == "camera" else "Video Processing"
        try:
            boundary_dict = payload.boundary.model_dump() if payload.boundary else None
            res = video_processor.start(
                source_type=payload.source_type,
                video_id=payload.video_id,
                boundary=boundary_dict,
                user_id=current_user["id"] if current_user else None,
                user_ctx=current_user,
            )
            _audit(
                "PROCESSING_STARTED",
                module_name,
                f"Started {payload.source_type} processing session ({res.get('source_detail') or 'source'}).",
                status="Success",
                user=current_user,
                record_id=res.get("session_id"),
            )
            return res
        except (CameraLockedError,) as exc:
            _audit("PROCESSING_STARTED", module_name, f"Start blocked: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (CameraError, VideoError, ValueError, RuntimeError) as exc:
            _audit("PROCESSING_STARTED", module_name, f"Start failed: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/pause")
    def pause_processing(current_user=Depends(get_optional_user)):
        try:
            res = video_processor.pause()
            _audit(
                "PROCESSING_PAUSED",
                "Live Camera" if res.get("input_source") == "camera" else "Video Processing",
                "Paused active processing session.",
                status="Success",
                user=current_user,
                record_id=res.get("session_id"),
            )
            return res
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/resume")
    def resume_processing(current_user=Depends(get_optional_user)):
        try:
            res = video_processor.resume()
            _audit(
                "PROCESSING_RESUMED",
                "Live Camera" if res.get("input_source") == "camera" else "Video Processing",
                "Resumed paused processing session.",
                status="Success",
                user=current_user,
                record_id=res.get("session_id"),
            )
            return res
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/stop")
    def stop_processing():
        return video_processor.stop()

    @router.post("/reset")
    def reset_processing(current_user=Depends(get_optional_user)):
        try:
            res = video_processor.reset_session()
            _audit(
                "COUNTING_SESSION_RESET",
                "Real-Time Counting",
                "Reset counting session totals and active tracker state.",
                status="Success",
                user=current_user,
            )
            return res
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @router.put("/boundary")
    def update_boundary(payload: BoundaryPayload, current_user=Depends(get_optional_user)):
        cfg = video_processor.update_boundary(
            orientation=payload.orientation,
            position=payload.position,
            direction=payload.direction,
            counting_mode=payload.counting_mode,
        )
        _audit(
            "SETTINGS_UPDATED",
            "Real-Time Counting",
            f"Updated boundary ({cfg['orientation']}, pos={cfg['position']:.2f}, mode={cfg['counting_mode']}).",
            status="Success",
            user=current_user,
        )
        return {"boundary": cfg}

    @router.put("/settings")
    def update_settings(payload: DetectionSettingsPayload, current_user=Depends(get_optional_user)):
        model_info = video_processor.update_detection_settings(
            conf_threshold=payload.conf_threshold,
            iou_threshold=payload.iou_threshold,
        )
        boundary_cfg = None
        if payload.boundary is not None:
            boundary_cfg = video_processor.update_boundary(
                orientation=payload.boundary.orientation,
                position=payload.boundary.position,
                direction=payload.boundary.direction,
                counting_mode=payload.boundary.counting_mode,
            )
        else:
            boundary_cfg = video_processor.get_status().get("boundary")
        _audit(
            "SETTINGS_UPDATED",
            "Settings",
            f"Updated detection settings (conf={model_info['conf_threshold']}, iou={model_info['iou_threshold']}).",
            status="Success",
            user=current_user,
        )
        return {"model": model_info, "boundary": boundary_cfg}

    @router.post("/photo")
    async def detect_photo(
        file: UploadFile = File(...),
        orientation: Optional[str] = Form(default=None),
        position: Optional[float] = Form(default=None),
        direction: Optional[str] = Form(default=None),
        counting_mode: Optional[str] = Form(default=None),
        current_user=Depends(get_optional_user),
    ):
        if not file.filename:
            raise HTTPException(status_code=400, detail="No image filename provided.")
        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}.",
            )
        raw = await file.read()
        if not raw:
            raise HTTPException(status_code=400, detail="Uploaded photo is empty.")
        if len(raw) > MAX_UPLOAD_SIZE_MB * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Uploaded photo exceeds maximum size limit.")

        safe_name = Path(file.filename).name
        _audit(
            "IMAGE_UPLOADED",
            "Photo Processing",
            f"Uploaded image '{safe_name}' for fruit detection.",
            status="Success",
            user=current_user,
        )

        boundary_override = None
        if any(v is not None for v in (orientation, position, direction, counting_mode)):
            boundary_override = {
                "orientation": orientation,
                "position": position,
                "direction": direction,
                "counting_mode": counting_mode,
            }

        try:
            res = video_processor.process_photo(
                image_bytes=raw,
                filename=safe_name,
                boundary=boundary_override,
                user_id=current_user["id"] if current_user else None,
                user_ctx=current_user,
            )
            stats = res.get("stats") or {}
            summary = stats.get("summary") or {}
            _audit(
                "PROCESSING_COMPLETED",
                "Photo Processing",
                f"Photo '{safe_name}' processed: {summary.get('total_detected', 0)} detected, {summary.get('total_counted', 0)} counted.",
                status="Success",
                user=current_user,
                record_id=stats.get("session_id"),
            )
            return res
        except RuntimeError as exc:
            _audit("PROCESSING_FAILED", "Photo Processing", f"Photo '{safe_name}' blocked: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            _audit("PROCESSING_FAILED", "Photo Processing", f"Photo '{safe_name}' failed: {exc}", status="Failed", user=current_user)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/video/{session_id}/download")
    def download_processed_video(session_id: str, current_user=Depends(get_optional_user)):
        if database_service is None:
            raise HTTPException(status_code=404, detail="Processed media storage unavailable.")
        path = database_service.get_processed_media_path(session_id)
        if not path or path.suffix.lower() not in (".mp4", ".avi", ".mov"):
            raise HTTPException(status_code=404, detail="Processed video not available for this session.")
        _audit(
            "PROCESSED_MEDIA_DOWNLOADED",
            "Video Processing",
            f"Downloaded processed video for session {session_id[:8]}.",
            status="Success",
            user=current_user,
            record_id=session_id,
        )
        return FileResponse(str(path), media_type="video/mp4", filename=f"fruitvision_processed_{session_id[:8]}.mp4")

    @router.get("/photo/{session_id}/download")
    def download_processed_photo(session_id: str, current_user=Depends(get_optional_user)):
        if database_service is None:
            raise HTTPException(status_code=404, detail="Processed media storage unavailable.")
        path = database_service.get_processed_media_path(session_id)
        if not path or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
            raise HTTPException(status_code=404, detail="Processed image not available for this session.")
        _audit(
            "PROCESSED_MEDIA_DOWNLOADED",
            "Photo Processing",
            f"Downloaded processed image for session {session_id[:8]}.",
            status="Success",
            user=current_user,
            record_id=session_id,
        )
        return FileResponse(str(path), media_type="image/jpeg", filename=f"fruitvision_processed_{session_id[:8]}.jpg")

    return router
