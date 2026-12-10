from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Set

from config import PRIMARY_FRUIT_CATEGORIES


class FruitCounter:
    """Counts each uniquely tracked fruit exactly once when it crosses the virtual boundary."""

    def __init__(self) -> None:
        self._counted_track_ids: Set[int] = set()
        self._detected_tracks: Dict[int, str] = {}
        self._counts_by_category: Dict[str, int] = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES}
        self._other_category_counts: Dict[str, int] = {}
        self._events: Deque[Dict[str, Any]] = deque(maxlen=150)

    def reset(self) -> None:
        self._counted_track_ids.clear()
        self._detected_tracks.clear()
        self._counts_by_category = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES}
        self._other_category_counts.clear()
        self._events.clear()

    def register_active_tracks(self, tracked_objects: List[dict]) -> None:
        """Record unique track IDs and their fruit categories detected on the conveyor (does not increment count)."""
        for obj in tracked_objects:
            tid = int(obj["track_id"])
            category = str(obj["category"]).lower().strip()
            self._detected_tracks[tid] = category

    def process_crossings(
        self,
        newly_crossed: List[dict],
        frame_number: int,
    ) -> List[Dict[str, Any]]:
        """
        Count each newly crossed tracked fruit exactly once.

        Returns list of counting event dicts created in this frame.
        """
        new_events: List[Dict[str, Any]] = []
        now = datetime.now(timezone.utc)

        for obj in newly_crossed:
            tid = int(obj["track_id"])
            if tid in self._counted_track_ids:
                # Duplicate protection: already counted!
                continue

            self._counted_track_ids.add(tid)
            category = str(obj["category"]).lower().strip()
            confidence = float(obj["confidence"])

            if category in self._counts_by_category:
                self._counts_by_category[category] += 1
            else:
                self._other_category_counts[category] = self._other_category_counts.get(category, 0) + 1

            event = {
                "track_id": tid,
                "category": category,
                "confidence": round(confidence, 4),
                "frame_number": frame_number,
                "timestamp": now.isoformat(),
                "ts_obj": now,
            }
            self._events.appendleft(event)
            new_events.append(event)

        return new_events

    def is_counted(self, track_id: int) -> bool:
        return int(track_id) in self._counted_track_ids

    def get_summary(self) -> Dict[str, Any]:
        other_total = sum(self._other_category_counts.values())
        all_counts: Dict[str, int] = {**self._counts_by_category}
        for k, v in self._other_category_counts.items():
            all_counts[k] = v

        # Compute unique detected counts per category
        detected_primary: Dict[str, int] = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES}
        detected_other = 0
        detected_all: Dict[str, int] = {cat: 0 for cat in PRIMARY_FRUIT_CATEGORIES}
        for cat in self._detected_tracks.values():
            if cat in detected_primary:
                detected_primary[cat] += 1
                detected_all[cat] += 1
            else:
                detected_other += 1
                detected_all[cat] = detected_all.get(cat, 0) + 1

        total_counted = len(self._counted_track_ids)
        active_categories = sum(
            1 for cat in set(list(all_counts.keys()) + list(detected_all.keys()))
            if all_counts.get(cat, 0) > 0 or detected_all.get(cat, 0) > 0
        )

        category_stats = [
            {
                "key": cat,
                "category": cat.title(),
                "detected": detected_primary.get(cat, 0),
                "counted": int(self._counts_by_category.get(cat, 0)),
            }
            for cat in PRIMARY_FRUIT_CATEGORIES
        ]
        if detected_other > 0 or other_total > 0:
            category_stats.append(
                {
                    "key": "other",
                    "category": "Other Fruits",
                    "detected": detected_other,
                    "counted": other_total,
                }
            )

        return {
            "total_detected": len(self._detected_tracks),
            "total_counted": total_counted,
            "total_categories": active_categories,
            "primary_counts": {
                **self._counts_by_category,
                "other": other_total,
            },
            "detected_counts": {
                **detected_primary,
                "other": detected_other,
            },
            "category_stats": category_stats,
            "all_counts": all_counts,
            "other_breakdown": dict(self._other_category_counts),
            "recent_events": [
                {
                    "track_id": ev["track_id"],
                    "category": ev["category"],
                    "confidence": ev["confidence"],
                    "frame_number": ev["frame_number"],
                    "timestamp": ev["timestamp"],
                }
                for ev in list(self._events)[:30]
            ],
        }
