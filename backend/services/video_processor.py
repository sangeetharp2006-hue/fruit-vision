from __future__ import annotations

import base64
import logging
import threading
import time
from typing import Any, Callable, Dict, Optional

import cv2
import numpy as np

from config import PROCESSED_DIR, PROCESS_MAX_WIDTH
from services.boundary_detector import BoundaryDetector
from services.camera_manager import CameraError, CameraManager
from services.dashboard_service import DashboardService
from services.database import DatabaseService
from services.fruit_counter import FruitCounter
from services.fruit_detector import FruitDetector
from services.fruit_segmenter import FruitSegmenter
from services.object_tracker import ObjectTracker
from services.video_manager import VideoManager

logger = logging.getLogger(__name__)


class VideoProcessor:
    """
    Unified detection, instance segmentation, ByteTrack tracking, and boundary counting pipeline
    used identically by both Live Camera and Uploaded Video inputs.
    """

    def __init__(
        self,
        camera_manager: CameraManager,
        video_manager: VideoManager,
        detector: FruitDetector,
        segmenter: FruitSegmenter,
        tracker: ObjectTracker,
        boundary_detector: BoundaryDetector,
        counter: FruitCounter,
        dashboard_service: DashboardService,
        database_service: DatabaseService,
    ) -> None:
        self.camera_manager = camera_manager
        self.video_manager = video_manager
        self.detector = detector
        self.segmenter = segmenter
        self.tracker = tracker
        self.boundary_detector = boundary_detector
        self.counter = counter
        self.dashboard_service = dashboard_service
        self.database_service = database_service

        self._lock = threading.RLock()
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        self._status: str = "idle"  # idle | running | paused | stopped | completed | error
        self._session_id: Optional[str] = None
        self._source_type: Optional[str] = None
        self._source_detail: Optional[str] = None
        self._video_id: Optional[str] = None
        self._total_frames: int = 0
        self._frames_processed: int = 0
        self._fps: float = 0.0
        self._start_wall_time: float = 0.0
        self._paused_accumulated: float = 0.0
        self._pause_started_at: Optional[float] = None
        self._error_message: Optional[str] = None
        self._user_ctx: Optional[Dict[str, Any]] = None

        self._broadcast_fn: Optional[Callable[[Dict[str, Any]], None]] = None

    def set_broadcaster(self, fn: Callable[[Dict[str, Any]], None]) -> None:
        self._broadcast_fn = fn

    def _emit(self, payload: Dict[str, Any]) -> None:
        if self._broadcast_fn is not None:
            try:
                self._broadcast_fn(payload)
            except Exception as exc:
                logger.debug("WebSocket broadcast error: %s", exc)

    def _boundary_dict(self) -> Dict[str, Any]:
        cfg = self.boundary_detector.config
        return {
            "orientation": cfg.orientation,
            "position": cfg.position,
            "direction": cfg.direction,
            "counting_mode": cfg.counting_mode,
        }

    def update_boundary(
        self,
        orientation: Optional[str] = None,
        position: Optional[float] = None,
        direction: Optional[str] = None,
        counting_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            self.boundary_detector.update_config(
                orientation=orientation,
                position=position,
                direction=direction,
                counting_mode=counting_mode,
            )
            cfg = self._boundary_dict()
            snap = self.dashboard_service.update_boundary(cfg)
            self._emit({"type": "stats", "stats": snap})
            return cfg

    def update_detection_settings(
        self,
        conf_threshold: Optional[float] = None,
        iou_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        info = self.detector.update_thresholds(conf_threshold=conf_threshold, iou_threshold=iou_threshold)
        return info

    def start(
        self,
        source_type: str,
        video_id: Optional[str] = None,
        boundary: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        user_ctx: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            if self._status in ("running", "paused"):
                raise RuntimeError("A processing session is already active. Stop it before starting a new one.")

            if boundary:
                self.boundary_detector.update_config(
                    orientation=boundary.get("orientation"),
                    position=boundary.get("position"),
                    direction=boundary.get("direction"),
                    counting_mode=boundary.get("counting_mode"),
                )

            # Validate source before creating DB session
            video_meta: Optional[Dict[str, Any]] = None
            if source_type == "camera":
                if not self.camera_manager.is_connected():
                    raise CameraError("No connected camera available. Connect a camera first.")
                cam_status = self.camera_manager.get_status()
                source_label = cam_status.get("label") or "Live Camera"
                video_filename = None
                target_fps = int(round(cam_status.get("fps") or 30))
                total_frames = 0
            elif source_type == "video":
                if not video_id:
                    raise ValueError("video_id is required when source_type is 'video'.")
                video_meta = self.video_manager.get_public_metadata(video_id)
                source_label = video_meta["filename"]
                video_filename = video_meta["filename"]
                target_fps = int(round(video_meta.get("fps") or 30))
                total_frames = int(video_meta.get("total_frames") or 0)
            else:
                raise ValueError(f"Unsupported source_type '{source_type}'.")

            # Reset pipeline state for fresh session
            self.counter.reset()
            self.boundary_detector.reset()
            self.tracker.reset(frame_rate=target_fps)

            b_cfg = self._boundary_dict()
            session_id = self.database_service.create_session(
                input_source=source_type,
                source_label=source_label,
                video_filename=video_filename,
                boundary_position=b_cfg["position"],
                boundary_orientation=b_cfg["orientation"],
                boundary_direction=b_cfg["direction"],
                user_id=user_id,
            )

            if source_type == "camera":
                try:
                    self.camera_manager.acquire_processing_lock(session_id)
                except Exception:
                    self.database_service.finalize_session(
                        session_id=session_id,
                        status="error",
                        total_detected=0,
                        total_counted=0,
                        counts_by_category={},
                        avg_fps=0.0,
                        processing_time_sec=0.0,
                        frames_processed=0,
                        boundary_position=b_cfg["position"],
                        boundary_orientation=b_cfg["orientation"],
                        boundary_direction=b_cfg["direction"],
                        error_message="Camera locked by another session.",
                    )
                    raise

            self._session_id = session_id
            self._source_type = source_type
            self._source_detail = source_label
            self._video_id = video_id
            self._total_frames = total_frames
            self._frames_processed = 0
            self._fps = 0.0
            self._start_wall_time = time.perf_counter()
            self._paused_accumulated = 0.0
            self._pause_started_at = None
            self._error_message = None
            self._user_ctx = user_ctx or ({"id": user_id} if user_id else None)
            self._status = "running"

            self._stop_event.clear()
            self._pause_event.clear()

            snap = self.dashboard_service.reset(
                session_id=session_id,
                input_source=source_type,
                source_detail=source_label,
                boundary_cfg=b_cfg,
            )
            snap["status"] = "running"
            snap["total_frames"] = total_frames
            self._emit({"type": "stats", "stats": snap})

            self._worker_thread = threading.Thread(
                target=self._run_loop,
                args=(session_id, source_type, video_id, target_fps),
                name=f"FruitProcessor-{session_id[:8]}",
                daemon=True,
            )
            self._worker_thread.start()
            return self.get_status()

    def pause(self) -> Dict[str, Any]:
        with self._lock:
            if self._status != "running":
                raise RuntimeError("Cannot pause because processing is not running.")
            self._pause_event.set()
            self._pause_started_at = time.perf_counter()
            self._status = "paused"
            snap = self.dashboard_service.get_snapshot()
            snap["status"] = "paused"
            self._emit({"type": "stats", "stats": snap})
            return self.get_status()

    def resume(self) -> Dict[str, Any]:
        with self._lock:
            if self._status != "paused":
                raise RuntimeError("Cannot resume because processing is not paused.")
            if self._pause_started_at is not None:
                self._paused_accumulated += time.perf_counter() - self._pause_started_at
                self._pause_started_at = None
            self._pause_event.clear()
            self._status = "running"
            snap = self.dashboard_service.get_snapshot()
            snap["status"] = "running"
            self._emit({"type": "stats", "stats": snap})
            return self.get_status()

    def stop(self) -> Dict[str, Any]:
        thread: Optional[threading.Thread] = None
        with self._lock:
            if self._status not in ("running", "paused"):
                return self.get_status()
            self._stop_event.set()
            self._pause_event.clear()
            thread = self._worker_thread

        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=5.0)
        return self.get_status()

    def reset_session(self) -> Dict[str, Any]:
        with self._lock:
            if self._status in ("running", "paused"):
                raise RuntimeError("Stop the active processing session before resetting counts.")
            self.counter.reset()
            self.boundary_detector.reset()
            self.tracker.reset()
            self._session_id = None
            self._source_type = None
            self._source_detail = None
            self._video_id = None
            self._total_frames = 0
            self._frames_processed = 0
            self._fps = 0.0
            self._error_message = None
            self._status = "idle"
            snap = self.dashboard_service.reset(boundary_cfg=self._boundary_dict())
            self._emit({"type": "stats", "stats": snap})
            return self.get_status()

    def process_photo(
        self,
        image_bytes: bytes,
        filename: str,
        boundary: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        user_ctx: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run unified YOLO detection, segmentation, and counting on a single uploaded photo."""
        with self._lock:
            if self._status in ("running", "paused"):
                raise RuntimeError("Stop the active processing session before detecting a photo.")

            arr = np.frombuffer(image_bytes, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None or frame.size == 0:
                raise ValueError("Unable to decode image file. Please upload a valid JPG, PNG, WEBP, or BMP photo.")

            if boundary:
                self.boundary_detector.update_config(
                    orientation=boundary.get("orientation"),
                    position=boundary.get("position"),
                    direction=boundary.get("direction"),
                    counting_mode=boundary.get("counting_mode"),
                )

            fh, fw = frame.shape[:2]
            max_dim = max(fw, fh)
            if max_dim > PROCESS_MAX_WIDTH:
                scale = PROCESS_MAX_WIDTH / max_dim
                frame = cv2.resize(
                    frame,
                    (max(1, int(round(fw * scale))), max(1, int(round(fh * scale)))),
                    interpolation=cv2.INTER_LINEAR,
                )

            self.counter.reset()
            self.boundary_detector.reset()
            self.tracker.reset()

            b_cfg = self._boundary_dict()
            session_id = self.database_service.create_session(
                input_source="photo",
                source_label=filename,
                video_filename=filename,
                boundary_position=b_cfg["position"],
                boundary_orientation=b_cfg["orientation"],
                boundary_direction=b_cfg["direction"],
                user_id=user_id,
            )

            self._session_id = session_id
            self._source_type = "photo"
            self._source_detail = filename
            self._video_id = None
            self._total_frames = 1
            self._frames_processed = 1
            self._start_wall_time = time.perf_counter()
            self._paused_accumulated = 0.0
            self._pause_started_at = None
            self._error_message = None

            t0 = time.perf_counter()
            self.detector.ensure_loaded()
            detections = self.detector.detect(frame)

            h, w = frame.shape[:2]
            tracked: list[dict] = []
            for idx in range(len(detections.boxes_xyxy)):
                x1, y1, x2, y2 = [float(v) for v in detections.boxes_xyxy[idx]]
                cx = 0.5 * (x1 + x2)
                cy = 0.5 * (y1 + y2)
                tracked.append(
                    {
                        "track_id": idx + 1,
                        "bbox": (int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2))),
                        "centroid": (cx, cy),
                        "category": detections.labels[idx],
                        "confidence": float(detections.confidences[idx]),
                        "mask_polygon": detections.masks_xy[idx] if idx < len(detections.masks_xy) else None,
                        "mask_area_px": 0,
                    }
                )

            tracked = self.segmenter.attach_mask_metrics(tracked)
            tracked, to_count = self.boundary_detector.evaluate_tracks(tracked, w, h, 1)
            if self.boundary_detector.config.counting_mode == "boundary_crossing":
                to_count = [obj for obj in tracked if obj.get("region") == "counting"]

            self.counter.register_active_tracks(tracked)
            new_events = self.counter.process_crossings(to_count, 1)

            for ev in new_events:
                self.database_service.record_counting_event(
                    session_id=session_id,
                    track_id=ev["track_id"],
                    category=ev["category"],
                    confidence=ev["confidence"],
                    frame_number=1,
                    timestamp=ev["ts_obj"],
                )

            self.boundary_detector.draw_overlay(frame)
            self.segmenter.render_overlays(frame, tracked, self.counter._counted_track_ids)

            ok, jpg = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            processed_photo_path: Optional[str] = None
            if ok:
                out_file = PROCESSED_DIR / f"{session_id}.jpg"
                try:
                    out_file.write_bytes(jpg.tobytes())
                    processed_photo_path = str(out_file)
                except Exception as exc:
                    logger.warning("Failed to save processed photo %s: %s", out_file, exc)

            elapsed = max(0.01, time.perf_counter() - t0)
            fps_val = round(1.0 / elapsed, 1)
            self._fps = fps_val
            self._status = "completed"

            counter_summary = self.counter.get_summary()
            self.database_service.finalize_session(
                session_id=session_id,
                status="completed",
                total_detected=counter_summary["total_detected"],
                total_counted=counter_summary["total_counted"],
                counts_by_category=counter_summary["all_counts"],
                avg_fps=fps_val,
                processing_time_sec=elapsed,
                frames_processed=1,
                boundary_position=b_cfg["position"],
                boundary_orientation=b_cfg["orientation"],
                boundary_direction=b_cfg["direction"],
                processed_media_path=processed_photo_path,
            )

            self.dashboard_service.reset(
                session_id=session_id,
                input_source="photo",
                source_detail=filename,
                boundary_cfg=b_cfg,
            )
            snap = self.dashboard_service.update(
                session_id=session_id,
                input_source="photo",
                source_detail=filename,
                status="completed",
                fps=fps_val,
                processing_time_sec=elapsed,
                frames_processed=1,
                total_frames=1,
                boundary_cfg=b_cfg,
                counter_summary=counter_summary,
                active_tracks=tracked,
                counted_ids=self.counter._counted_track_ids,
                build_full=True,
            )
            snap["has_processed_media"] = bool(processed_photo_path)

            b64 = base64.b64encode(jpg.tobytes()).decode("ascii") if ok else ""
            if b64:
                self._emit({"type": "frame_update", "frame": b64, "stats": snap})
            else:
                self._emit({"type": "stats", "stats": snap})

            return {"frame": b64, "stats": snap}

    def _elapsed_active_time(self) -> float:
        now = time.perf_counter()
        paused = self._paused_accumulated
        if self._pause_started_at is not None:
            paused += now - self._pause_started_at
        return max(0.0, now - self._start_wall_time - paused)

    def _run_loop(self, session_id: str, source_type: str, video_id: Optional[str], target_fps: int) -> None:
        video_cap: Optional[cv2.VideoCapture] = None
        video_writer: Optional[cv2.VideoWriter] = None
        processed_video_file = PROCESSED_DIR / f"{session_id}.mp4"
        last_cam_seq = -1
        final_status = "stopped"
        error_msg: Optional[str] = None
        fps_ema = 0.0
        video_stride = 1

        try:
            # Warm up YOLO weights before reading frames
            self.detector.ensure_loaded()

            if source_type == "video":
                assert video_id is not None
                video_cap = self.video_manager.open_capture(video_id)
                video_meta = self.video_manager.get_public_metadata(video_id)
                is_4k = max(video_meta.get("width", 0), video_meta.get("height", 0)) >= 2000
                video_stride = 2 if (is_4k and target_fps >= 20 and self._total_frames >= 60) else 1
            else:
                video_stride = 1

            frame_interval = 1.0 / 30.0
            last_full_stats_emit = 0.0

            while not self._stop_event.is_set():
                if self._pause_event.is_set():
                    time.sleep(0.05)
                    continue

                loop_start = time.perf_counter()

                if source_type == "camera":
                    if not self.camera_manager.is_connected():
                        cam_st = self.camera_manager.get_status()
                        raise CameraError(cam_st.get("error_message") or "Live camera disconnected during processing.")
                    latest = self.camera_manager.get_latest_frame()
                    if latest is None:
                        time.sleep(0.005)
                        continue
                    frame, seq, _ = latest
                    if seq == last_cam_seq:
                        time.sleep(0.003)
                        continue
                    last_cam_seq = seq
                    self._frames_processed += 1
                else:
                    assert video_cap is not None
                    if video_stride > 1:
                        for _ in range(video_stride - 1):
                            if not video_cap.grab():
                                break
                            self._frames_processed += 1
                    ret, frame = video_cap.read()
                    if not ret or frame is None:
                        final_status = "completed"
                        break
                    self._frames_processed += 1

                # Resize oversized frames keeping longest edge <= PROCESS_MAX_WIDTH (handles portrait & landscape)
                fh, fw = frame.shape[:2]
                max_dim = max(fw, fh)
                if max_dim > PROCESS_MAX_WIDTH:
                    scale = PROCESS_MAX_WIDTH / max_dim
                    frame = cv2.resize(
                        frame,
                        (max(1, int(round(fw * scale))), max(1, int(round(fh * scale)))),
                        interpolation=cv2.INTER_LINEAR,
                    )

                frame_num = self._frames_processed

                annotated, new_events, active_tracks = self._process_single_frame(frame, frame_num)

                if source_type == "video":
                    if video_writer is None:
                        ah, aw = annotated.shape[:2]
                        out_fps = max(1.0, min(30.0, float(target_fps or 24) / max(1, video_stride)))
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        video_writer = cv2.VideoWriter(str(processed_video_file), fourcc, out_fps, (aw, ah))
                    if video_writer is not None and video_writer.isOpened():
                        video_writer.write(annotated)

                # Persist counting events immediately
                for ev in new_events:
                    self.database_service.record_counting_event(
                        session_id=session_id,
                        track_id=ev["track_id"],
                        category=ev["category"],
                        confidence=ev["confidence"],
                        frame_number=ev["frame_number"],
                        timestamp=ev["ts_obj"],
                    )

                proc_dt = max(1e-4, time.perf_counter() - loop_start)
                inst_fps = video_stride / proc_dt
                fps_ema = inst_fps if fps_ema == 0.0 else (0.25 * inst_fps + 0.75 * fps_ema)
                self._fps = fps_ema
                elapsed = self._elapsed_active_time()

                counter_summary = self.counter.get_summary()
                now_wall = time.perf_counter()
                emit_full = bool(new_events) or (now_wall - last_full_stats_emit >= 0.4) or frame_num == 1

                snap = self.dashboard_service.update(
                    session_id=session_id,
                    input_source=source_type,
                    source_detail=self._source_detail,
                    status=self._status,
                    fps=fps_ema,
                    processing_time_sec=elapsed,
                    frames_processed=frame_num,
                    total_frames=self._total_frames,
                    boundary_cfg=self._boundary_dict(),
                    counter_summary=counter_summary,
                    active_tracks=active_tracks,
                    counted_ids=self.counter._counted_track_ids,
                    build_full=emit_full,
                )

                ok, jpg = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 68])
                if ok:
                    b64 = base64.b64encode(jpg.tobytes()).decode("ascii")
                    payload: Dict[str, Any] = {
                        "type": "frame_update",
                        "frame": b64,
                        "quick": {
                            "status": self._status,
                            "fps": round(fps_ema, 1),
                            "processing_time_sec": round(elapsed, 1),
                            "progress_pct": snap["progress_pct"],
                            "summary": snap["summary"],
                            "fruit_counts": snap["fruit_counts"],
                            "category_stats": snap["category_stats"],
                            "input_source": source_type,
                            "input_source_label": snap["input_source_label"],
                        },
                    }
                    if emit_full:
                        payload["stats"] = snap
                        last_full_stats_emit = now_wall
                    self._emit(payload)

                if frame_num % 60 == 0 or new_events:
                    b_cfg = self._boundary_dict()
                    self.database_service.update_session_stats(
                        session_id=session_id,
                        total_detected=counter_summary["total_detected"],
                        total_counted=counter_summary["total_counted"],
                        counts_by_category=counter_summary["all_counts"],
                        avg_fps=fps_ema,
                        processing_time_sec=elapsed,
                        frames_processed=frame_num,
                        boundary_position=b_cfg["position"],
                        boundary_orientation=b_cfg["orientation"],
                        boundary_direction=b_cfg["direction"],
                        status=self._status,
                    )

                # Cap video playback only if faster than 30 FPS
                if source_type == "video":
                    sleep_for = frame_interval - (time.perf_counter() - loop_start)
                    if sleep_for > 0.002:
                        time.sleep(sleep_for)

            if self._stop_event.is_set():
                final_status = "stopped"

        except Exception as exc:
            final_status = "error"
            error_msg = str(exc)
            logger.exception("Processing pipeline error in session %s: %s", session_id, exc)
        finally:
            if video_cap is not None:
                video_cap.release()
            if video_writer is not None:
                video_writer.release()
            if source_type == "camera":
                self.camera_manager.release_processing_lock(session_id)

            saved_video_path: Optional[str] = None
            if source_type == "video" and processed_video_file.exists() and processed_video_file.stat().st_size > 0:
                saved_video_path = str(processed_video_file)

            elapsed = self._elapsed_active_time()
            counter_summary = self.counter.get_summary()
            b_cfg = self._boundary_dict()

            with self._lock:
                self._status = final_status
                self._error_message = error_msg
                user_ctx = self._user_ctx

            self.database_service.finalize_session(
                session_id=session_id,
                status=final_status,
                total_detected=counter_summary["total_detected"],
                total_counted=counter_summary["total_counted"],
                counts_by_category=counter_summary["all_counts"],
                avg_fps=self._fps,
                processing_time_sec=elapsed,
                frames_processed=self._frames_processed,
                boundary_position=b_cfg["position"],
                boundary_orientation=b_cfg["orientation"],
                boundary_direction=b_cfg["direction"],
                error_message=error_msg,
                processed_media_path=saved_video_path,
            )

            module_name = "Live Camera" if source_type == "camera" else "Video Processing"
            if final_status == "error":
                audit_action = "PROCESSING_FAILED"
                audit_status = "Failed"
                audit_desc = f"{module_name} session failed: {error_msg or 'Unknown pipeline error'}"
            elif final_status == "completed":
                audit_action = "PROCESSING_COMPLETED"
                audit_status = "Success"
                audit_desc = (
                    f"{module_name} completed: {counter_summary['total_detected']} detected, "
                    f"{counter_summary['total_counted']} counted across {self._frames_processed} frames."
                )
            else:
                audit_action = "PROCESSING_STOPPED"
                audit_status = "Success"
                audit_desc = (
                    f"{module_name} stopped: {counter_summary['total_detected']} detected, "
                    f"{counter_summary['total_counted']} counted across {self._frames_processed} frames."
                )
            self.database_service.create_audit_log(
                action=audit_action,
                module=module_name,
                description=audit_desc,
                status=audit_status,
                user_id=user_ctx.get("id") if user_ctx else None,
                username=user_ctx.get("username") if user_ctx else "system",
                user_role=user_ctx.get("role") if user_ctx else "system",
                record_id=session_id,
            )

            final_snap = self.dashboard_service.update(
                session_id=session_id,
                input_source=source_type,
                source_detail=self._source_detail,
                status=final_status,
                fps=self._fps,
                processing_time_sec=elapsed,
                frames_processed=self._frames_processed,
                total_frames=self._total_frames,
                boundary_cfg=b_cfg,
                counter_summary=counter_summary,
                active_tracks=[],
                counted_ids=self.counter._counted_track_ids,
                error_message=error_msg,
            )
            final_snap["has_processed_media"] = bool(saved_video_path)
            self._emit({"type": "stats", "stats": final_snap})

    def _process_single_frame(
        self, frame: np.ndarray, frame_number: int
    ) -> tuple[np.ndarray, list[Dict[str, Any]], list[dict]]:
        """Core unified pipeline step: Detect -> Segment -> Track -> Boundary -> Count -> Render."""
        h, w = frame.shape[:2]

        detections = self.detector.detect(frame)
        tracked = self.tracker.update(detections, frame)
        tracked = self.segmenter.attach_mask_metrics(tracked)
        tracked, newly_crossed = self.boundary_detector.evaluate_tracks(tracked, w, h, frame_number)

        self.counter.register_active_tracks(tracked)
        new_events = self.counter.process_crossings(newly_crossed, frame_number)

        # Draw overlays in-place on the resized frame to avoid extra full-frame copy
        self.boundary_detector.draw_overlay(frame)
        self.segmenter.render_overlays(frame, tracked, self.counter._counted_track_ids)

        return frame, new_events, tracked

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "status": self._status,
                "session_id": self._session_id,
                "input_source": self._source_type,
                "source_detail": self._source_detail,
                "frames_processed": self._frames_processed,
                "total_frames": self._total_frames,
                "fps": round(self._fps, 1),
                "processing_time_sec": round(self._elapsed_active_time(), 1) if self._start_wall_time else 0.0,
                "boundary": self._boundary_dict(),
                "error_message": self._error_message,
                "model": self.detector.get_model_info(),
            }
