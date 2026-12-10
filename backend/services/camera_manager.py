from __future__ import annotations

import logging
import platform
import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit, urlunsplit

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class CameraError(RuntimeError):
    """Base exception for camera connection and streaming errors."""


class CameraLockedError(CameraError):
    """Raised when attempting to access a camera already locked by another session."""


def mask_rtsp_url(url: str) -> str:
    """Redact username and password from an RTSP/HTTP URL so credentials are never exposed."""
    if not url:
        return ""
    try:
        parsed = urlsplit(url)
        if parsed.username is not None or parsed.password is not None:
            host_port = parsed.hostname or ""
            if parsed.port:
                host_port = f"{host_port}:{parsed.port}"
            masked_netloc = f"***:***@{host_port}" if parsed.password is not None else f"***@{host_port}"
            return urlunsplit((parsed.scheme, masked_netloc, parsed.path, parsed.query, parsed.fragment))
        return url
    except Exception:
        return "rtsp://***"


class CameraManager:
    """Thread-safe OpenCV camera manager supporting USB/laptop webcams and RTSP IP cameras."""

    MAX_CONSECUTIVE_FAILURES = 30

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cap: Optional[cv2.VideoCapture] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        self._latest_frame: Optional[np.ndarray] = None
        self._frame_timestamp: float = 0.0
        self._frame_seq: int = 0

        self._status: str = "disconnected"  # disconnected | connecting | connected | error
        self._error_message: Optional[str] = None
        self._camera_type: Optional[str] = None  # "usb" | "rtsp"
        self._device_index: Optional[int] = None
        self._rtsp_url_raw: Optional[str] = None  # Never exposed via API or logs
        self._masked_label: Optional[str] = None

        self._requested_width: int = 1280
        self._requested_height: int = 720
        self._requested_fps: int = 30
        self._actual_width: int = 0
        self._actual_height: int = 0
        self._actual_fps: float = 0.0

        self._processing_session_id: Optional[str] = None

    def _open_usb_capture(self, index: int) -> cv2.VideoCapture:
        if platform.system() == "Windows":
            cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            if cap.isOpened():
                return cap
            cap.release()
        return cv2.VideoCapture(index)

    def _open_rtsp_capture(self, url: str) -> cv2.VideoCapture:
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        if cap.isOpened():
            return cap
        cap.release()
        return cv2.VideoCapture(url)

    def detect_cameras(self, max_index: int = 5) -> List[Dict[str, Any]]:
        """Probe local USB/laptop camera indices without disturbing an active connected USB camera."""
        cameras: List[Dict[str, Any]] = []
        with self._lock:
            active_usb_idx = self._device_index if (self._camera_type == "usb" and self._status == "connected") else None
            active_w = self._actual_width
            active_h = self._actual_height
            active_fps = self._actual_fps

        for idx in range(max_index + 1):
            if active_usb_idx is not None and idx == active_usb_idx:
                cameras.append(
                    {
                        "index": idx,
                        "name": f"Camera #{idx} (Active)",
                        "available": True,
                        "width": active_w,
                        "height": active_h,
                        "fps": active_fps,
                        "in_use": True,
                    }
                )
                continue

            cap = None
            try:
                cap = self._open_usb_capture(idx)
                if cap is not None and cap.isOpened():
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        h, w = frame.shape[:2]
                        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
                        cameras.append(
                            {
                                "index": idx,
                                "name": f"USB / Integrated Camera #{idx}",
                                "available": True,
                                "width": int(w),
                                "height": int(h),
                                "fps": round(float(fps), 1) if fps > 0 else 30.0,
                                "in_use": False,
                            }
                        )
            except Exception as exc:
                logger.debug("Camera probe index %s failed: %s", idx, exc)
            finally:
                if cap is not None:
                    cap.release()

        return cameras

    def connect(
        self,
        camera_type: str,
        device_index: Optional[int] = None,
        rtsp_url: Optional[str] = None,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
    ) -> Dict[str, Any]:
        """Connect to a USB/laptop camera or RTSP IP camera."""
        with self._lock:
            if self._processing_session_id is not None:
                raise CameraLockedError(
                    f"Camera is currently locked by active processing session {self._processing_session_id}. "
                    "Stop the active session before changing cameras."
                )

            self._disconnect_unlocked(clear_config=False)
            self._status = "connecting"
            self._error_message = None
            self._camera_type = camera_type
            self._requested_width = width
            self._requested_height = height
            self._requested_fps = fps

            if camera_type == "usb":
                if device_index is None or device_index < 0:
                    self._status = "error"
                    self._error_message = "Valid camera device index is required for USB connection."
                    raise CameraError(self._error_message)
                self._device_index = int(device_index)
                self._rtsp_url_raw = None
                self._masked_label = f"USB Camera #{self._device_index}"
                cap = self._open_usb_capture(self._device_index)
            elif camera_type == "rtsp":
                if not rtsp_url or not rtsp_url.strip():
                    self._status = "error"
                    self._error_message = "RTSP stream URL is required for IP camera connection."
                    raise CameraError(self._error_message)
                clean_url = rtsp_url.strip()
                if not clean_url.lower().startswith(("rtsp://", "rtsps://", "http://", "https://")):
                    self._status = "error"
                    self._error_message = "Invalid stream URL scheme. Expected rtsp://, rtsps://, http://, or https://."
                    raise CameraError(self._error_message)
                self._device_index = None
                self._rtsp_url_raw = clean_url
                masked = mask_rtsp_url(clean_url)
                self._masked_label = f"IP Camera ({masked})"
                cap = self._open_rtsp_capture(clean_url)
            else:
                self._status = "error"
                self._error_message = f"Unsupported camera_type '{camera_type}'."
                raise CameraError(self._error_message)

            if cap is None or not cap.isOpened():
                if cap is not None:
                    cap.release()
                self._status = "error"
                self._error_message = f"Unable to open {self._masked_label}. Check device availability or stream URL."
                logger.warning("Failed to open camera: %s", self._masked_label)
                raise CameraError(self._error_message)

            # Configure capture properties where supported
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if width > 0:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            if height > 0:
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            if fps > 0:
                cap.set(cv2.CAP_PROP_FPS, fps)

            # Verify initial frame read
            ret, frame = cap.read()
            if not ret or frame is None:
                cap.release()
                self._status = "error"
                self._error_message = f"Connected to {self._masked_label}, but no video frames were received."
                logger.warning("Camera yielded no initial frame: %s", self._masked_label)
                raise CameraError(self._error_message)

            self._cap = cap
            h, w = frame.shape[:2]
            reported_fps = cap.get(cv2.CAP_PROP_FPS)
            self._actual_width = int(w)
            self._actual_height = int(h)
            self._actual_fps = round(float(reported_fps), 1) if reported_fps and reported_fps > 0 else float(fps)
            self._latest_frame = frame
            self._frame_timestamp = time.time()
            self._frame_seq = 1
            self._status = "connected"
            self._error_message = None

            self._stop_event.clear()
            self._reader_thread = threading.Thread(target=self._reader_loop, name="CameraReader", daemon=True)
            self._reader_thread.start()

            logger.info(
                "Camera connected: %s (%dx%d @ %.1f FPS)",
                self._masked_label,
                self._actual_width,
                self._actual_height,
                self._actual_fps,
            )
            return self.get_status()

    def _reader_loop(self) -> None:
        consecutive_failures = 0
        while not self._stop_event.is_set():
            with self._lock:
                cap = self._cap
            if cap is None or not cap.isOpened():
                break

            ret, frame = cap.read()
            if ret and frame is not None:
                consecutive_failures = 0
                with self._lock:
                    self._latest_frame = frame
                    self._frame_timestamp = time.time()
                    self._frame_seq += 1
            else:
                consecutive_failures += 1
                if consecutive_failures >= self.MAX_CONSECUTIVE_FAILURES:
                    with self._lock:
                        self._status = "error"
                        self._error_message = (
                            f"Camera stream interrupted ({self._masked_label}). "
                            "Device may have disconnected. Use Reconnect to recover."
                        )
                        if self._cap is not None:
                            self._cap.release()
                            self._cap = None
                    logger.error("Camera disconnected after %d failed reads: %s", consecutive_failures, self._masked_label)
                    break
                time.sleep(0.03)

            # Yield slightly to avoid spinning CPU unnecessarily when FPS is capped
            time.sleep(0.002)

    def reconnect(self) -> Dict[str, Any]:
        """Reconnect using the last configured camera source and settings."""
        with self._lock:
            if self._camera_type is None:
                raise CameraError("No previous camera configuration available to reconnect.")
            cam_type = self._camera_type
            dev_idx = self._device_index
            rtsp_raw = self._rtsp_url_raw
            w = self._requested_width
            h = self._requested_height
            fps = self._requested_fps
        return self.connect(
            camera_type=cam_type,
            device_index=dev_idx,
            rtsp_url=rtsp_raw,
            width=w,
            height=h,
            fps=fps,
        )

    def disconnect(self, force: bool = False) -> Dict[str, Any]:
        """Disconnect the active camera."""
        with self._lock:
            if self._processing_session_id is not None and not force:
                raise CameraLockedError(
                    f"Cannot disconnect while processing session {self._processing_session_id} is active."
                )
            self._disconnect_unlocked(clear_config=False)
            return self.get_status()

    def _disconnect_unlocked(self, clear_config: bool = False) -> None:
        self._stop_event.set()
        cap = self._cap
        self._cap = None
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        thread = self._reader_thread
        self._reader_thread = None
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=1.5)
        self._latest_frame = None
        self._status = "disconnected"
        self._error_message = None
        if clear_config:
            self._camera_type = None
            self._device_index = None
            self._rtsp_url_raw = None
            self._masked_label = None

    def acquire_processing_lock(self, session_id: str) -> None:
        """Prevent multiple processing sessions from accessing the camera simultaneously."""
        with self._lock:
            if self._status != "connected" or self._cap is None:
                raise CameraError("No connected camera available. Connect a camera first.")
            if self._processing_session_id is not None and self._processing_session_id != session_id:
                raise CameraLockedError(
                    f"Camera is already in use by session {self._processing_session_id}."
                )
            self._processing_session_id = session_id

    def release_processing_lock(self, session_id: str) -> None:
        with self._lock:
            if self._processing_session_id == session_id:
                self._processing_session_id = None

    def get_latest_frame(self) -> Optional[tuple[np.ndarray, int, float]]:
        """Return a copy of the latest frame, its sequence number, and timestamp."""
        with self._lock:
            if self._status != "connected" or self._latest_frame is None:
                return None
            return self._latest_frame.copy(), self._frame_seq, self._frame_timestamp

    def get_preview_jpeg(self, quality: int = 80) -> Optional[bytes]:
        """Encode the latest frame as JPEG bytes for preview streaming."""
        latest = self.get_latest_frame()
        if latest is None:
            return None
        frame, _, _ = latest
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if not ok:
            return None
        return buf.tobytes()

    def is_connected(self) -> bool:
        with self._lock:
            return self._status == "connected" and self._cap is not None

    def get_status(self) -> Dict[str, Any]:
        """Return sanitized camera status (never includes raw RTSP credentials)."""
        with self._lock:
            return {
                "status": self._status,
                "connected": self._status == "connected",
                "camera_type": self._camera_type,
                "device_index": self._device_index,
                "rtsp_url_masked": mask_rtsp_url(self._rtsp_url_raw) if self._rtsp_url_raw else None,
                "label": self._masked_label,
                "resolution": {
                    "width": self._actual_width or self._requested_width,
                    "height": self._actual_height or self._requested_height,
                },
                "requested_resolution": {
                    "width": self._requested_width,
                    "height": self._requested_height,
                },
                "fps": self._actual_fps or self._requested_fps,
                "locked_by_session": self._processing_session_id,
                "can_reconnect": self._camera_type is not None,
                "error_message": self._error_message,
            }
