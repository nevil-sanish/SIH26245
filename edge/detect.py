"""RF-DETR (Apache-2.0) ONNX wrapper on ONNX Runtime CPU → `sv.Detections`.

Two models (both produced by models/finetune_heads_kaggle.py (or the Colab notebook), fetched by models/download.py):
  rfdetr_nano_coco.onnx  person (COCO class 1)        door cameras, workshops
  rfdetr_nano_head.onnx  head (fine-tuned SCUT-HEAD)  seated classrooms / labs
Optional SAHI-style tiling (supervision.InferenceSlicer) for small back-row heads on room cameras, optional
horizontal-flip TTA, configurable NMS (off for single-pass RF-DETR) and a linear count calibration.

Fail loudly (PROMPT §5.3): a missing model raises ModuleUnavailable; the caller reports
"module unavailable" and never silently substitutes another model.
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import supervision as sv

MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


class ModuleUnavailable(RuntimeError):
    pass


class Detector:
    def __init__(self, model_path: str, class_ids: list[int], threshold: float = 0.4,
                 tile: int | None = None, threads: int | None = None, nms_iou: float | None = 0.6,
                 flip: bool = False, count_calib: list[float] | None = None):
        if not Path(model_path).exists():
            raise ModuleUnavailable(f"model missing: {model_path} — run `make setup`")
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads or os.cpu_count() or 1   # more threads than cores only adds contention
        # Edge default is CPU. SAKSHI_GPU=1 (batch evaluation only) uses CUDA when available: same graph, same outputs.
        prov = ["CPUExecutionProvider"]
        if os.environ.get("SAKSHI_GPU") == "1" and "CUDAExecutionProvider" in ort.get_available_providers():
            prov = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        self.sess = ort.InferenceSession(model_path, so, providers=prov)
        self.provider = self.sess.get_providers()[0]
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        self.h, self.w = int(inp.shape[2]), int(inp.shape[3])
        self.class_ids = np.asarray(class_ids)
        self.threshold = threshold
        # RF-DETR is set-based: one pass needs no NMS, and class-agnostic NMS deletes true heads in dense back rows.
        # nms_iou=None turns it off; tiles always need duplicate removal in their overlaps (0.8 when NMS is off).
        self.nms_iou, self.flip = nms_iou, flip
        self.slicer = sv.InferenceSlicer(callback=self._infer, slice_wh=tile, overlap_wh=tile // 5,
                                         iou_threshold=nms_iou or 0.8) if tile else None
        # Linear count correction [a, b] fitted on SCUT-HEAD Part A valid (scripts/eval_head_onnx.py), room counts only.
        self.count_calib = count_calib

    def _infer(self, bgr: np.ndarray) -> sv.Detections:
        H, W = bgr.shape[:2]
        x = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), (self.w, self.h)).astype(np.float32) / 255
        x = ((x - MEAN) / STD).transpose(2, 0, 1)[None]
        outs = self.sess.run(None, {self.input_name: x})
        boxes = next(o for o in outs if o.shape[-1] == 4)[0]          # (Q, 4) cx, cy, w, h normalised
        logits = next(o for o in outs if o.shape[-1] != 4)[0]         # (Q, C)
        probs = 1 / (1 + np.exp(-logits[:, self.class_ids]))
        conf = probs.max(1)
        keep = conf >= self.threshold
        cx, cy, bw, bh = boxes[keep].T
        xyxy = np.stack([(cx - bw / 2) * W, (cy - bh / 2) * H, (cx + bw / 2) * W, (cy + bh / 2) * H], 1)
        return sv.Detections(xyxy=xyxy.astype(np.float32), confidence=conf[keep].astype(np.float32),
                             class_id=self.class_ids[probs[keep].argmax(1)] if keep.any() else np.zeros(0, int))

    def _pass(self, bgr: np.ndarray) -> sv.Detections:
        return self.slicer(bgr) if self.slicer else self._infer(bgr)

    def __call__(self, bgr: np.ndarray) -> sv.Detections:
        d = self._pass(bgr)
        if self.flip:   # horizontal-flip test-time augmentation: union of both views, duplicates merged by NMS
            W = bgr.shape[1]
            f = self._pass(bgr[:, ::-1].copy())
            if len(f):
                f.xyxy = np.stack([W - f.xyxy[:, 2], f.xyxy[:, 1], W - f.xyxy[:, 0], f.xyxy[:, 3]], 1).astype(np.float32)
            d = sv.Detections.merge([d, f]).with_nms(threshold=self.nms_iou or 0.6)
        elif self.nms_iou and not self.slicer:
            d = d.with_nms(threshold=self.nms_iou)
        return d

    def calibrated(self, n: int) -> int:
        a, b = self.count_calib
        return max(0, int(round(a * n + b)))
