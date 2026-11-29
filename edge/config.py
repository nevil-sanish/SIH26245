"""Camera-config hash and schema check. No heavy imports: the cloud API uses these too."""
from __future__ import annotations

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
