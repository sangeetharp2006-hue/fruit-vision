from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

import cv2
import numpy as np

# High-contrast BGR colors per fruit category
CATEGORY_COLORS_BGR: Dict[str, Tuple[int, int, int]] = {
    "apple": (68, 68, 239),     # Red
    "orange": (22, 145, 249),   # Orange
    "banana": (35, 210, 250),   # Golden Yellow
    "mango": (30, 180, 255),    # Amber Gold
    "grapes": (215, 72, 168),   # Purple
}
DEFAULT_FRUIT_COLOR_BGR: Tuple[int, int, int] = (212, 182, 6)  # Cyan/Teal


def get_category_color(category: str) -> Tuple[int, int, int]:
    return CATEGORY_COLORS_BGR.get(category.lower().strip(), DEFAULT_FRUIT_COLOR_BGR)


class FruitSegmenter:
    """Processes YOLO instance segmentation masks and renders mask/box/label overlays."""

    @staticmethod
    def compute_mask_area(polygon: Optional[np.ndarray]) -> int:
        if polygon is None or len(polygon) < 3:
            return 0
        return int(round(cv2.contourArea(polygon.astype(np.int32))))

    @staticmethod
    def attach_mask_metrics(tracked_objects: List[dict]) -> List[dict]:
        for obj in tracked_objects:
            poly = obj.get("mask_polygon")
            obj["mask_area_px"] = FruitSegmenter.compute_mask_area(poly)
        return tracked_objects

    def render_overlays(
        self,
        frame: np.ndarray,
        tracked_objects: List[dict],
        counted_ids: Set[int],
    ) -> np.ndarray:
        """Draw instance segmentation masks (ROI-blended for speed), contours, boxes, IDs, and labels."""
        if not tracked_objects:
            return frame

        fh, fw = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.50

        for obj in tracked_objects:
            tid = int(obj["track_id"])
            category = str(obj["category"])
            conf = float(obj["confidence"])
            x1, y1, x2, y2 = [int(v) for v in obj["bbox"]]
            cx, cy = [int(round(v)) for v in obj["centroid"]]
            poly = obj.get("mask_polygon")
            is_counted = tid in counted_ids

            base_color = get_category_color(category)
            box_color = (85, 220, 85) if is_counted else base_color

            # Fast ROI-local translucent segmentation mask fill
            if poly is not None and len(poly) >= 3:
                poly_i32 = poly.astype(np.int32)
                rx1 = max(0, min(x1, int(poly_i32[:, 0].min())))
                ry1 = max(0, min(y1, int(poly_i32[:, 1].min())))
                rx2 = min(fw, max(x2, int(poly_i32[:, 0].max()) + 1))
                ry2 = min(fh, max(y2, int(poly_i32[:, 1].max()) + 1))
                if rx2 > rx1 and ry2 > ry1:
                    roi = frame[ry1:ry2, rx1:rx2]
                    roi_mask = roi.copy()
                    shifted_poly = poly_i32 - np.array([rx1, ry1], dtype=np.int32)
                    cv2.fillPoly(roi_mask, [shifted_poly], base_color)
                    cv2.addWeighted(roi_mask, 0.35, roi, 0.65, 0, roi)
                cv2.polylines(frame, [poly_i32], isClosed=True, color=box_color, thickness=2)

            # Bounding box & centroid
            cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
            cv2.circle(frame, (cx, cy), 3, (255, 255, 255), -1)

            # Label banner: "#12 Apple 94%" or "#12 Apple 94% [COUNTED]"
            conf_pct = int(round(conf * 100))
            status_suffix = " [COUNTED]" if is_counted else ""
            label_text = f"#{tid} {category.title()} {conf_pct}%{status_suffix}"

            (tw, th), _ = cv2.getTextSize(label_text, font, font_scale, 1)
            label_y = max(th + 8, y1)
            bg_x2 = min(fw - 1, x1 + tw + 10)
            cv2.rectangle(frame, (x1, label_y - th - 8), (bg_x2, label_y + 2), box_color, -1)
            cv2.putText(
                frame,
                label_text,
                (x1 + 5, label_y - 4),
                font,
                font_scale,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        return frame
