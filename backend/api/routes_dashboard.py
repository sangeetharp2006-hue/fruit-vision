from __future__ import annotations

from fastapi import APIRouter, Depends

from services.auth_service import make_user_dependencies


def create_dashboard_router(
    dashboard_service,
    database_service=None,
    camera_manager=None,
    video_processor=None,
) -> APIRouter:
    router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
    if database_service is not None:
        get_optional_user, _ = make_user_dependencies(database_service)
    else:
        def get_optional_user():
            return None

    @router.get("/stats")
    def get_dashboard_stats():
        return dashboard_service.get_snapshot()

    @router.get("/overview")
    def get_dashboard_overview(current_user=Depends(get_optional_user)):
        uid = None
        if current_user and str(current_user.get("role", "operator")).lower() != "admin":
            uid = current_user["id"]
        db_overview = (
            database_service.get_overview_metrics(user_id=uid)
            if database_service is not None
            else {
                "summary": {
                    "total_detected": 0,
                    "total_counted": 0,
                    "videos_processed": 0,
                    "images_processed": 0,
                    "camera_sessions": 0,
                    "total_sessions": 0,
                },
                "fruit_distribution": {},
                "daily_stats": [],
                "weekly_stats": [],
                "recent_activities": [],
                "recent_reports": [],
            }
        )
        cam_status = camera_manager.get_status() if camera_manager is not None else {"connected": False}
        proc_status = video_processor.get_status() if video_processor is not None else {"status": "idle", "model": {}}
        model_info = proc_status.get("model") or {}
        db_overview["summary"]["active_cameras"] = 1 if cam_status.get("connected") else 0
        db_overview["camera_status"] = cam_status
        db_overview["system_health"] = {
            "status": "degraded" if proc_status.get("status") == "error" else "healthy",
            "pipeline_status": proc_status.get("status", "idle"),
            "model_name": model_info.get("model_path", "yolov8n-seg.pt"),
            "model_loaded": bool(model_info.get("loaded")),
            "device": model_info.get("device", "cpu"),
            "conf_threshold": model_info.get("conf_threshold", 0.2),
            "iou_threshold": model_info.get("iou_threshold", 0.45),
        }
        return db_overview

    return router
