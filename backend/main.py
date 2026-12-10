from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.routes_audit import create_audit_router
from api.routes_auth import create_auth_router
from api.routes_camera import create_camera_router
from api.routes_dashboard import create_dashboard_router
from api.routes_history import create_history_router
from api.routes_processing import create_processing_router
from api.routes_video import create_video_router
from api.routes_ws import StreamHub, create_ws_router
from services.boundary_detector import BoundaryDetector
from services.camera_manager import CameraManager
from services.dashboard_service import DashboardService
from services.database import DatabaseService
from services.fruit_counter import FruitCounter
from services.fruit_detector import FruitDetector
from services.fruit_segmenter import FruitSegmenter
from services.object_tracker import ObjectTracker
from services.video_manager import VideoManager
from services.video_processor import VideoProcessor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("fruit_conveyor")


def create_app(load_model_on_startup: bool = False, database_url: str | None = None) -> FastAPI:
    camera_manager = CameraManager()
    video_manager = VideoManager()
    fruit_detector = FruitDetector()
    fruit_segmenter = FruitSegmenter()
    object_tracker = ObjectTracker()
    boundary_detector = BoundaryDetector()
    fruit_counter = FruitCounter()
    dashboard_service = DashboardService()
    database_service = DatabaseService(database_url) if database_url else DatabaseService()
    stream_hub = StreamHub()

    video_processor = VideoProcessor(
        camera_manager=camera_manager,
        video_manager=video_manager,
        detector=fruit_detector,
        segmenter=fruit_segmenter,
        tracker=object_tracker,
        boundary_detector=boundary_detector,
        counter=fruit_counter,
        dashboard_service=dashboard_service,
        database_service=database_service,
    )
    video_processor.set_broadcaster(stream_hub.broadcast_sync)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stream_hub.bind_loop(asyncio.get_running_loop())
        if load_model_on_startup:
            try:
                fruit_detector.ensure_loaded()
            except Exception as exc:
                logger.warning("Model pre-load skipped or failed: %s", exc)
        db_status = database_service.check_connection()
        if db_status.get("connected"):
            logger.info("Database ready (dialect=%s)", db_status.get("dialect"))
        else:
            logger.error("Database is not reachable at startup")
        yield
        video_processor.stop()
        camera_manager.disconnect(force=True)

    app = FastAPI(
        title="Real-Time Fruit Detection, Segmentation & Counting API",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(create_auth_router(database_service))
    app.include_router(create_camera_router(camera_manager, database_service))
    app.include_router(create_video_router(video_manager, database_service))
    app.include_router(create_processing_router(video_processor, database_service))
    app.include_router(
        create_dashboard_router(
            dashboard_service,
            database_service=database_service,
            camera_manager=camera_manager,
            video_processor=video_processor,
        )
    )
    app.include_router(create_history_router(database_service))
    app.include_router(create_audit_router(database_service))
    app.include_router(create_ws_router(stream_hub, camera_manager, video_processor, dashboard_service))

    @app.get("/api/health")
    def health():
        db_status = database_service.check_connection()
        return {
            "status": "ok" if db_status.get("connected") else "degraded",
            "database": db_status,
            "camera": camera_manager.get_status(),
            "processing": video_processor.get_status(),
        }

    # Serve built React frontend in production if frontend/dist exists
    frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if frontend_dist.exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path.startswith("ws/"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = frontend_dist / full_path
            if full_path and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
