"""Head-count MAE of the *deployed* ONNX head model (edge.detect.Detector) on SCUT-HEAD Part A (classroom CCTV).
The fine-tune reports PyTorch metrics; this checks the exported artifact the edge actually runs.

Options compared: tiling (none / 640), NMS IoU (0.6 = old default, 0.8, off), horizontal-flip TTA, score threshold
(0.01 grid) and a linear count calibration. Everything is chosen on the Part A images of the fine-tune's *valid* split
(same seeded A+B trainval shuffle as models/finetune_heads_kaggle.py, so no training image is used); MAE is reported on
Part A *test*. Calibration is kept only if its leave-one-out valid MAE beats the uncalibrated valid MAE. A valid-MAE
bootstrap CI is reported next to each option, because valid has only ~150 images.
Writes data/work/head_onnx_check.json and the chosen setting into edge/cameras/lab_room.yaml.
    python -m scripts.eval_head_onnx [--max 500] [--model models/rfdetr_nano_head.onnx]
"""
import argparse
import json
import random
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np

from edge.detect import Detector

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "scut"
PARTS = {"PartA": "1yaOF9os5wPVNNG4GVzNyULLVe74vdrBE", "PartB": "1LZ_KlTPStDEcqycfqUkDkqQ-aNMMC3cl"}  # SCUT-HEAD README (research use only)
THRS = [round(t, 3) for t in np.arange(0.25, 0.6501, 0.01)]
# (tile, nms_iou, flip). nms_iou None = off; with tiles, None means 0.8 duplicate removal in tile overlaps.
OPTIONS = [(0, 0.6, False), (0, 0.8, False), (0, None, False), (0, 0.6, True), (0, 0.8, True),
           (640, 0.6, False), (640, 0.8, False), (640, 0.8, True)]
SIMPLE = lambda o: (o[0] > 0) + o[2]      # tie-break: fewer moving parts wins within 0.02 valid MAE


def fetch(part):
    d = RAW / part
    if not any(d.rglob("JPEGImages")):
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(["gdown", "-q", "--fuzzy", f"https://drive.google.com/open?id={PARTS[part]}", "-O", str(d / "a.archive")], check=True)
        import patoolib
        patoolib.extract_archive(str(d / "a.archive"), outdir=str(d), verbosity=-1)
    return next(d.rglob("JPEGImages")).parent


def ids(root, split):
    return (root / "ImageSets" / "Main" / f"{split}.txt").read_text().split()


def counts(det, root, stems):
    gt, pred = [], {t: [] for t in THRS}
    for stem in stems:
        gt.append(len(ET.parse(root / "Annotations" / f"{stem}.xml").getroot().findall("object")))
        d = det(cv2.imread(str(root / "JPEGImages" / f"{stem}.jpg")))
        for t in THRS:
            pred[t].append(int((d.confidence >= t).sum()))
    return np.array(gt), {t: np.array(p) for t, p in pred.items()}


def boot_ci(err, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    m = [np.abs(err[rng.integers(0, len(err), len(err))]).mean() for _ in range(n)]
    return [round(float(np.percentile(m, 2.5)), 3), round(float(np.percentile(m, 97.5)), 3)]


def fit_calib(raw, gt):
    a, b = np.polyfit(raw.astype(float), gt.astype(float), 1)
    return float(a), float(b)


def loo_calib_mae(raw, gt):
    errs = []
    for i in range(len(raw)):
        m = np.ones(len(raw), bool); m[i] = False
        a, b = fit_calib(raw[m], gt[m])
        errs.append(abs(max(0, round(a * raw[i] + b)) - gt[i]))
    return float(np.mean(errs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=500)
    ap.add_argument("--model", default="models/rfdetr_nano_head.onnx")
    a = ap.parse_args()
    A, B = fetch("PartA"), fetch("PartB")
    tv = [("A", s) for s in ids(A, "trainval")] + [("B", s) for s in ids(B, "trainval")]
    random.Random(0).shuffle(tv)
    val = [s for p, s in tv[: len(tv) // 10] if p == "A"]
    test = ids(A, "test")[: a.max]
    res = {"images": len(test), "valid_images": len(val), "label": "measured", "model": a.model, "options": {},
           "note": "exported ONNX via edge.detect (class column 0); every choice made on SCUT-HEAD Part A valid, MAE on Part A test"}
    for tile, nms, flip in OPTIONS:
        key = f"tile{tile}_nms{nms}_flip{int(flip)}"
        det = Detector(str(ROOT / a.model), [0], threshold=min(THRS), tile=tile or None, nms_iou=nms, flip=flip)
        gv, pv = counts(det, A, val)
        gt, pt = counts(det, A, test)
        mae_v = {t: float(np.abs(pv[t] - gv).mean()) for t in THRS}
        thr = min(mae_v, key=mae_v.get)
        err = pt[thr] - gt
        res["provider"] = det.provider
        res["mean_heads"] = round(float(gt.mean()), 2)
        res["options"][key] = {
            "tile": tile, "nms_iou": nms, "flip": flip, "threshold": thr, "valid_mae": round(mae_v[thr], 3),
            "valid_mae_ci95": boot_ci(pv[thr] - gv), "test_mae": round(float(np.abs(err).mean()), 3),
            "test_bias": round(float(err.mean()), 3), "rel_err_sd": round(float(np.std(err / np.maximum(gt, 1))), 4),
            "valid_mae_by_threshold": {t: round(v, 3) for t, v in mae_v.items()},
            "test_mae_by_threshold": {t: round(float(np.abs(pt[t] - gt).mean()), 3) for t in THRS},
            "_raw": (gv, pv[thr], gt, pt[thr])}
        print("OPTION", key, json.dumps({k: v for k, v in res["options"][key].items() if not k.endswith("_by_threshold") and k != "_raw"}), flush=True)
    opts = res["options"]
    lo = min(v["valid_mae"] for v in opts.values())
    best = min((k for k, v in opts.items() if v["valid_mae"] <= lo + 0.02),
               key=lambda k: (SIMPLE((opts[k]["tile"], opts[k]["nms_iou"], opts[k]["flip"])), opts[k]["valid_mae"]))
    gv, rv, gt, rt = opts[best]["_raw"]
    ca, cb = fit_calib(rv, gv)
    loo = loo_calib_mae(rv, gv)
    use_cal = loo < opts[best]["valid_mae"]
    cal_test = np.array([max(0, round(ca * x + cb)) for x in rt]) - gt
    res["calibration"] = {"a": round(ca, 4), "b": round(cb, 3), "valid_loo_mae": round(loo, 3), "used": bool(use_cal),
                          "test_mae": round(float(np.abs(cal_test).mean()), 3), "test_bias": round(float(cal_test.mean()), 3)}
    for v in opts.values():
        v.pop("_raw")
    d = opts[best]
    final = res["calibration"] if use_cal else d
    res["deployed"] = {"option": best, "tile": d["tile"], "nms_iou": d["nms_iou"], "flip": d["flip"], "threshold": d["threshold"],
                       "count_calib": [round(ca, 4), round(cb, 3)] if use_cal else None,
                       "valid_mae": res["calibration"]["valid_loo_mae"] if use_cal else d["valid_mae"],
                       "test_mae": final["test_mae"], "test_bias": final["test_bias"], "rel_err_sd": d["rel_err_sd"]}
    out = ROOT / "data" / "work" / "head_onnx_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    y = ROOT / "edge" / "cameras" / "lab_room.yaml"   # the head-detector camera keeps the valid-chosen setting
    dp = res["deployed"]
    extra = (f", tile: {dp['tile']}" if dp["tile"] else "") + f", nms_iou: {'null' if dp['nms_iou'] is None else dp['nms_iou']}" \
        + (", flip: true" if dp["flip"] else "") + (f", count_calib: {dp['count_calib']}" if dp["count_calib"] else "")
    y.write_text("\n".join(f"detect: {{model: {a.model}, class_ids: [0], threshold: {dp['threshold']}{extra}}}"
                           "   # head = logit column 0; every setting chosen on SCUT-HEAD Part A valid (scripts/eval_head_onnx.py)"
                           if l.startswith("detect:") else l for l in y.read_text().splitlines()) + "\n")
    print("HEAD_ONNX", json.dumps(res["deployed"]))


if __name__ == "__main__":
    main()
