from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Literal, Tuple

import cv2
import numpy as np

Orientation = Literal["vertical", "horizontal"]
CrossingDirection = Literal["left_to_right", "right_to_left", "top_to_bottom", "bottom_to_top", "any"]
CountingMode = Literal["all_detected", "boundary_crossing"]


@dataclass
class BoundaryConfig:
    orientation: Orientation = "vertical"
    position: float = 0.60  # Normalized 0.10 - 0.90
    direction: CrossingDirection = "any"
    counting_mode: CountingMode = "all_detected"

    def clamped(self) -> "BoundaryConfig":
        pos = max(0.10, min(0.90, float(self.position)))
        orient: Orientation = "horizontal" if self.orientation == "horizontal" else "vertical"
        valid_dirs = {
            "vertical": {"left_to_right", "right_to_left", "any"},
            "horizontal": {"top_to_bottom", "bottom_to_top", "any"},
        }
        direction = self.direction
        if direction not in valid_dirs[orient]:
            direction = "any"
        mode: CountingMode = "boundary_crossing" if self.counting_mode == "boundary_crossing" else "all_detected"
        return BoundaryConfig(orientation=orient, position=round(pos, 3), direction=direction, counting_mode=mode)


class BoundaryDetector:
    """Detects when tracked fruits cross a configurable virtual boundary line or appear in frame."""

    def __init__(self, config: BoundaryConfig | None = None) -> None:
        self.config = (config or BoundaryConfig()).clamped()
        self._prev_centroids: Dict[int, Tuple[float, float]] = {}
        self._last_seen_frame: Dict[int, int] = {}
        self._emitted_all_mode: set[int] = set()
        self._flash_frames_remaining: int = 0

    def update_config(
        self,
        orientation: str | None = None,
        position: float | None = None,
        direction: str | None = None,
        counting_mode: str | None = None,
    ) -> BoundaryConfig:
        new_cfg = BoundaryConfig(
            orientation=orientation if orientation is not None else self.config.orientation,  # type: ignore[arg-type]
            position=position if position is not None else self.config.position,
            direction=direction if direction is not None else self.config.direction,  # type: ignore[arg-type]
            counting_mode=counting_mode if counting_mode is not None else self.config.counting_mode,  # type: ignore[arg-type]
        ).clamped()
        self.config = new_cfg
        return self.config

    def reset(self) -> None:
        self._prev_centroids.clear()
        self._last_seen_frame.clear()
        self._emitted_all_mode.clear()
        self._flash_frames_remaining = 0

    def get_line_coord(self, frame_width: int, frame_height: int) -> int:
        if self.config.orientation == "vertical":
            return int(round(frame_width * self.config.position))
        return int(round(frame_height * self.config.position))

    def get_region_for_point(self, cx: float, cy: float, frame_width: int, frame_height: int) -> str:
        """Return 'detection' (before boundary) or 'counting' (after boundary)."""
        line = self.get_line_coord(frame_width, frame_height)
        if self.config.orientation == "vertical":
            if self.config.direction == "right_to_left":
                return "counting" if cx <= line else "detection"
            return "counting" if cx >= line else "detection"
        else:
            if self.config.direction == "bottom_to_top":
                return "counting" if cy <= line else "detection"
            return "counting" if cy >= line else "detection"

    def evaluate_tracks(
        self,
        tracked_objects: List[dict],
        frame_width: int,
        frame_height: int,
        frame_number: int,
    ) -> Tuple[List[dict], List[dict]]:
        """
        Evaluate tracked fruits against the virtual boundary.

        Returns:
            (updated_tracks, newly_crossed_tracks)
        """
        line = self.get_line_coord(frame_width, frame_height)
        newly_crossed: List[dict] = []

        for obj in tracked_objects:
            tid = int(obj["track_id"])
            cx, cy = obj["centroid"]
            region = self.get_region_for_point(cx, cy, frame_width, frame_height)
            obj["region"] = region

            crossed = False
            if self.config.counting_mode == "all_detected":
                if tid not in self._emitted_all_mode:
                    crossed = True
                    self._emitted_all_mode.add(tid)
            else:
                prev = self._prev_centroids.get(tid)
                if prev is not None:
                    px, py = prev
                    if self.config.orientation == "vertical":
                        if self.config.direction == "left_to_right":
                            crossed = px < line <= cx
                        elif self.config.direction == "right_to_left":
                            crossed = px > line >= cx
                        else:
                            crossed = (px < line <= cx) or (px > line >= cx)
                    else:
                        if self.config.direction == "top_to_bottom":
                            crossed = py < line <= cy
                        elif self.config.direction == "bottom_to_top":
                            crossed = py > line >= cy
                        else:
                            crossed = (py < line <= cy) or (py > line >= cy)

            obj["just_crossed"] = crossed
            if crossed:
                newly_crossed.append(obj)
                self._flash_frames_remaining = 8

            self._prev_centroids[tid] = (cx, cy)
            self._last_seen_frame[tid] = frame_number

        # Prune stale tracks not seen in the last 120 frames
        stale = [tid for tid, last_f in self._last_seen_frame.items() if frame_number - last_f > 120]
        for tid in stale:
            self._last_seen_frame.pop(tid, None)
            self._prev_centroids.pop(tid, None)

        return tracked_objects, newly_crossed

    def draw_overlay(self, frame: np.ndarray) -> np.ndarray:
        """Render distinct visual indicators for Detection Region, Counting Region, and Virtual Boundary Line."""
        h, w = frame.shape[:2]
        line = self.get_line_coord(w, h)

        detection_color = (220, 130, 35)  # Blue/cyan indicator
        counting_color = (55, 175, 65)    # Emerald green indicator

        if self.config.orientation == "vertical":
            if self.config.direction == "right_to_left":
                det_label_pos = (min(w - 165, line + 12), 26)
                cnt_label_pos = (12, 26)
                cv2.rectangle(frame, (line + 2, 0), (w - 1, 5), detection_color, -1)
                cv2.rectangle(frame, (0, 0), (max(0, line - 2), 5), counting_color, -1)
            else:
                det_label_pos = (12, 26)
                cnt_label_pos = (min(w - 165, line + 12), 26)
                cv2.rectangle(frame, (0, 0), (max(0, line - 2), 5), detection_color, -1)
                cv2.rectangle(frame, (line + 2, 0), (w - 1, 5), counting_color, -1)
        else:
            if self.config.direction == "bottom_to_top":
                det_label_pos = (12, min(h - 14, line + 24))
                cnt_label_pos = (12, 26)
                cv2.rectangle(frame, (0, line + 2), (5, h - 1), detection_color, -1)
                cv2.rectangle(frame, (0, 0), (5, max(0, line - 2)), counting_color, -1)
            else:
                det_label_pos = (12, 26)
                cnt_label_pos = (12, min(h - 14, line + 24))
                cv2.rectangle(frame, (0, 0), (5, max(0, line - 2)), detection_color, -1)
                cv2.rectangle(frame, (0, line + 2), (5, h - 1), counting_color, -1)

        # Draw zone headers
        self._draw_zone_pill(frame, "DETECTION ZONE", det_label_pos, (210, 110, 30))
        self._draw_zone_pill(frame, "COUNTING ZONE", cnt_label_pos, (45, 155, 55))

        # Draw boundary line (flashes bright green when crossed)
        if self._flash_frames_remaining > 0:
            line_color = (70, 255, 120)
            thickness = 4
            self._flash_frames_remaining -= 1
        else:
            line_color = (0, 215, 255)
            thickness = 3

        if self.config.orientation == "vertical":
            cv2.line(frame, (line, 0), (line, h), line_color, thickness)
            self._draw_flow_arrows_vertical(frame, line, h, line_color)
            pct = int(round(self.config.position * 100))
            self._draw_zone_pill(frame, f"LINE {pct}%", (max(8, line - 42), h - 14), (0, 140, 200))
        else:
            cv2.line(frame, (0, line), (w, line), line_color, thickness)
            self._draw_flow_arrows_horizontal(frame, line, w, line_color)
            pct = int(round(self.config.position * 100))
            self._draw_zone_pill(frame, f"LINE {pct}%", (w - 110, max(24, line - 10)), (0, 140, 200))

        return frame

    @staticmethod
    def _draw_zone_pill(frame: np.ndarray, text: str, pos: Tuple[int, int], bg_color: Tuple[int, int, int]) -> None:
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.52
        thickness = 1
        (tw, th), _ = cv2.getTextSize(text, font, scale, thickness)
        x, y = pos
        x = max(6, min(x, frame.shape[1] - tw - 16))
        y = max(th + 10, min(y, frame.shape[0] - 8))
        cv2.rectangle(frame, (x - 6, y - th - 6), (x + tw + 8, y + 6), bg_color, -1)
        cv2.putText(frame, text, (x, y), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)

    def _draw_flow_arrows_vertical(self, frame: np.ndarray, line_x: int, h: int, color: Tuple[int, int, int]) -> None:
        step = max(80, h // 4)
        for y in range(step // 2, h - 30, step):
            if self.config.direction == "right_to_left":
                cv2.arrowedLine(frame, (line_x + 18, y), (line_x - 18, y), color, 2, tipLength=0.35)
            elif self.config.direction == "left_to_right":
                cv2.arrowedLine(frame, (line_x - 18, y), (line_x + 18, y), color, 2, tipLength=0.35)
            else:
                cv2.arrowedLine(frame, (line_x - 18, y), (line_x + 18, y), color, 2, tipLength=0.3)

    def _draw_flow_arrows_horizontal(self, frame: np.ndarray, line_y: int, w: int, color: Tuple[int, int, int]) -> None:
        step = max(100, w // 4)
        for x in range(step // 2, w - 30, step):
            if self.config.direction == "bottom_to_top":
                cv2.arrowedLine(frame, (x, line_y + 18), (x, line_y - 18), color, 2, tipLength=0.35)
            elif self.config.direction == "top_to_bottom":
                cv2.arrowedLine(frame, (x, line_y - 18), (x, line_y + 18), color, 2, tipLength=0.35)
            else:
                cv2.arrowedLine(frame, (x, line_y - 18), (x, line_y + 18), color, 2, tipLength=0.3)
