from __future__ import annotations

from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional

import numpy as np

from config import (
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_IOU_THRESHOLD,
    KNOWN_FRUIT_CLASSES,
    YOLO_IMG_SIZE,
    YOLO_MODEL_PATH,
)

logger = logging.getLogger(__name__)

# Synonym normalization for custom-trained or COCO fruit labels
_LABEL_SYNONYMS = {
    "grape": "grapes",
    "red apple": "apple",
    "green apple": "apple",
    "fuji apple": "apple",
    "navel orange": "orange",
    "mandarin": "orange",
    "tangerine": "orange",
    "cavendish banana": "banana",
    "ripe mango": "mango",
    "alphonso mango": "mango",
}


def normalize_fruit_label(raw_name: str) -> str:
    cleaned = raw_name.strip().lower().replace("_", " ").replace("-", " ")
    if cleaned in _LABEL_SYNONYMS:
        return _LABEL_SYNONYMS[cleaned]
    for fruit in KNOWN_FRUIT_CLASSES:
        if fruit in cleaned:
            return _LABEL_SYNONYMS.get(fruit, fruit)
    return cleaned


@dataclass
class DetectionBatch:
    boxes_xyxy: np.ndarray
    confidences: np.ndarray
    class_ids: np.ndarray
    labels: List[str]
    masks_xy: List[Optional[np.ndarray]] = field(default_factory=list)
    raw_results: Any = None


class FruitDetector:
    """YOLO instance segmentation detector filtered for conveyor-belt fruit categories."""

    def __init__(
        self,
        model_path: str = YOLO_MODEL_PATH,
        conf_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
        iou_threshold: float = DEFAULT_IOU_THRESHOLD,
        imgsz: int = YOLO_IMG_SIZE,
    ) -> None:
        self.model_path = model_path
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.imgsz = imgsz
        self._lock = threading.Lock()
        self._model: Any = None
        self._device: str = "cpu"
        self._is_onnx: bool = str(model_path).lower().endswith(".onnx")
        self._fruit_class_ids: Optional[List[int]] = None
        self._id_to_label: Dict[int, str] = {}
        self._is_custom_fruit_model: bool = False

    def ensure_loaded(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            import torch
            from ultralytics import YOLO

            if not self._is_onnx:
                torch.set_num_threads(min(4, os.cpu_count() or 4))

            self._device = "cuda" if (not self._is_onnx and torch.cuda.is_available()) else "cpu"
            logger.info("Loading YOLO segmentation model '%s' on device '%s'...", self.model_path, self._device)

            # Ultralytics automatically downloads standard weights like yolov8n-seg.pt if absent locally
            model = YOLO(self.model_path, task="segment")
            names: Dict[int, str] = model.names if isinstance(model.names, dict) else dict(enumerate(model.names))

            # Detect whether this is COCO-80 or a custom fruit-trained dataset
            is_coco = len(names) == 80 and names.get(0, "").lower() == "person"
            self._is_custom_fruit_model = not is_coco

            fruit_ids: List[int] = []
            id_to_label: Dict[int, str] = {}
            for cid, raw_name in names.items():
                norm = normalize_fruit_label(str(raw_name))
                if is_coco:
                    if norm in KNOWN_FRUIT_CLASSES:
                        fruit_ids.append(int(cid))
                        id_to_label[int(cid)] = norm
                else:
                    fruit_ids.append(int(cid))
                    id_to_label[int(cid)] = norm

            self._model = model
            self._fruit_class_ids = fruit_ids if fruit_ids else None
            self._id_to_label = id_to_label
            logger.info(
                "YOLO model loaded. Custom=%s, Active fruit classes=%s",
                self._is_custom_fruit_model,
                list(sorted(set(id_to_label.values()))),
            )

    def detect(self, frame: np.ndarray) -> DetectionBatch:
        """Run YOLO instance segmentation inference on a single BGR frame."""
        self.ensure_loaded()
        assert self._model is not None

        results = self._model.predict(
            source=frame,
            imgsz=self.imgsz,
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            classes=self._fruit_class_ids,
            device=self._device,
            retina_masks=False,
            max_det=30,
            verbose=False,
        )
        res = results[0]

        if res.boxes is None or len(res.boxes) == 0:
            return DetectionBatch(
                boxes_xyxy=np.empty((0, 4), dtype=np.float32),
                confidences=np.empty((0,), dtype=np.float32),
                class_ids=np.empty((0,), dtype=np.int32),
                labels=[],
                masks_xy=[],
                raw_results=res,
            )

        boxes_xyxy = res.boxes.xyxy.cpu().numpy().astype(np.float32)
        confidences = res.boxes.conf.cpu().numpy().astype(np.float32)
        class_ids = res.boxes.cls.cpu().numpy().astype(np.int32)
        labels = [self._id_to_label.get(int(cid), "fruit") for cid in class_ids]

        masks_xy: List[Optional[np.ndarray]] = [None] * len(class_ids)
        if res.masks is not None and getattr(res.masks, "xy", None) is not None:
            raw_polys = res.masks.xy
            for i in range(min(len(class_ids), len(raw_polys))):
                poly = raw_polys[i]
                if poly is not None and len(poly) >= 3:
                    masks_xy[i] = np.asarray(poly, dtype=np.int32)

        return DetectionBatch(
            boxes_xyxy=boxes_xyxy,
            confidences=confidences,
            class_ids=class_ids,
            labels=labels,
            masks_xy=masks_xy,
            raw_results=res,
        )

    def update_thresholds(
        self,
        conf_threshold: Optional[float] = None,
        iou_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            if conf_threshold is not None:
                self.conf_threshold = round(max(0.05, min(0.95, float(conf_threshold))), 3)
            if iou_threshold is not None:
                self.iou_threshold = round(max(0.10, min(0.95, float(iou_threshold))), 3)
        return self.get_model_info()

    def get_model_info(self) -> Dict[str, Any]:
        loaded = self._model is not None
        return {
            "model_path": Path(self.model_path).name,
            "loaded": loaded,
            "device": self._device,
            "is_custom_fruit_model": self._is_custom_fruit_model,
            "conf_threshold": self.conf_threshold,
            "iou_threshold": self.iou_threshold,
            "supported_classes": sorted(set(self._id_to_label.values())) if loaded else ["apple", "orange", "banana"],
        }
