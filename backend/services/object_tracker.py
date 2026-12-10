from __future__ import annotations

from types import SimpleNamespace
from typing import Any, List, Optional

import numpy as np

from services.fruit_detector import DetectionBatch


class _BoxSliceAdapter:
    """Minimal Ultralytics-Boxes-compatible wrapper so BYTETracker works on any DetectionBatch."""

    def __init__(self, xyxy: np.ndarray, conf: np.ndarray, cls: np.ndarray) -> None:
        self.xyxy = np.asarray(xyxy, dtype=np.float32).reshape(-1, 4)
        self.conf = np.asarray(conf, dtype=np.float32).reshape(-1)
        self.cls = np.asarray(cls, dtype=np.float32).reshape(-1)

        if len(self.xyxy) > 0:
            w = self.xyxy[:, 2] - self.xyxy[:, 0]
            h = self.xyxy[:, 3] - self.xyxy[:, 1]
            cx = self.xyxy[:, 0] + 0.5 * w
            cy = self.xyxy[:, 1] + 0.5 * h
            self.xywh = np.stack([cx, cy, w, h], axis=1).astype(np.float32)
        else:
            self.xywh = np.empty((0, 4), dtype=np.float32)

    def __len__(self) -> int:
        return len(self.xyxy)

    def __getitem__(self, item: Any) -> "_BoxSliceAdapter":
        return _BoxSliceAdapter(self.xyxy[item], self.conf[item], self.cls[item])


def _default_bytetrack_args() -> SimpleNamespace:
    return SimpleNamespace(
        tracker_type="bytetrack",
        track_high_thresh=0.18,
        track_low_thresh=0.05,
        new_track_thresh=0.18,
        track_buffer=45,
        match_thresh=0.85,
        fuse_score=False,
    )


class ObjectTracker:
    """Multi-object fruit tracker powered by ByteTrack."""

    def __init__(self, frame_rate: int = 30) -> None:
        self.frame_rate = max(1, int(frame_rate))
        self._tracker: Any = None
        self._init_tracker()

    def _init_tracker(self) -> None:
        from ultralytics.trackers.byte_tracker import BYTETracker

        self._tracker = BYTETracker(_default_bytetrack_args())

    def reset(self, frame_rate: Optional[int] = None) -> None:
        if frame_rate is not None:
            self.frame_rate = max(1, int(frame_rate))
        self._init_tracker()

    def update(self, detections: DetectionBatch, frame: np.ndarray) -> List[dict]:
        """
        Update ByteTrack state with current frame detections.

        Returns list of tracked fruit dicts containing:
        track_id, bbox, centroid, category, confidence, mask_polygon
        """
        if self._tracker is None:
            self._init_tracker()

        n_det = len(detections.boxes_xyxy)
        adapter = _BoxSliceAdapter(detections.boxes_xyxy, detections.confidences, detections.class_ids)
        tracks_out = self._tracker.update(adapter, frame)

        if tracks_out is None or len(tracks_out) == 0:
            return []

        tracked_objects: List[dict] = []
        for row in tracks_out:
            # ByteTrack output row: [x1, y1, x2, y2, track_id, score, cls, det_idx]
            x1, y1, x2, y2 = float(row[0]), float(row[1]), float(row[2]), float(row[3])
            track_id = int(row[4])
            score = float(row[5]) if len(row) > 5 else 0.0
            det_idx = int(row[7]) if len(row) > 7 else -1

            if 0 <= det_idx < n_det:
                category = detections.labels[det_idx]
                mask_poly = detections.masks_xy[det_idx] if det_idx < len(detections.masks_xy) else None
                conf = float(detections.confidences[det_idx])
            else:
                category = "fruit"
                mask_poly = None
                conf = score

            cx = 0.5 * (x1 + x2)
            cy = 0.5 * (y1 + y2)

            tracked_objects.append(
                {
                    "track_id": track_id,
                    "bbox": (int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2))),
                    "centroid": (cx, cy),
                    "category": category,
                    "confidence": conf,
                    "mask_polygon": mask_poly,
                    "mask_area_px": 0,
                }
            )

        return tracked_objects
