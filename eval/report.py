"""Render data/work/accuracy.json → docs/ACCURACY_REPORT.md (D4). Never hand-edit the report.

    python -m eval.report
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _f(v, pct=False):
    if v is None:
        return "—"
    return f"{v * 100:.1f} %" if pct else (f"{v:.3f}" if isinstance(v, float) else str(v))


def render(r: dict) -> str:
    L = ["# Accuracy report (D4) — auto-generated", "",
         f"Generated `{r['generated']}` by `python -m eval.metrics` + `python -m eval.report`. "
         f"Seeds per simulated scenario: **{r['seeds']}**. Do not edit by hand.", "",
         "Labels: **measured** = real model output on real (possibly manipulated) footage · "
         "**simulated** = red-team generator · **mock** = stand-in government data.", ""]
    o = r["overall"]
    L += ["## Headline", "",
          "| Metric | Value | Target (PROMPT §14) |", "|---|---|---|",
          f"| Fraud-flag FN rate, all fraud scenarios incl. subtle variants | {_f(o['fraud_fn_rate'], True)} | ≤ 10 % |",
          f"| Fraud-flag FP rate on honest controls | {_f(o['honest_fp_rate'], True)} | ≤ 5 % |"]
    if r.get("door"):
        d = r["door"]
        L.append(f"| Door events, any direction (P / R) — measured | {_f(d['any_direction']['precision'])} / "
                 f"{_f(d['any_direction']['recall'])} | ≥ 0.9 |")
    if r.get("count_door_clip"):
        L.append(f"| Per-frame person count MAE, MEVA door clip — measured | {_f(r['count_door_clip']['mae'])} | ≤ 1.5 |")
    cl = r.get("centre_level")
    if cl:
        L.append(f"| Centre-level (20-session) chronic proxying caught / honest centres flagged — simulated | "
                 f"{_f(1 - cl['fraud_fn_rate'], True)} / {_f(cl['honest_fp_rate'], True)} | (new flag, no PROMPT target) |")
    hm = r.get("head_model")
    if hm and isinstance(hm.get("test_A_classroom"), dict):
        a = hm["test_A_classroom"]
        gpu = (hm.get("gpu") or "GPU").splitlines()[0]
        L.append(f"| Head-count MAE, SCUT-HEAD Part A test (classroom CCTV, {a['images']} images, "
                 f"mean {a['mean_heads']:.1f} heads) — PyTorch, fine-tune run ({hm.get('resolution', '?')} px, {gpu}) | {_f(a['count_mae'])} "
                 f"({a['count_mae_pct']:.1f} %) | ≤ 1.5 (reference 1.23) |")
    ho = r.get("head_onnx")
    if ho and "deployed" in ho:
        d = ho["deployed"]
        how = (f"tile {d.get('tile') or 'none'}, NMS {d.get('nms_iou') or 'off'}, flip TTA {'on' if d.get('flip') else 'off'}, "
               f"threshold {d['threshold']}" + (", linear count calibration" if d.get("count_calib") else ""))
        L.append(f"| Head-count MAE, deployed **ONNX** head model, SCUT-HEAD Part A test ({ho['images']} images; {how}; "
                 f"all chosen on {ho['valid_images']} valid images) | {_f(d['test_mae'])} (bias {d['test_bias']:+.2f}) | ≤ 1.5 |")
    L += ["", "The per-session fraud FN rate deliberately includes *subtle* variants (R1b–R3b) that sit below the "
          "detection threshold. They show where one session stops seeing fraud; the blatant cases are listed separately "
          "below, and multi-day (centre-level) scenarios are reported on their own row, not mixed into the headline.", ""]

    if ho and "options" in ho:
        L += ["## Head model: options (measured)", "",
              "Each option's threshold is chosen on SCUT-HEAD Part A *valid* (0.01 grid); MAE on Part A *test*. The deployed "
              "option has the lowest valid MAE (ties within 0.02 go to the simpler option). The valid CI is a bootstrap "
              "95 % interval: options whose intervals overlap are not reliably different on this small valid set.", "",
              "| Tile | NMS IoU | Flip TTA | Threshold | Valid MAE (95 % CI) | Test MAE | Test bias | Rel. error SD |",
              "|---|---|---|---|---|---|---|---|"]
        L += [f"| {v['tile'] or 'none'} | {v['nms_iou'] or 'off'} | {'on' if v['flip'] else 'off'} | {v['threshold']} | "
              f"{v['valid_mae']} ({v['valid_mae_ci95'][0]}–{v['valid_mae_ci95'][1]}) | {v['test_mae']} | {v['test_bias']:+.2f} | {v['rel_err_sd']} |"
              for v in ho["options"].values()]
        c = ho.get("calibration")
        if c:
            L += ["", f"Linear count calibration on the chosen option (count = {c['a']}·raw + {c['b']}, fitted on valid): "
                  f"leave-one-out valid MAE {c['valid_loo_mae']}, test MAE {c['test_mae']} (bias {c['test_bias']:+.2f}) — "
                  f"{'used' if c['used'] else 'not used (no leave-one-out gain)'}."]
        L += [""]
    elif ho and "by_tile" in ho:
        L += ["## Head model: tiling and threshold (measured)", "",
              "| Tile | Threshold | Valid MAE | Test MAE | Test bias | Rel. error SD |", "|---|---|---|---|---|---|"]
        L += [f"| {k if int(k) else 'none'} | {v['threshold']} | {v['valid_mae']} | {v['test_mae']} | {v['test_bias']:+.2f} | {v['rel_err_sd']} |"
              for k, v in ho["by_tile"].items()]
        L += [""]
    L += ["## Noise model used for simulated detections", "",
          f"door entries recall {r['noise_model']['door_recall']:.3f} / precision {r['noise_model']['door_precision']:.3f}, "
          f"exits recall {r['noise_model'].get('exit_recall', r['noise_model']['door_recall']):.3f} / precision "
          f"{r['noise_model'].get('exit_precision', r['noise_model']['door_precision']):.3f}, count MAE {r['noise_model']['count_mae']:.2f} — source: **{r['noise_model']['source']}**.", ""]

    L += ["## Per-scenario confusion matrices", "",
          "| Scenario | Label | n | TP | FN | TN | FP | Rate | Flags fired |", "|---|---|---|---|---|---|---|---|---|"]
    for sid, v in r["confusion"].items():
        if v["kind"] == "fraud":
            L.append(f"| **{sid}** {v['name']} | {v['label']} | {v['n']} | {v['TP']} | {v['FN']} | – | – | "
                     f"FN {_f(v['fn_rate'], True)} | {', '.join(v['fired']) or '—'} |")
        else:
            L.append(f"| **{sid}** {v['name']} | {v['label']} | {v['n']} | – | – | {v['TN']} | {v['FP']} | "
                     f"FP {_f(v['fp_rate'], True)} | {', '.join(v['false_flags']) or '—'} |")
    sens = r.get("sensitivity")
    if sens:
        L += ["", "## Sensitivity: when the world differs from the noise model (simulated)", "",
              "Each simulated door camera's *true* entry recall is set below; the engine either assumes the measured point "
              "value (the old behaviour) or uses a per-camera install calibration of "
              "400 officer-counted entries with a beta-binomial null (deployed). The last rows add a per-session room-count "
              "bias (SD 15 %), because a fixed view makes count errors correlate within a session. Main table above uses "
              "neither perturbation.", "",
              "| True recall | Count bias SD | Engine | Session FN | Session honest FP | Centre-level caught | Centre-level honest FP |",
              "|---|---|---|---|---|---|---|"]
        for v in sens:
            L.append(f"| {v['true_recall']} | {v['count_bias_sd']} | {v['engine']} | {_f(v['session']['fraud_fn_rate'], True)} | "
                     f"{_f(v['session']['honest_fp_rate'], True)} | {_f(1 - v['centre']['fraud_fn_rate'], True)} | "
                     f"{_f(v['centre']['honest_fp_rate'], True)} |")
    vids = [(s, v) for s, v in r["confusion"].items() if v.get("label") == "measured" and v["kind"] == "fraud"]
    if vids:
        L += ["", "## Tamper checks exercised end to end (measured video scenarios)", "",
              "A scenario passes if any expected flag fires; this table shows each expected flag separately, so a check "
              "that never ran (e.g. OCR unavailable) is visible.", "",
              "| Scenario | Expected flag | Fired |", "|---|---|---|"]
        for s_, v in vids:
            L += [f"| {s_} | {e} | {'yes' if e in v['fired'] else '**no**'} |" for e in v["expected"]]
    na = sorted({m for e in r.get("edge_runs") or [] for m in e.get("unavailable") or []})
    if na:
        errs = {k: v for e in r.get("edge_runs") or [] for k, v in (e.get("errors") or {}).items()}
        L += ["", f"**Modules unavailable in measured edge runs: {', '.join(na)}.** "
              + " ".join(f"`{k}`: {v[:200]}" for k, v in errs.items())]
    misses = [(s, v) for s, v in r["confusion"].items() if v.get("FN") or v.get("FP")]
    L += ["", "## Failures (kept on purpose)", ""]
    if misses:
        for s, v in misses:
            L.append(f"- **{s}** — {v['name']}: " + (f"{v['FN']}/{v['n']} missed." if v["kind"] == "fraud"
                                                      else f"{v['FP']}/{v['n']} honest runs falsely flagged ({', '.join(v['false_flags'])})."))
    else:
        L.append("- none in this run")

    if r.get("door"):
        d = r["door"]
        L += ["", "## Door events vs MEVA ground truth (measured)", "",
              f"Clip: MEVA G420 school entrance, 5 min, 2018-03-11 12:00 (re-stamped). Tolerance ±{d['tolerance_s']} s.", "",
              "| Direction | GT | TP | FP | FN | Precision | Recall |", "|---|---|---|---|---|---|---|"]
        for k in ("in", "out"):
            x = d[k]
            L.append(f"| {k} | {x['gt']} | {x['tp']} | {x['fp']} | {x['fn']} | {_f(x['precision'])} | {_f(x['recall'])} |")
    if r.get("door_sweep"):
        L += ["", "## Door crossing hysteresis sweep (measured)", "",
              "`door_min_frames` = frames a track must stay on the new side before a crossing counts (5 fps door sampling); "
              "track buffer = how long ByteTrack keeps a lost track; chosen on the exits clip only. "
              "Both annotated MEVA G420 clips: busy arrival slot (entries) and the 11:15 slot (42 exits).", "",
              "| door_min_frames | Track buffer s | Det. threshold | Clip | In GT | In P | In R | Out GT | Out P | Out R |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for v in r["door_sweep"]:
            i, o = v["in"], v["out"]
            L.append(f"| {v['door_min_frames']} | {v.get('track_buffer_s', 2.0)} | {v.get('threshold', 0.4)} | {v['clip']} | "
                     f"{i['gt']} | {_f(i['precision'])} | {_f(i['recall'])} | {o['gt']} | {_f(o['precision'])} | {_f(o['recall'])} |")
    if r.get("robustness"):
        L += ["", "## Robustness curves (measured)", "",
              "Run with the CUDA provider for turnaround, so no fps column: edge CPU throughput is the benchmark below.", "",
              "| Variant | Door P (any) | Door R (any) | Count MAE |", "|---|---|---|---|"]
        for v in r["robustness"]:
            L.append(f"| {v['variant']} | {_f(v['door_any']['precision'])} | "
                     f"{_f(v['door_any']['recall'])} | {_f(v['count']['mae'])} |")
    if r.get("bandwidth"):
        L += ["", "## Bandwidth (measured from the edge outbox)", "",
              "| Camera | Packets | Whisper mean B | Whisper KB/h | Observed KB/h (with Normal-tier thumbnails) |",
              "|---|---|---|---|---|"]
        for cam, b in r["bandwidth"].items():
            L.append(f"| {cam} | {b['packets']} | {_f(b['whisper_mean_B'])} | {_f(b['whisper_KB_per_hour'])} | "
                     f"{_f(b['observed_KB_per_hour'])} |")
    if r.get("edge_runs"):
        L += ["", "## Edge runs (measured)", "", "| Centre | Camera | Clip | Frames | fps | Detector provider | Packets | Unavailable modules |",
              "|---|---|---|---|---|---|---|---|"]
        for e in r["edge_runs"]:
            L.append(f"| {e['centre']} | {e['camera']} | {e['clip']} | {e['frames']} | {e['fps_measured']} | "
                     f"{e.get('provider', 'CPUExecutionProvider')} | {e['packets']} | {', '.join(e['unavailable']) or '—'} |")
    if r.get("cpu_benchmark"):
        b = r["cpu_benchmark"]
        L += ["", "## Edge CPU throughput (measured)", "",
              f"Door camera, RF-DETR Nano 384, ByteTrack, all integrity checks, ONNX Runtime **CPU**: "
              f"**{b.get('fps_measured')} processed frames/s** over {b.get('frames')} frames on the hardware below "
              f"(PROMPT D1 target ≥ 1 fps per camera). Scenario runs above may use the CUDA provider for turnaround; "
              f"the graph and outputs are the same."]
    L += ["", "## Hardware", "", r.get("hardware", "—"), "",
          "## Known limits", "",
          "- MEVA is US school footage with adult actors; Indian skilling-centre footage (own recordings) will be "
          "evaluated with the same scripts and reported separately.",
          "- Per-frame count ground truth on MEVA covers annotated actors; on the door camera that is effectively "
          "everyone in view, on the busy lobby it is not, so lobby MAE is not reported.",
          "- The computer-lab clip (Wikimedia Commons, 11 s) yields one Whisper packet: the TC0198 run only checks "
          "that the head model, asset zones and screen-on path run end to end. Asset rules (S1 OAI, S2 identity) are "
          "evaluated by the R7/R8 simulations until a longer lab recording (own footage) exists.",
          "- Simulated scenarios inherit the measured detector noise but not every real-world failure mode "
          "(e.g. occlusion bursts at the door)."]
    return "\n".join(L) + "\n"


def main():
    r = json.loads((ROOT / "data" / "work" / "accuracy.json").read_text())
    (ROOT / "docs" / "ACCURACY_REPORT.md").write_text(render(r))
    print("wrote docs/ACCURACY_REPORT.md")


if __name__ == "__main__":
    main()
