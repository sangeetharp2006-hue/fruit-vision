from __future__ import annotations

import logging
import os
from pathlib import Path
import re
from typing import Any, Dict, Optional
import uuid

import cv2
from fastapi import UploadFile

from config import ALLOWED_VIDEO_EXTENSIONS, MAX_UPLOAD_SIZE_MB, UPLOAD_DIR

logger = logging.getLogger(__name__)


class VideoError(RuntimeError):
    """Raised when an uploaded video is invalid, missing, or unreadable."""


def _sanitize_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "uploaded_video.mp4"


class VideoManager:
    """Handles video uploads, format validation, metadata extraction, and frame access."""

    def __init__(self, upload_dir: Path = UPLOAD_DIR) -> None:
        self.upload_dir = Path(upload_dir)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self._registry: Dict[str, Dict[str, Any]] = {}

    async def save_upload(self, file: UploadFile) -> Dict[str, Any]:
        """Validate and persist an uploaded MP4/AVI/MOV file and extract video metadata."""
        if not file.filename:
            raise VideoError("No filename provided.")

        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise VideoError(
                f"Unsupported video format '{ext}'. Allowed formats: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}."
            )

        video_id = str(uuid.uuid4())
        safe_name = _sanitize_filename(file.filename)
        dest_path = self.upload_dir / f"{video_id}_{safe_name}"

        max_bytes = MAX_UPLOAD_SIZE_MB * 1024 * 1024
        written = 0
        try:
            with open(dest_path, "wb") as out:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > max_bytes:
                        raise VideoError(f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_SIZE_MB} MB.")
                    out.write(chunk)
        except Exception:
            if dest_path.exists():
                dest_path.unlink(missing_ok=True)
            raise

        if written == 0:
            dest_path.unlink(missing_ok=True)
            raise VideoError("Uploaded file is empty.")

        try:
            metadata = self.extract_metadata(dest_path)
        except Exception:
            dest_path.unlink(missing_ok=True)
            raise

        record = {
            "video_id": video_id,
            "filename": safe_name,
            "file_path": str(dest_path),
            "size_bytes": written,
            **metadata,
        }
        self._registry[video_id] = record
        logger.info(
            "Uploaded video saved: %s (%dx%d, %.2f FPS, %d frames)",
            safe_name,
            record["width"],
            record["height"],
            record["fps"],
            record["total_frames"],
        )
        return self._public_record(record)

    def register_local_file(self, path: Path) -> Dict[str, Any]:
        """Register an existing video file (used in tests or local batch processing)."""
        if not path.exists():
            raise VideoError(f"Video file does not exist: {path}")
        ext = path.suffix.lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise VideoError(f"Unsupported video format '{ext}'.")
        metadata = self.extract_metadata(path)
        video_id = str(uuid.uuid4())
        record = {
            "video_id": video_id,
            "filename": path.name,
            "file_path": str(path),
            "size_bytes": path.stat().st_size,
            **metadata,
        }
        self._registry[video_id] = record
        return self._public_record(record)

    def extract_metadata(self, file_path: Path) -> Dict[str, Any]:
        """Open video via OpenCV and extract resolution, FPS, frame count, and duration."""
        cap = cv2.VideoCapture(str(file_path))
        if not cap.isOpened():
            cap.release()
            raise VideoError("Unable to decode video file. The file may be corrupted or use an unsupported codec.")

        try:
            ret, frame = cap.read()
            if not ret or frame is None:
                raise VideoError("Video file contains no readable frames.")

            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or int(frame.shape[1])
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or int(frame.shape[0])
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if fps <= 0 or fps > 240:
                fps = 30.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            duration_sec = round(total_frames / fps, 2) if total_frames > 0 else 0.0

            return {
                "width": width,
                "height": height,
                "fps": round(fps, 2),
                "total_frames": total_frames,
                "duration_sec": duration_sec,
            }
        finally:
            cap.release()

    def get_video_record(self, video_id: str) -> Dict[str, Any]:
        if video_id in self._registry:
            rec = self._registry[video_id]
            if Path(rec["file_path"]).exists():
                return rec
        # Re-discover from disk if server restarted
        for candidate in self.upload_dir.glob(f"{video_id}_*"):
            if candidate.suffix.lower() in ALLOWED_VIDEO_EXTENSIONS:
                metadata = self.extract_metadata(candidate)
                original_name = candidate.name.split("_", 1)[1] if "_" in candidate.name else candidate.name
                rec = {
                    "video_id": video_id,
                    "filename": original_name,
                    "file_path": str(candidate),
                    "size_bytes": candidate.stat().st_size,
                    **metadata,
                }
                self._registry[video_id] = rec
                return rec
        raise VideoError(f"Video '{video_id}' not found. Please upload the video again.")

    def get_public_metadata(self, video_id: str) -> Dict[str, Any]:
        return self._public_record(self.get_video_record(video_id))

    def open_capture(self, video_id: str) -> cv2.VideoCapture:
        rec = self.get_video_record(video_id)
        cap = cv2.VideoCapture(rec["file_path"])
        if not cap.isOpened():
            cap.release()
            raise VideoError(f"Failed to open video stream for '{rec['filename']}'.")
        return cap

    def get_preview_jpeg(self, video_id: str, frame_index: int = 0) -> bytes:
        cap = self.open_capture(video_id)
        try:
            if frame_index > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            ret, frame = cap.read()
            if not ret or frame is None:
                raise VideoError("Unable to extract preview frame from video.")
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if not ok:
                raise VideoError("Failed to encode video preview frame.")
            return buf.tobytes()
        finally:
            cap.release()

    def list_uploaded_videos(self) -> list[Dict[str, Any]]:
        items = []
        for path in sorted(self.upload_dir.iterdir(), key=os.path.getmtime, reverse=True):
            if not path.is_file() or path.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
                continue
            if "_" not in path.name:
                continue
            vid, orig = path.name.split("_", 1)
            if vid not in self._registry:
                try:
                    meta = self.extract_metadata(path)
                    self._registry[vid] = {
                        "video_id": vid,
                        "filename": orig,
                        "file_path": str(path),
                        "size_bytes": path.stat().st_size,
                        **meta,
                    }
                except Exception:
                    continue
            items.append(self._public_record(self._registry[vid]))
        return items

    @staticmethod
    def _public_record(rec: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "video_id": rec["video_id"],
            "filename": rec["filename"],
            "size_bytes": rec["size_bytes"],
            "width": rec["width"],
            "height": rec["height"],
            "fps": rec["fps"],
            "total_frames": rec["total_frames"],
            "duration_sec": rec["duration_sec"],
            "stream_url": f"/api/videos/{rec['video_id']}/file",
            "preview_url": f"/api/videos/{rec['video_id']}/preview",
        }
