from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any, Deque, Dict, List, Optional

from config import PRIMARY_FRUIT_CATEGORIES


class DashboardService:
    """Aggregates real-time detection, segmentation, and counting statistics for the unified dashboard."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._timeline: Deque[Dict[str, Any]] = deque(maxlen=120)
        self._recent_detections: Deque[Dict[str, Any]] = deque(maxlen=40)
        self._last_timeline_sec: int = -1
        self._snapshot: Dict[str, Any] = self._empty_snapshot()

    def _empty_snapshot(self) -> Dict[str, Any]:
        return {
            "session_id": None,
            "input_source": None,  # "camera" | "video" | None
            "input_source_label": "No Active Source",
            "source_detail": None,
            "status": "idle",
            "fps": 0.0,
            "processing_time_sec": 0.0,
            "frames_processed": 0,
            "total_frames": 0,
            "progress_pct": 0.0,
            "boundary": {
                "orientation": "vertical",
                "position": 0.60,
                "direction": "any",
                "counting_mode": "all_detected",
            },
            "summary": {
                "total_detected": 0,
                "total_counted": 0,
                "currently_on_conveyor": 0,
                "total_categories": 0,
            },
            "fruit_counts": {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES} | {"other": 0},
            "category_stats": [
                {"key": cat, "category": cat.title(), "detected": 0, "counted": 0}
                for cat in PRIMARY_FRUIT_CATEGORIES
            ],
            "all_category_counts": {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES},
            "other_breakdown": {},
            "charts": {
                "bar_data": [{"category": c.title(), "key": c, "count": 0} for c in PRIMARY_FRUIT_CATEGORIES]
                + [{"category": "Other", "key": "other", "count": 0}],
                "pie_data": [],
                "timeline": [],
            },
            "active_tracks": [],
            "live_activity": [],
            "recent_detections": [],
            "error_message": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    def reset(
        self,
        session_id: Optional[str] = None,
        input_source: Optional[str] = None,
        source_detail: Optional[str] = None,
        boundary_cfg: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            self._timeline.clear()
            self._recent_detections.clear()
            self._last_timeline_sec = -1
            snap = self._empty_snapshot()
            snap["session_id"] = session_id
            snap["input_source"] = input_source
            snap["input_source_label"] = (
                "Live Camera"
                if input_source == "camera"
                else "Uploaded Video"
                if input_source == "video"
                else "Uploaded Photo"
                if input_source == "photo"
                else "No Active Source"
            )
            snap["source_detail"] = source_detail
            if boundary_cfg:
                snap["boundary"] = boundary_cfg
            self._snapshot = snap
            return self.get_snapshot()

    def update(
        self,
        *,
        session_id: Optional[str],
        input_source: Optional[str],
        source_detail: Optional[str],
        status: str,
        fps: float,
        processing_time_sec: float,
        frames_processed: int,
        total_frames: int,
        boundary_cfg: Dict[str, Any],
        counter_summary: Dict[str, Any],
        active_tracks: List[dict],
        counted_ids: set[int],
        error_message: Optional[str] = None,
        build_full: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            now_iso = datetime.now(timezone.utc).isoformat()
            primary = counter_summary["primary_counts"]
            all_counts = counter_summary["all_counts"]
            other_breakdown = counter_summary["other_breakdown"]
            category_stats = counter_summary.get("category_stats", [])

            # Record timeline point at most once per integer second (or on count change)
            sec_bucket = int(processing_time_sec)
            total_counted = int(counter_summary["total_counted"])
            if sec_bucket != self._last_timeline_sec or (
                self._timeline and self._timeline[-1]["total_counted"] != total_counted
            ):
                label_time = f"{sec_bucket // 60:02d}:{sec_bucket % 60:02d}"
                point = {
                    "time": label_time,
                    "sec": round(processing_time_sec, 1),
                    "total_counted": total_counted,
                    "on_conveyor": len(active_tracks),
                }
                if self._timeline and self._timeline[-1]["sec"] == point["sec"]:
                    self._timeline[-1] = point
                else:
                    self._timeline.append(point)
                self._last_timeline_sec = sec_bucket

            # Maintain recent detection history (latest unique detections observed)
            seen_keys = {(d["track_id"], d["status"]) for d in self._recent_detections}
            for obj in active_tracks:
                tid = int(obj["track_id"])
                is_counted = tid in counted_ids
                det_status = "Counted" if is_counted else "On Conveyor"
                if (tid, det_status) not in seen_keys:
                    self._recent_detections.appendleft(
                        {
                            "track_id": tid,
                            "category": obj["category"],
                            "confidence": round(float(obj["confidence"]), 4),
                            "region": obj.get("region", "detection"),
                            "detection_status": "Tracked" if obj.get("region") == "detection" else "Crossed",
                            "count_status": "Counted" if is_counted else "Pending",
                            "status": det_status,
                            "mask_area_px": int(obj.get("mask_area_px", 0)),
                            "timestamp": now_iso,
                        }
                    )
                    seen_keys.add((tid, det_status))

            progress_pct = (
                round(min(100.0, (frames_processed / total_frames) * 100.0), 1)
                if total_frames > 0
                else 0.0
            )

            if build_full:
                bar_data = [
                    {"category": cat.title(), "key": cat, "count": int(primary.get(cat, 0))}
                    for cat in PRIMARY_FRUIT_CATEGORIES
                ] + [{"category": "Other", "key": "other", "count": int(primary.get("other", 0))}]

                pie_data = [
                    {"name": cat.title(), "key": cat, "value": int(cnt)}
                    for cat, cnt in all_counts.items()
                    if cnt > 0
                ]
                charts_payload = {
                    "bar_data": bar_data,
                    "pie_data": pie_data,
                    "timeline": list(self._timeline),
                }
                active_tracks_public = [
                    {
                        "track_id": int(obj["track_id"]),
                        "category": obj["category"],
                        "confidence": round(float(obj["confidence"]), 4),
                        "region": obj.get("region", "detection"),
                        "counted": int(obj["track_id"]) in counted_ids,
                        "mask_area_px": int(obj.get("mask_area_px", 0)),
                    }
                    for obj in active_tracks
                ]
                recent_det_list = list(self._recent_detections)
            else:
                charts_payload = self._snapshot.get("charts", {"bar_data": [], "pie_data": [], "timeline": []})
                active_tracks_public = self._snapshot.get("active_tracks", [])
                recent_det_list = self._snapshot.get("recent_detections", [])

            self._snapshot = {
                "session_id": session_id,
                "input_source": input_source,
                "input_source_label": (
                    "Live Camera"
                    if input_source == "camera"
                    else "Uploaded Video"
                    if input_source == "video"
                    else "Uploaded Photo"
                    if input_source == "photo"
                    else "No Active Source"
                ),
                "source_detail": source_detail,
                "status": status,
                "fps": round(float(fps), 1),
                "processing_time_sec": round(float(processing_time_sec), 1),
                "frames_processed": int(frames_processed),
                "total_frames": int(total_frames),
                "progress_pct": progress_pct,
                "boundary": boundary_cfg,
                "summary": {
                    "total_detected": int(counter_summary["total_detected"]),
                    "total_counted": total_counted,
                    "currently_on_conveyor": len(active_tracks),
                    "total_categories": int(counter_summary["total_categories"]),
                },
                "fruit_counts": primary,
                "category_stats": category_stats,
                "all_category_counts": all_counts,
                "other_breakdown": other_breakdown,
                "charts": charts_payload,
                "active_tracks": active_tracks_public,
                "live_activity": counter_summary["recent_events"],
                "recent_detections": recent_det_list,
                "error_message": error_message,
                "updated_at": now_iso,
            }
            return self.get_snapshot()

    def update_boundary(self, boundary_cfg: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._snapshot["boundary"] = dict(boundary_cfg)
            return self.get_snapshot()

    def get_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._snapshot)
