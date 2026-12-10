from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse

from services.auth_service import make_user_dependencies
from services.video_manager import VideoError

def create_video_router(video_manager, database_service=None) -> APIRouter:
    router = APIRouter(prefix="/api/videos", tags=["videos"])
    if database_service is not None:
        get_optional_user, _ = make_user_dependencies(database_service)
    else:
        def get_optional_user():
            return None

    @router.post("/upload")
    async def upload_video(file: UploadFile = File(...), current_user=Depends(get_optional_user)):
        try:
            meta = await video_manager.save_upload(file)
            if database_service is not None:
                database_service.create_audit_log(
                    action="VIDEO_UPLOADED",
                    module="Video Processing",
                    description=f"Uploaded video '{meta['filename']}' ({meta.get('total_frames', 0)} frames).",
                    status="Success",
                    user_id=current_user["id"] if current_user else None,
                    username=current_user["username"] if current_user else "system",
                    user_role=current_user.get("role", "operator") if current_user else "system",
                    record_id=meta.get("video_id"),
                )
            return meta
        except VideoError as exc:
            if database_service is not None:
                database_service.create_audit_log(
                    action="VIDEO_UPLOADED",
                    module="Video Processing",
                    description=f"Video upload failed for '{file.filename}': {exc}",
                    status="Failed",
                    user_id=current_user["id"] if current_user else None,
                    username=current_user["username"] if current_user else "system",
                    user_role=current_user.get("role", "operator") if current_user else "system",
                )
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("")
    def list_videos():
        return {"videos": video_manager.list_uploaded_videos()}

    @router.get("/{video_id}")
    def get_video_metadata(video_id: str):
        try:
            return video_manager.get_public_metadata(video_id)
        except VideoError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/{video_id}/preview")
    def get_video_preview(video_id: str):
        try:
            jpeg = video_manager.get_preview_jpeg(video_id)
            return Response(content=jpeg, media_type="image/jpeg")
        except VideoError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/{video_id}/file")
    def stream_video_file(video_id: str):
        try:
            rec = video_manager.get_video_record(video_id)
            return FileResponse(rec["file_path"], filename=rec["filename"])
        except VideoError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return router
