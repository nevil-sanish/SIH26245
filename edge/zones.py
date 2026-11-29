"""Camera YAML → supervision zones. One camera owns each zone (no multi-camera double counting).

YAML keys (see edge/cameras/*.yaml and PROMPT §8.1): camera_id, centre_id, role (door|room|workshop),
source, door_line, entry_direction, room_polygon, trainer_zone, assets[], timestamp_roi,
timestamp_format, detect{model, class_ids, threshold, tile}, sample_fps, integrity{...}.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import supervision as sv
import yaml


@dataclass
class CameraConfig:
    camera_id: str
    centre_id: str
    role: str
    source: str
    detect: dict
    door_line: list | None = None
    entry_direction: str = "in_is_left_to_right"
    door_min_frames: int = 1             # frames a track must stay on the new side before a crossing counts
    track_buffer_s: float = 2.0          # ByteTrack lost-track buffer (s): survives brief occlusion in the doorway
    room_polygon: list | None = None
    trainer_zone: list | None = None
    assets: list = field(default_factory=list)
    timestamp_roi: list | None = None
    timestamp_format: str = "%d-%m-%Y %H:%M:%S"
    sample_fps: float | None = None
    start_time: str | None = None        # file sources: wall-clock time of the first frame
    integrity: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str) -> "CameraConfig":
        d = yaml.safe_load(open(path))
        return cls(**d)


# Fields that change what the camera measures. Their hash rides in every packet (`cfg`), so the cloud can tell when
# the geometry or detector behind the numbers changed (a moved door line defeats H1).
MEASURING_FIELDS = ("role", "door_line", "entry_direction", "door_min_frames", "track_buffer_s", "room_polygon", "trainer_zone",
                    "assets", "timestamp_roi", "timestamp_format", "detect", "sample_fps", "integrity")
_FIELD_TYPES = {"role": str, "door_line": list, "entry_direction": str, "door_min_frames": int,
                "track_buffer_s": (int, float), "room_polygon": list,
                "trainer_zone": list, "assets": list, "timestamp_roi": list, "timestamp_format": str, "detect": dict,
                "sample_fps": (int, float), "integrity": dict}


def config_hash(cfg: dict) -> str:
    import hashlib
    import json
    body = {k: cfg.get(k) for k in MEASURING_FIELDS if cfg.get(k) not in (None, [], {})}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:8]


def validate_config(cfg: dict) -> list[str]:
    """Schema check for a calibration submitted through the API. Returns a list of problems (empty = valid)."""
    errs = [f"unknown field {k}" for k in cfg if k not in _FIELD_TYPES and k not in ("camera_id", "centre_id", "source", "start_time")]
    for k, t in _FIELD_TYPES.items():
        if cfg.get(k) is not None and not isinstance(cfg[k], t):
            errs.append(f"{k} must be {t}")
    pt = lambda p: isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) and v >= 0 for v in p)
    if isinstance(cfg.get("door_line"), list) and not (len(cfg["door_line"]) == 2 and all(map(pt, cfg["door_line"]))):
        errs.append("door_line must be two [x, y] points")
    for k in ("room_polygon", "trainer_zone"):
        if isinstance(cfg.get(k), list) and not (len(cfg[k]) >= 3 and all(map(pt, cfg[k]))):
            errs.append(f"{k} must be ≥ 3 [x, y] points")
    if cfg.get("role") not in (None, "door", "room", "workshop"):
        errs.append("role must be door | room | workshop")
    if cfg.get("entry_direction") not in (None, "in_is_left_to_right", "in_is_right_to_left"):
        errs.append("entry_direction must be in_is_left_to_right | in_is_right_to_left")
    return errs


class Zones:
    def __init__(self, cfg: CameraConfig):
        self.cfg = cfg
        self.line = None
        if cfg.door_line:
            (x1, y1), (x2, y2) = cfg.door_line
            # Bottom-centre anchor = feet: the point that actually crosses a doorway. door_min_frames > 1 is
            # hysteresis: someone who steps over the line and turns back is not counted as in + out.
            self.line = sv.LineZone(start=sv.Point(x1, y1), end=sv.Point(x2, y2),
                                    triggering_anchors=[sv.Position.BOTTOM_CENTER],
                                    minimum_crossing_threshold=cfg.door_min_frames)
        poly = lambda p: sv.PolygonZone(polygon=np.asarray(p, np.int32), triggering_anchors=[sv.Position.CENTER])
        self.room = poly(cfg.room_polygon) if cfg.room_polygon else None
        self.trainer = poly(cfg.trainer_zone) if cfg.trainer_zone else None
        self.assets = {a["asset_id"]: (poly(a["zone"]), a) for a in cfg.assets}
        # supervision counts "in" when crossing from the line's left to right (start→end view);
        # flip if this doorway's inside is the other side.
        self.flip = cfg.entry_direction == "in_is_right_to_left"

    def crossings(self, det: sv.Detections) -> tuple[int, int]:
        if self.line is None or det.tracker_id is None or len(det) == 0:
            return 0, 0
        cin, cout = self.line.trigger(det)
        i, o = int(cin.sum()), int(cout.sum())
        return (o, i) if self.flip else (i, o)

    def occupancy(self, det: sv.Detections) -> tuple[int, int]:
        """(people in room polygon excluding trainer zone, people in trainer zone)."""
        if len(det) == 0:
            return 0, 0
        in_room = self.room.trigger(det) if self.room else np.ones(len(det), bool)
        in_tr = self.trainer.trigger(det) if self.trainer else np.zeros(len(det), bool)
        return int((in_room & ~in_tr).sum()), int(in_tr.sum())
