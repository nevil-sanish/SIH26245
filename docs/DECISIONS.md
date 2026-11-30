# Decisions and verified facts

Every `[Likely]` / `[Guessing]` item from `PROMPT.md`, plus every place the build deviates from the prompt's letter,
with the reason. Numbers marked *pending* are filled from GPU-VM runs (`scripts/gpu_runs.sh`).

## Deviations from PROMPT.md (architecture unchanged)

| # | Prompt says | Built | Why |
|---|---|---|---|
| D-1 | `edge/ingest/ detect/ …` folders | one file per module (`edge/ingest.py`, …), same names | each module is < 250 lines; folders would add only `__init__` boilerplate |
| D-2 | SAHI (obss/sahi) for tiling | `supervision.InferenceSlicer` | same slicing-aided method (SAHI paper), MIT, already a dependency — no extra package |
| D-3 | `cloud/migrations/` | `cloud/db.py` `init_db()` = SQLAlchemy `create_all` + Timescale `create_hypertable` | single source of truth while the schema is moving; add Alembic when the first production DB exists |
| D-4 | engines list includes `ingest` | `cloud/ingest.py` (verify/expand) + `cloud/analyze.py` (orchestrates engines → flags) beside `cloud/engines/` | engines stay pure functions (unit-testable without a DB) |
| D-5 | Map of centres | offline SVG map from Natural Earth *India point-of-view* boundaries (public domain) | `react-leaflet` is Hippocratic-licensed (not permissive); tile servers break offline mode |
| D-6 | i18n library | plain JSON dictionaries `dashboard/i18n/{en,hi}.json` + a 30-line provider | no extra dependency |
| D-7 | Whisper packet fields | adds `ei`/`eo` (entry/exit second offsets), `oc` (six 10-s occupancy samples), `tier`, `q` (sharpness), `na` (unavailable modules), `aid` (asset identity scores) | Hungarian matching needs per-event times, not per-minute counts; still ~250 B |
| D-8 | Footage from own college | MEVA (CC BY 4.0) + Wikimedia Commons now; own footage later | user decision 2026-10-20; eval scripts re-run unchanged on new footage |
| D-9 | All runs | nothing executes on the developer laptop: training, inference, eval, red-team run on a cloud VM — Google Colab until 2026-10-21, Kaggle T4 kernels since 2026-10-22 (Colab rate limit) | user rule 2026-10-20; edge fps is therefore measured on the VM CPU (reported with CPU model) |
| D-11 | (implicit) host local time | every wall-clock value is **IST** (`edge/__init__.py::IST`): DVR overlay, OCR parse, date bucketing, timetables, dashboard display | Colab runs in UTC, centres and demo machines in IST; naive local times shifted measured packets 5.5 h away from the timetable |
| D-10 | Edge clips 1080p | demo/red-team clips re-encoded to 1280×720 | CPU budget; 1080p/360p still measured in the robustness curves |

## Verified facts

| Item (prompt tag) | Verified value | Source / date |
|---|---|---|
| MEVA licence | CC BY 4.0 — `MEVA-data-license.txt` | mevadata.org, 2026-10-20 |
| MEVA door-event GT | `person_enters/exits_scene_through_structure` activities with frame spans; G420 2018-03-11 12:00 has 43 entries, 11:15 has 42 exits | kitware annotations, 2026-10-20 |
| SCUT-HEAD terms `[Guessing]` | no licence file in the release repo → treated as research-only; weights trained on it are not redistributed beyond the prototype | github HCIILAB, 2026-10-20 |
| SCUT-HEAD size | 4,405 images / 111,251 heads; converted: train 3,065 · valid 340 · Part A test 500 · Part B test 500 | Colab run, 2026-10-20 |
| RF-DETR Nano licence | Apache-2.0 (code + N–L weights); default resolution 384; fine-tuned at 512 (Colab, 2026-10-20), then 640 (Kaggle, 2026-10-22) | rfdetr 1.11.2 wheel, 2026-10-20 |
| Whisper packet size `[Guessing]` 150–250 B | 245 B for a typical minute (self-check `python -m edge.packet`) | 2026-10-20 |
| PaddleOCR on DVR overlay | `en_PP-OCRv5_mobile_rec` read the burned clock exactly (12:01:05 at t = 65 s), 0.12 s per read | 2026-10-20 |
| Honest-control FP of `unmatched_checkin` | 20–35 % with a fixed 10 % threshold at 90 % door recall → replaced by a binomial test against the *measured* recall: 1/120 | redteam sims, 2026-10-20 |
| `react-leaflet` licence | Hippocratic-2.1 → rejected | npm registry, 2026-10-20 |
| Edge CPU fps `[Guessing]` | **4.24 fps** in the final run (4.94 in an earlier run of the same day) on Kaggle's 4 vCPU Xeon 2.0 GHz (door camera, RF-DETR Nano COCO @384 + ByteTrack + all integrity checks, 301 frames, 251 B per packet); was 2.3 on Colab's 2 vCPU; target-PC figure still to measure | `data/work/cpu_benchmark.json`, Kaggle 2026-10-22 |
| Door P/R (MEVA G420, ±4 s) | at `door_min_frames` 2: entries **P 1.000 / R 0.905** (42 GT); exits on the 42-exit clip **P 0.912 / R 0.756**; any-direction 1.000 / 0.955 at 720p, 0.949 / 0.841 in low light. Was entries 0.977 / 1.000, exits P 0.25 on 2 GT (Colab 2026-10-20) | ACCURACY_REPORT, Kaggle T4 2026-10-22 |
| Count MAE (SCUT-HEAD Part A test, 500 images, mean 34.4 heads) | *Superseded:* "1.52 @ thr 0.35" was test MAE at a test-chosen threshold. Valid-chosen final value of 2026-10-22: **1.648** (tile 640, thr 0.5); see the 2026-11-29 section for the current one. PyTorch 1.618 @ 0.40, early stop at epoch 45/80. Was 2.21 for the 512 px model. Per-frame person count on the MEVA door clip: 0.887 | `data/work/head_onnx_check.json`, Kaggle T4 2026-10-22 |
| ₹ per trainee-hour `[Likely]` | **assumption ₹50** until a PMKVY cost-norm citation is added (`cloud/engines/risk.py`) | — |
| QP codes for demo trades `[Likely]` | SSC/Q2212, AMH/Q0301, ELE/Q3104 — **mock**, to verify against NSDC QP documents | — |
| SIDH export format `[Likely]` | not public → mock adapter defines the expected shape (`cloud/sidh_mock.py`) | — |
| Raspberry Pi 5 tier `[Guessing]` ₹15–20k | not verified; no hardware promise made | — |

## Door line (G420)

First line `[[767,467],[933,633]]` (720p) was drawn from one doorway only. Measured on Colab 2026-10-20: only 16 of
the 44 GT door paths (feet of each `*_through_structure` actor, MEVA geom) cross it — most people use the middle
doorway (feet ≈(660,455) → (570,535)) — and supervision counted entries as "out". Door recall was 0.50.
Refit: principal axis through the midpoints of all 44 GT paths, extended 40 px each side →
`[[559,479],[873,559]]`, which 42 of 44 paths cross; `entry_direction: in_is_right_to_left` (start→end orientation
kept). Re-measured in the next Colab run (ACCURACY_REPORT). The same check needs doing for each new door camera.

## Accuracy changes, 2026-10-22 (Kaggle run)

Made after reading the 2026-10-20 report against the PROMPT §14 targets. Each is a fix of a modelling error or a
rule made consistent with its sibling, not a threshold moved to pass a test. The two marked † were changed after
seeing R2b / R3b fail, and are listed so a reader can discount them. Numbers: ACCURACY_REPORT of the Kaggle run.

| Change | Why |
|---|---|
| Head model fine-tuned at **640 px** (was 512); score threshold picked on the **Part A (classroom) images of valid** (was all of valid, half web images) | head-count MAE 2.2 vs target 1.5; back-row heads are a few pixels at 512; deployment domain is classroom CCTV |
| Door **crossing hysteresis** `door_min_frames` (supervision `minimum_crossing_threshold`), chosen by `eval.robustness --door-sweep` on the **42-exit** G420 11:15 clip; the busy clip's entries stay held out | exit precision 0.25 came from people stepping over the line and turning back; and it was measured on only 2 GT exits — the annotated exit clip was downloaded but never evaluated |
| Red-team door noise **per direction**: entries from measured entry P/R, exits from the exit clip at the deployed `door_min_frames`; false exits injected | the simulator used any-direction precision (0.863, dragged down by false exits) for entries: ~14 % phantom entries instead of ~2 %, which "explained" proxy check-ins (R2b) |
| † `checkin_then_leave`: 10 % floor **+ Poisson test** against the measured false-exit rate (was a fixed 20 % cut) | same structure as `unmatched_checkin`; a walk-out is evidence only if door errors cannot explain it — so the flag depends on measured exit quality, and stays silent on noisy doors |
| † `unmatched_checkin` floor is `>=` 10 % (was `>`) | documented as a minimum share; exactly 3/30 could never flag |

### Results of the 2026-10-22 run, and fixes found in the dashboard click-through

Fraud FN **13.1 %** (was 21.9 %; target 10 %), honest FP **0.8 %** (1/120, N3). Every blatant scenario R1–R9 is caught.
The remaining FN is almost all **R2b** (3 of 30 absent, 19/20 missed): with door entry recall 0.905, ≈ 3 of 30 genuine
trainees are expected to have no detected entry anyway, so 3 proxies cannot be told apart from detector misses by the
door alone. This is the detectability floor of one door camera, not a threshold to move.

Found by running `docker compose up` and clicking through (2026-10-22), not after any test failure:

| Fix | Why |
|---|---|
| ₹ at risk sums `unverified_trainee_hours` of `DISCREPANCY` sessions only | honest centres with 0 flags showed ≈ ₹3.4k from sub-threshold late arrivals |
| H3 `inspection_shadow` and `asset_missing` labels come from their own input rows | both took the centre's `mock` label and fell through to "measured" on simulated series |
| Overview "Data gaps" counts open `data_gap` flags | it counted uplink-outage rows only and showed 0 next to five centres with data-gap flags |
| Demo seed: honest measured centres claim room peak **minus the scheduled trainer** | the claim included the trainer, so honest TC0421 got `trainee_hours_gap` (claimed 1.33 vs observed 1.0 trainee-h). Its gap is still near the 20 % line, because the 5-min MEVA arrival clip fills during the session; a real 1-h class would be far below it |
| Fleet page: a model is available when pinned in `models/checksums.txt` (copied into the cloud image) | the cloud container never holds the ONNX files (they run on the edge), so both models always showed "unavailable" |

### Changes of 2026-10-22 afternoon (second Kaggle run)

| Change | Why |
|---|---|
| Head ONNX threshold and SAHI tile chosen on SCUT-HEAD Part A **valid** (the fine-tune's seeded split, no training images), MAE reported on **test**; `lab_room.yaml` gets the chosen setting | the earlier "1.52" was test MAE at 0.35, a threshold picked for the 512 px model; valid picks 0.40 for the 640 px model, where test MAE was 1.64. Reporting the test-best threshold is choosing on test |
| Tried and **reverted**: room camera as a second witness for `unmatched_checkin` (peak occupancy vs claim, Fisher-combined with the door test, simulator given a per-session count bias from the measured per-image error) | measured per-image relative count error SD is 11–15 % (SCUT-HEAD Part A test), so a 10 % absence (R2b, 3 of 30) is inside counting error: Kaggle run 2026-10-22 gave FN 13.7 % (was 13.1 %) and honest FP 4.9 % (was 0.8 %), and honest demo centres were flagged. R2b stays the stated limit of one door camera + one room camera |

### Final run (Kaggle `sakshi-pipeline-nb`, 2026-10-22 evening)

| Result | Value | Target | Status |
|---|---|---|---|
| Head-count MAE, deployed ONNX (tile 640, thr 0.5 from valid; test) | 1.648 | ≤ 1.5 | not met |
| Fraud missed (all incl. subtle) | 13.1 % | ≤ 10 % | not met |
| Honest flagged | 0.8 % | ≤ 5 % | met |
| Door P/R (MEVA) | 1.000 / 0.955 | ≥ 0.9 | met |

The threshold grid was widened to 0.65 after the first valid pick hit the grid edge; the tile choice is 640 over none (valid MAE 1.67 vs 1.88).

### Accepted limits (decided 2026-10-23)

| Limit | Measured | Why accepted |
|---|---|---|
| Head-count MAE above the 1.5 target | 1.648 on SCUT-HEAD Part A test (tile 640, threshold 0.5 chosen on valid) | Tiling did not help and a longer fine-tune was not pursued; reported as measured. The occupancy signals tolerate this error. |
| Fraud missed above the 10 % target | 13.1 %, nearly all subtle 3-of-30 absences (R2b, R3b) | One door camera cannot separate 3 absences from ordinary detection misses. A room-camera check was tried and reverted (false flags 4.9 %). Every blatant scenario is caught. |

`make edge-demo` is covered by the Kaggle measured run (`redteam.runner prepare` + `video` on the GPU, packets in
`data/demo/packets.jsonl`), so no local run is needed.

## Changes of 2026-11-29 (review → fixes)

Found by reading the final run's outputs, not by a test failing. The two marked † were designed after looking at the
R2b / R3b misses, so a reader can discount them; both are new evidence paths, not moved thresholds.

| Change | Why |
|---|---|
| OCR failure is logged (`ClockReader.error` → run summary `errors`, `[ocr]` traceback) and `scripts/check_modules.py` prints `MODULE_CHECK_FAILED` | all 37 measured packets of the 2026-10-22 run carried `na:["ocr"]`: `clock_drift` / `clock_non_monotonic` never ran and R4 was caught by pHash alone. A Kaggle CPU kernel with the same pins read the clock fine (`19-10-2026 12:01:05`), so the cause is specific to the pipeline's GPU venv; the next run's log shows it |
| Report lists each expected tamper flag of each video scenario separately, plus unavailable modules | a scenario "passed" when any expected flag fired, which hid the missing clock check |
| Camera config: a centre operator only *proposes*; an officer approves (`POST /v1/cameras/{id}/config/approve`); schema validation (`edge/config.py`); every packet carries `cfg` (hash of the measuring config); the cloud raises `config_changed` when it changes without approval | the monitored party could move its own door line through `PUT /v1/cameras/{id}/config`, defeating H1 |
| API refuses to start outside dev (`SAKSHI_DEV=0`) with the default or a short `SAKSHI_JWT_SECRET` | the default `dev-only-change-me` was a working production secret |
| Per-camera door calibration (`POST /v1/cameras/{id}/door-calibration`, officer-counted entries, plus inspection-day sessions) → `unmatched_checkin` uses a beta-binomial null | the binomial test plugged in one global recall (0.9 in the cloud, 0.905 measured on 42 entries, 95 % CI ≈ 0.78–0.97). The simulator drew noise from the same value the engine assumed, so the reported honest FP was optimistic by construction; the sensitivity table now shows the effect |
| † New centre-level flag `chronic_unmatched`: unmatched check-ins pooled over the last 20 FULL sessions of a batch, beta-binomial null from the camera's calibration, alpha 0.001 (re-tested daily), ≥ 5 % excess; scenario R2c (3 of 30 absent on 20 days) and control N4 | R2b is undetectable in one session (≈ 10 % caught at recall 0.905; ≈ 42 % even at 0.98), but chronic proxying accumulates. Calibration size sets the power (scratch calculation: 400 counted entries → ≈ 85 %, 200 → ≈ 48 %), so the install procedure counts ~400 entries. Reported on its own row; the per-session FN keeps its old definition |
| † `checkin_then_leave` also fires when weaker door evidence (p < 0.1, ≥ 2 departures) agrees with a sustained room-occupancy drop (≥ max(3, half the departures), best split, ≥ 20 min each side) | door errors and room-count errors are independent; a *relative* drop is unaffected by a per-camera count bias, unlike the reverted absolute room-camera witness for R2b |
| Sensitivity table: true recall 0.85 / 0.88 / measured / 0.93 × engine (point recall vs per-camera calibration), plus a 15 % per-session count bias | shows how honest FP and FN move when the world differs from the noise model |
| Head ONNX options chosen on valid: NMS 0.6 / 0.8 / off, flip TTA, tiles, 0.01 threshold grid, linear count calibration kept only if its leave-one-out valid MAE is lower; bootstrap CI per option | class-agnostic NMS 0.6 ran on every RF-DETR pass (set-based, needs none) and the tiled path ran slicer NMS 0.5 too, consistent with the undercount (bias −0.21 / −0.32); valid MAE moved 1.93 → 1.82 → 2.30 across 0.05 steps |
| Fine-tune v3 (`sakshi-finetune-v3`): checkpoint picked by Part A valid **count MAE** over all saved checkpoints (every 5 epochs, early-stop patience 20), then a Part A-only second stage at lr 3e-5 kept only if it lowers that MAE | the earlier run stopped on EMA mAP at epoch 45; counting is the task (mAP75 0.28) |
| Door sweep adds the ByteTrack lost-track buffer (2 / 4 s) and detector threshold (0.4 / 0.3); sampling stays 5 fps | exit recall 0.756 limits R3b; the 4-vCPU benchmark processes ≈ 4–5 frames/s, so a faster door rate is not affordable |
| Robustness table drops its fps column; CI runs Python 3.11 (as the pipeline) | those rows ran on CUDA (40–49 fps) next to one CPU-speed row, so the column did not compare |

Results of the run with these changes (Kaggle T4, 2026-11-30, commit 28615e3):
- OCR available on every measured run (root cause of the old failure: an inherited notebook matplotlib backend, plus
  PaddleX refusing re-init in one process); `clock_drift` is now measured. 36/36 tests, MODULE_CHECK_OK, DEMO_CHECK_OK.
- Head model: fine-tune v3 (stage 2 chosen on valid, PyTorch valid 1.631 / test 1.548). Deployed ONNX option: no tile,
  NMS 0.8, no flip, threshold 0.38: valid 1.570, **test 1.572** (bias -0.10), was 1.722. Target 1.5 still just missed.
- Fraud FN 10.9 % per session (target 10 %), honest FP 0.8 %. R2b (3 of 30 absent, one session) is the remaining miss;
  R2c (same, 20 days) is caught 85 % with 0 % honest centres flagged. Not tuned further: that would fit the test.
