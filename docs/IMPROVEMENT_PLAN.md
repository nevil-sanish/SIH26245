# SAKSHI improvement plan (review of 2026-11-29)

Based on reading the code and the final Kaggle run (`docs/ACCURACY_REPORT.md`, `data/work/*.json`, `data/demo/packets.jsonl`).
I read the docs, `edge/*`, the H1 and risk engines, the red-team generators, the fine-tune script, `eval/metrics.py`,
`scripts/eval_head_onnx.py` and parts of `cloud/api.py`. I did **not** read `cloud/ingest.py`, `cloud/analyze.py`,
`cloud/db.py` or the dashboard in detail.
Every experiment below is written as a Kaggle step (project rule D-9: nothing runs on the laptop).

## 0. Where it stands

| Metric | Measured | Target | |
|---|---|---|---|
| Head-count MAE (deployed ONNX, tile 640, thr 0.5) | 1.648, bias −0.32 | ≤ 1.5 | miss |
| Fraud missed | 13.1 % (R2b 19/20, R3b 5/20) | ≤ 10 % | miss |
| Honest flagged | 0.8 % | ≤ 5 % | met, but see §2.2 |
| Door P/R any direction | 1.000 / 0.955 | ≥ 0.9 | met |
| Edge CPU | 4.2–4.9 fps, 4 vCPU | ≥ 1 fps | met |

The architecture is sound. Edge → signed hash-chained Whisper packets → pure-function engines → human review is the right
shape, and DECISIONS.md is unusually honest. The gaps below are about whether the measurements prove what the docs claim.

## 1. Findings the current docs don't surface (fix first)

### 1.1 The clock checks never ran in the final measured run
All 37 packets in `data/demo/packets.jsonl` and every row of the edge-runs table carry `"na":["ocr"]`. So `clock_drift`
and `clock_non_monotonic` (half of H2) are **unmeasured end to end**, and R4 (replay) was caught by pHash `loop` alone.
`paddleocr==3.7.0` is in `edge/requirements.txt`, so the import or the model download fails inside the py3.11 venv.
`ClockReader.error` (`edge/integrity.py`) holds the reason, but it is never logged or put in the run summary.

- Add `reader.error` to `unavailable`/summary in `edge/run.py`, so the cause shows up in `edge_runs.json`.
- Fix the install in `scripts/gpu_runs.sh` once the error is known. Don't guess the cause before you see it.
- Add a red-team clip with a **shifted DVR clock** (R4 currently burns a matching clock). Assert `clock_drift` fires.
- Make `demo_check` fail if any measured run reports `ocr` unavailable.

### 1.2 The monitored party can rewrite its own sensors
`PUT /v1/cameras/{id}/config` (`cloud/api.py:400`) lets a `centre_operator` replace the door line, zones and thresholds
with unvalidated JSON. The only trace is an audit row. Moving the door line or the room polygon defeats H1 outright.

- Config changes by a centre become *proposals*: an officer approves them, or they auto-raise a `config_changed` flag.
- Validate against the `CameraConfig` schema.
- Put a hash of the active config in every packet (`cfg` field), so the cloud can see which geometry produced the numbers.

### 1.3 Secrets default to a known value
`SAKSHI_JWT_SECRET` falls back to `dev-only-change-me` in both `cloud/api.py:31` and `docker-compose.yml:18`. Make the API
refuse to start without a real secret unless `SAKSHI_ENV=dev`.

### 1.4 Device trust
The Ed25519 key lives on the edge box, at the centre. A signature proves a packet wasn't altered in transit. It does not
prove the packet is true. A centre that controls the box can feed it a fabricated stream. The Audit tier (sealed clips)
already exists, so use it:
- **Random spot-checks**: an officer requests the sealed clip for a random minute. The cloud re-runs detection on it and
  compares the result with that minute's packet. A mismatch raises a flag.
- Bind the key to the hardware (TPM or a secure element on the target box) when real hardware is chosen.

## 2. Accuracy: fraud missed (13.1 % → below 10 %, done honestly)

### 2.1 Why R2b is missed
With entry recall 0.905, about 2.6 of 27 genuine trainees have no detected entry anyway. Three proxies on top of that are
statistically invisible in **one session**. A quick simulation of the current binomial rule:

| Door entry recall | R2b caught per session |
|---|---|
| 0.905 (now) | ~10 % |
| 0.95 | ~15 % |
| 0.97 | ~20 % |
| 0.98 | ~42 % |

Better recall alone will not fix single-session R2b. DECISIONS is right that this is a detectability floor.

### 2.2 The reported 0.8 % honest-FP is optimistic by construction
The simulator draws door noise from recall 0.905, and the engine assumes exactly that recall. In the field the true
recall of each door differs, and 0.905 is 38 of 42 entries: its 95 % interval is roughly 0.78–0.97. State this in the
report, and add a **mis-calibration sweep**: simulate with true recall 0.85 / 0.88 / 0.93 while the engine assumes 0.905,
and report the FP and FN for each.

### 2.3 New flag: chronic unmatched check-ins (multi-day pooling)
A centre that proxies 3 of 30 every day accumulates evidence. Pooling the binomial over days (simulated):

| Days pooled | R2b caught | Honest FP, recall exact | Honest FP, true 0.88 | Honest FP, true 0.85 |
|---|---|---|---|---|
| 5 | 90 % | 0.6 % | 8 % | 39 % |
| 10 | ~100 % | 0.5 % | 17 % | 70 % |

This is powerful, and it is dangerous if recall is mis-estimated. It is only presentable with both of these:
1. A **beta-binomial null**: recall ~ Beta(TP+1, FN+1) from that camera's calibration, not a point value.
2. **Per-camera recall calibration at install**, plus a periodic re-check. Count entries by hand during one arrival
   window (the officer or calibration UI tallies them) and compare against the packets. `edge/calibrate.py` is the
   natural home for this.

Frame it as a **new centre-level flag** (`chronic_unmatched`) with its own scenario (R2c: 3 of 30 proxied on 10 days)
and an honest control. Don't present it as a change that lowers the existing 13.1 %. The project's own rule is never to
move a reported number after seeing a failure.

### 2.4 R3b (small walk-outs) and exit recall
Exit recall is 0.756 (41 exits). That is the bottleneck for `checkin_then_leave`. Options, each measured with the
existing `eval.robustness --door-sweep`:
- Sample the door at 8–10 fps instead of 5. The CPU allows it: 4.9 fps is at 384 px with all checks on, and the room
  camera only needs 1 fps.
- Use a **two-line gate**, or an outside→inside polygon pair, instead of one line plus `door_min_frames`. A track must
  appear in the outside zone and later in the inside zone. This tolerates fragmented tracks.
- Tune ByteTrack: `lost_track_buffer` of 2 s is short for doorway occlusion, and `track_activation_threshold` 0.4
  equals the detector threshold.
- Lower the door detector threshold (0.4 → 0.3) and let the tracker filter noise.

Each change gets its own door-sweep row, chosen on the exit clip, with the busy-entry clip held out, as now.

### 2.5 Tighten the Hungarian window
The ±300 s window lets a proxy check-in be "explained" by an unrelated entry (trainer, visitor, a late arrival).
Replace the hard window with the **measured check-in delay distribution** (entry → face-auth). Use a likelihood cost,
and treat a pair as matched only within its 99th percentile. You need that distribution from real centre logs. Until
then, keep 300 s and note it as an assumption.

## 3. Accuracy: head-count MAE (1.648 → ≤ 1.5)

Ordered cheapest first. Each step is an eval-only Kaggle run unless marked *retrain*.

1. **NMS.** `Detector.__call__` always applies class-agnostic `with_nms(0.6)` (`edge/detect.py:66`). RF-DETR is
   set-based and needs no NMS on a single pass, and dense back-row heads overlap. The negative bias (−0.21 / −0.32)
   fits suppression of true heads. Evaluate NMS off for untiled and IoU 0.7/0.8 for tiled, in `scripts/eval_head_onnx.py`.
2. **Finer threshold grid.** The valid MAE curve has a sharp minimum between 0.35 and 0.40: 1.93 → 1.82 → 2.30 at 0.05
   steps. Use 0.01 steps over 0.30–0.50.
3. **Untiled vs tiled.** Untiled already gives a test MAE of 1.544 but was rejected on 149 valid images (1.879 vs 1.671).
   Valid is small and noisy. Report a bootstrap CI on the valid MAE difference. Or carve a larger Part A valid from
   train, which requires a retrain to keep it clean.
4. **Count calibration.** Fit `count = a·raw + b` (or isotonic) on valid. It corrects the systematic undercount, costs
   nothing at inference, and stays honest because it is fitted on valid only.
5. **Flip TTA.** Average the counts of the image and its horizontal flip. That doubles the cost, which is fine at the
   room camera's 1 fps.
6. *Retrain:* **early-stop on count MAE, not mAP.** The run stopped at epoch 45 of 80 on EMA mAP. Counting is the task,
   and mAP75 is only 0.28. Add a valid-MAE callback, or train the full 80 epochs and pick by MAE.
7. *Retrain:* **domain weighting.** Train on Part A + B, then do a short second-stage fine-tune on Part A only
   (classroom CCTV is the deployment domain).
8. *Retrain:* **RF-DETR Small at 640 for room cameras.** The room camera samples at 1 fps, so a model 2–3× slower still
   fits the CPU budget. Measure fps in the CPU benchmark before adopting it.

Pick every setting on valid, report it on test, and record it in DECISIONS as now.

## 4. External validity (the biggest remaining gap)

All measured numbers come from MEVA: US school footage, adult actors. Indian skilling-centre footage is the real test.
- Record own college footage: one doorway at arrival time, one classroom for a full session, one lab. Hand-label the
  door crossings and count heads every 60 s. The eval scripts already re-run unchanged (D-8).
- Record low-cost DVR feeds (H.264 at 2–4 Mbps, IR night mode, fisheye) and add them to the robustness table.
- Report MEVA and own-footage results side by side. Don't merge them.

## 5. Architecture and engineering

| Item | Change |
|---|---|
| Recall as a per-camera parameter | `Params.door_recall` / `exit_precision` should come from each camera's calibration record in the DB, not one global value |
| Config hash in packets | see §1.2 |
| OCR availability | `demo_check` / CI fails when a measured run reports `na` (see §1.1) |
| Alembic | D-3 defers it. Add it before any persistent pilot DB |
| CI Python | CI runs 3.12, the pipeline 3.11. Pin CI to 3.11 |
| Edge ONNX in CI | add a tiny ONNX smoke test (random weights) so `edge.detect` parsing is covered in CI |
| Integrity Score | it counts severity even for signals that didn't flag (`reconcile.py` penalty loop). Decide whether that's intended and document it |
| `checkin_then_leave` λ floor | `max(0.5, …)` is a magic number. Derive it from the measured false-exit rate |

## 6. Documentation hygiene (a judge will notice)

- Edge fps: 4.9 in README and DECISIONS, 4.24 in ACCURACY_REPORT. Use one source (`cpu_benchmark.json`).
- DECISIONS' "Verified facts" still has "1.52 @ thr 0.35", which contradicts the final 1.648. Mark it superseded.
- Robustness table: the 720p/360p/crf40/lowlight rows are at 40–49 fps (CUDA) and 1080p is at 3.9, so the fps column
  doesn't compare. Either run all rows on CPU or drop fps from that table.
- The head-model GPU string shows "Tesla T4\nTesla T4" in the report. Take the first line only.
- ₹50 per trainee-hour and the QP codes are still uncited assumptions. Cite the PMKVY cost norms and the NSDC QP files.
- `summary.md` "NEXT STEP" still says to run the pipeline, which is already done.

## 7. Open decision for the user

The repo is public. PROMPT §15 says private until evaluation.

## 8. Suggested order

| # | Step | Where | Cost |
|---|---|---|---|
| 1 | §1.1 OCR error surfaced and fixed, plus a clock-shift red-team clip | code + 1 Kaggle run | low |
| 2 | §1.2, §1.3 config approval/validation, secret guard | code + tests | low |
| 3 | §3.1–3.4 NMS / threshold grid / calibration (no retrain) | 1 Kaggle eval run | ~20 min GPU |
| 4 | §2.2 recall mis-calibration sweep in the report | sims only | low |
| 5 | §2.4 door fps / two-line gate / tracker sweep | Kaggle door-sweep | ~30 min GPU |
| 6 | §2.3 `chronic_unmatched` flag + R2c + control + beta-binomial null | code + sims | medium |
| 7 | §3.6–3.8 retrain (MAE early stop, Part A stage, RF-DETR Small) | Kaggle | 3–5 GPU h |
| 8 | §4 own college footage + labels | field work | high value |
| 9 | §1.4 random sealed-clip spot-check workflow | code + dashboard | medium |
| 10 | §6 doc fixes | docs | low |
