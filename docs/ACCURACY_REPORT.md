# Accuracy report (D4) — auto-generated

Generated `2026-11-29T14:09:26` by `python -m eval.metrics` + `python -m eval.report`. Seeds per simulated scenario: **20**. Do not edit by hand.

Labels: **measured** = real model output on real (possibly manipulated) footage · **simulated** = red-team generator · **mock** = stand-in government data.

## Headline

| Metric | Value | Target (PROMPT §14) |
|---|---|---|
| Fraud-flag FN rate, all fraud scenarios incl. subtle variants | 10.9 % | ≤ 10 % |
| Fraud-flag FP rate on honest controls | 0.8 % | ≤ 5 % |
| Door events, any direction (P / R) — measured | 1.000 / 0.955 | ≥ 0.9 |
| Per-frame person count MAE, MEVA door clip — measured | 0.887 | ≤ 1.5 |
| Centre-level (20-session) chronic proxying caught / honest centres flagged — simulated | 85.0 % / 0.0 % | (new flag, no PROMPT target) |
| Head-count MAE, SCUT-HEAD Part A test (classroom CCTV, 500 images, mean 34.4 heads) — PyTorch, fine-tune run (640 px, Tesla T4) | 1.548 (5.0 %) | ≤ 1.5 (reference 1.23) |
| Head-count MAE, deployed **ONNX** head model, SCUT-HEAD Part A test (500 images; tile none, NMS 0.8, flip TTA off, threshold 0.38; all chosen on 149 valid images) | 1.572 (bias -0.10) | ≤ 1.5 |

The per-session fraud FN rate deliberately includes *subtle* variants (R1b–R3b) that sit below the detection threshold. They show where one session stops seeing fraud; the blatant cases are listed separately below, and multi-day (centre-level) scenarios are reported on their own row, not mixed into the headline.

## Head model: options (measured)

Each option's threshold is chosen on SCUT-HEAD Part A *valid* (0.01 grid); MAE on Part A *test*. The deployed option has the lowest valid MAE (ties within 0.02 go to the simpler option). The valid CI is a bootstrap 95 % interval: options whose intervals overlap are not reliably different on this small valid set.

| Tile | NMS IoU | Flip TTA | Threshold | Valid MAE (95 % CI) | Test MAE | Test bias | Rel. error SD |
|---|---|---|---|---|---|---|---|
| none | 0.6 | off | 0.38 | 1.584 (1.228–1.987) | 1.54 | -0.16 | 0.1186 |
| none | 0.8 | off | 0.38 | 1.57 (1.208–1.967) | 1.572 | -0.10 | 0.1189 |
| none | off | off | 0.38 | 1.584 (1.228–1.973) | 1.556 | -0.08 | 0.1188 |
| none | 0.6 | on | 0.47 | 1.685 (1.295–2.101) | 1.594 | -0.30 | 0.1098 |
| none | 0.8 | on | 0.57 | 2.242 (1.792–2.718) | 2.082 | -0.11 | 0.1463 |
| 640 | 0.6 | off | 0.52 | 1.772 (1.403–2.181) | 1.684 | -0.01 | 0.1441 |
| 640 | 0.8 | off | 0.6 | 2.356 (1.892–2.852) | 2.586 | -0.10 | 0.1858 |
| 640 | 0.8 | on | 0.64 | 2.503 (2.0–3.013) | 2.794 | +0.46 | 0.1929 |

Linear count calibration on the chosen option (count = 0.9935·raw + 0.017, fitted on valid): leave-one-out valid MAE 1.698, test MAE 1.554 (bias -0.20) — not used (no leave-one-out gain).

## Noise model used for simulated detections

door entries recall 0.905 / precision 1.000, exits recall 0.805 / precision 0.917, count MAE 0.89 — source: **measured**.

## Per-scenario confusion matrices

| Scenario | Label | n | TP | FN | TN | FP | Rate | Flags fired |
|---|---|---|---|---|---|---|---|---|
| **N-video** N-video | measured | 1 | – | – | 1 | 0 | FP 0.0 % | — |
| **N-video-lab** N-video-lab | measured | 1 | – | – | 1 | 0 | FP 0.0 % | — |
| **N1** Normal session | simulated | 20 | – | – | 20 | 0 | FP 0.0 % | — |
| **N2** Lunch break | simulated | 20 | – | – | 20 | 0 | FP 0.0 % | — |
| **N3** Trainees move to a workshop (practical slot in another room) | simulated | 20 | – | – | 19 | 1 | FP 5.0 % | unmatched_checkin |
| **N4** Twenty honest days at one centre (centre level) | simulated | 20 | – | – | 20 | 0 | FP 0.0 % | — |
| **R1** Bulk check-in, empty room | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | burst, ghost_session, inflation, trainee_hours_gap, unmatched_checkin |
| **R1b** Bulk check-in into a half-full room (subtle) | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | burst, inflation, trainee_hours_gap, unmatched_checkin |
| **R2** Proxy check-ins | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | inflation, trainee_hours_gap, unmatched_checkin |
| **R2b** Mild proxying: 3 of 30 absent (subtle) | simulated | 20 | 1 | 19 | – | – | FN 95.0 % | unmatched_checkin |
| **R2c** Chronic mild proxying: 3 of 30 absent on each of 20 days (centre level) | simulated | 20 | 17 | 3 | – | – | FN 15.0 % | chronic_unmatched |
| **R3** Check-in and leave | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | checkin_then_leave, trainee_hours_gap, unmatched_checkin |
| **R3b** Small walk-out: 5 of 30 leave (subtle) | simulated | 20 | 19 | 1 | – | – | FN 5.0 % | checkin_then_leave, unmatched_checkin |
| **R4** Replayed footage (yesterday's DVR clip) | measured | 1 | 1 | 0 | – | – | FN 0.0 % | clock_drift, cross_centre_duplicate, loop |
| **R5** Same clip from two centres | measured | 1 | 1 | 0 | – | – | FN 0.0 % | cross_centre_duplicate |
| **R6** Frozen / covered camera | measured | 1 | 1 | 0 | – | – | FN 0.0 % | clock_non_monotonic, covered, cross_centre_duplicate, frozen |
| **R7** Ornamental equipment (14 days unused) | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | ornamental_asset |
| **R7-control** Ornamental equipment (14 days unused) | simulated | 20 | – | – | 20 | 0 | FP 0.0 % | — |
| **R8** Rented-for-inspection asset | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | asset_swapped |
| **R8-control** Rented-for-inspection asset | simulated | 20 | – | – | 20 | 0 | FP 0.0 % | — |
| **R9** Performing for audits | simulated | 20 | 20 | 0 | – | – | FN 0.0 % | inspection_shadow |
| **R9-control** Performing for audits | simulated | 20 | – | – | 20 | 0 | FP 0.0 % | — |

## Sensitivity: when the world differs from the noise model (simulated)

Each simulated door camera's *true* entry recall is set below; the engine either assumes the measured point value (the old behaviour) or uses a per-camera install calibration of 400 officer-counted entries with a beta-binomial null (deployed). The last rows add a per-session room-count bias (SD 15 %), because a fixed view makes count errors correlate within a session. Main table above uses neither perturbation.

| True recall | Count bias SD | Engine | Session FN | Session honest FP | Centre-level caught | Centre-level honest FP |
|---|---|---|---|---|---|---|
| 0.85 | 0.0 | point | 10.8 % | 5.0 % | 100.0 % | 60.0 % |
| 0.85 | 0.0 | calibrated | 17.5 % | 1.7 % | 65.0 % | 0.0 % |
| 0.88 | 0.0 | point | 14.2 % | 1.7 % | 100.0 % | 0.0 % |
| 0.88 | 0.0 | calibrated | 16.7 % | 1.7 % | 90.0 % | 0.0 % |
| 0.905 | 0.0 | point | 16.7 % | 1.7 % | 100.0 % | 0.0 % |
| 0.905 | 0.0 | calibrated | 16.7 % | 1.7 % | 85.0 % | 0.0 % |
| 0.93 | 0.0 | point | 17.5 % | 0.0 % | 95.0 % | 0.0 % |
| 0.93 | 0.0 | calibrated | 15.8 % | 1.7 % | 95.0 % | 0.0 % |
| 0.905 | 0.15 | point | 10.8 % | 11.7 % | 100.0 % | 0.0 % |
| 0.905 | 0.15 | calibrated | 10.8 % | 11.7 % | 85.0 % | 0.0 % |

## Tamper checks exercised end to end (measured video scenarios)

A scenario passes if any expected flag fires; this table shows each expected flag separately, so a check that never ran (e.g. OCR unavailable) is visible.

| Scenario | Expected flag | Fired |
|---|---|---|
| R4 | clock_drift | yes |
| R4 | loop | yes |
| R5 | cross_centre_duplicate | yes |
| R6 | covered | yes |
| R6 | frozen | yes |

## Failures (kept on purpose)

- **N3** — Trainees move to a workshop (practical slot in another room): 1/20 honest runs falsely flagged (unmatched_checkin).
- **R2b** — Mild proxying: 3 of 30 absent (subtle): 19/20 missed.
- **R2c** — Chronic mild proxying: 3 of 30 absent on each of 20 days (centre level): 3/20 missed.
- **R3b** — Small walk-out: 5 of 30 leave (subtle): 1/20 missed.

## Door events vs MEVA ground truth (measured)

Clip: MEVA G420 school entrance, 5 min, 2018-03-11 12:00 (re-stamped). Tolerance ±4.0 s.

| Direction | GT | TP | FP | FN | Precision | Recall |
|---|---|---|---|---|---|---|
| in | 42 | 38 | 0 | 4 | 1.000 | 0.905 |
| out | 2 | 2 | 2 | 0 | 0.500 | 1.000 |

## Door crossing hysteresis sweep (measured)

`door_min_frames` = frames a track must stay on the new side before a crossing counts (5 fps door sampling); track buffer = how long ByteTrack keeps a lost track; chosen on the exits clip only. Both annotated MEVA G420 clips: busy arrival slot (entries) and the 11:15 slot (42 exits).

| door_min_frames | Track buffer s | Det. threshold | Clip | In GT | In P | In R | Out GT | Out P | Out R |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2.0 | 0.4 | G420_busy | 42 | 0.976 | 0.952 | 2 | 0.286 | 1.000 |
| 1 | 2.0 | 0.4 | G420_exits | 0 | 0.000 | — | 41 | 0.791 | 0.829 |
| 2 | 2.0 | 0.4 | G420_busy | 42 | 1.000 | 0.905 | 2 | 0.500 | 1.000 |
| 2 | 2.0 | 0.4 | G420_exits | 0 | 0.000 | — | 41 | 0.912 | 0.756 |
| 3 | 2.0 | 0.4 | G420_busy | 42 | 1.000 | 0.810 | 2 | 0.667 | 1.000 |
| 3 | 2.0 | 0.4 | G420_exits | 0 | 0.000 | — | 41 | 0.900 | 0.659 |
| 5 | 2.0 | 0.4 | G420_busy | 42 | 1.000 | 0.786 | 2 | 1.000 | 1.000 |
| 5 | 2.0 | 0.4 | G420_exits | 0 | 0.000 | — | 41 | 0.926 | 0.610 |
| 2 | 4.0 | 0.4 | G420_busy | 42 | 1.000 | 0.905 | 2 | 0.500 | 1.000 |
| 2 | 4.0 | 0.4 | G420_exits | 0 | 0.000 | — | 41 | 0.912 | 0.756 |
| 3 | 4.0 | 0.4 | G420_busy | 42 | 1.000 | 0.810 | 2 | 0.667 | 1.000 |
| 3 | 4.0 | 0.4 | G420_exits | 0 | 0.000 | — | 41 | 0.900 | 0.659 |
| 2 | 2.0 | 0.3 | G420_busy | 42 | 1.000 | 0.905 | 2 | 0.500 | 1.000 |
| 2 | 2.0 | 0.3 | G420_exits | 0 | 0.000 | — | 41 | 0.917 | 0.805 |
| 3 | 2.0 | 0.3 | G420_busy | 42 | 1.000 | 0.810 | 2 | 0.667 | 1.000 |
| 3 | 2.0 | 0.3 | G420_exits | 0 | 0.000 | — | 41 | 0.914 | 0.780 |
| 2 | 4.0 | 0.3 | G420_busy | 42 | 1.000 | 0.905 | 2 | 0.500 | 1.000 |
| 2 | 4.0 | 0.3 | G420_exits | 0 | 0.000 | — | 41 | 0.917 | 0.805 |
| 3 | 4.0 | 0.3 | G420_busy | 42 | 1.000 | 0.810 | 2 | 0.667 | 1.000 |
| 3 | 4.0 | 0.3 | G420_exits | 0 | 0.000 | — | 41 | 0.914 | 0.780 |
| 5 | 4.0 | 0.3 | G420_busy | 42 | 1.000 | 0.786 | 2 | 1.000 | 1.000 |
| 5 | 4.0 | 0.3 | G420_exits | 0 | 0.000 | — | 41 | 0.931 | 0.659 |

## Robustness curves (measured)

Run with the CUDA provider for turnaround, so no fps column: edge CPU throughput is the benchmark below.

| Variant | Door P (any) | Door R (any) | Count MAE |
|---|---|---|---|
| 1080p | 1.000 | 0.932 | 0.914 |
| 720p | 1.000 | 0.955 | 0.887 |
| 360p | 1.000 | 0.932 | 0.901 |
| 720p_crf40 | 1.000 | 0.864 | 0.901 |
| 720p_lowlight | 0.951 | 0.886 | 0.722 |

## Bandwidth (measured from the edge outbox)

| Camera | Packets | Whisper mean B | Whisper KB/h | Observed KB/h (with Normal-tier thumbnails) |
|---|---|---|---|---|
| CAM-DOOR | 36 | 301.200 | 17.650 | 52.370 |
| CAM-ROOM | 24 | 288.900 | 16.930 | 31.250 |
| CAM-LAB | 1 | 321.000 | 18.810 | 18.810 |

## Edge runs (measured)

| Centre | Camera | Clip | Frames | fps | Detector provider | Packets | Unavailable modules |
|---|---|---|---|---|---|---|---|
| TC0421 | CAM-DOOR | G420_busy | 1501 | 5.13 | CPUExecutionProvider | 6 | — |
| TC0421 | CAM-ROOM | G421_room | 301 | 17.85 | CUDAExecutionProvider | 6 | — |
| TC0777 | CAM-DOOR | R4 | 1501 | 42.03 | CUDAExecutionProvider | 6 | — |
| TC0777 | CAM-DOOR | R4 | 1501 | 42.13 | CUDAExecutionProvider | 6 | — |
| TC0555 | CAM-ROOM | G421_room | 301 | 18.52 | CUDAExecutionProvider | 6 | — |
| TC0612 | CAM-ROOM | R6 | 301 | 34.21 | CUDAExecutionProvider | 6 | — |
| TC0198 | CAM-LAB | lab | 23 | 13.26 | CUDAExecutionProvider | 1 | — |

## Edge CPU throughput (measured)

Door camera, RF-DETR Nano 384, ByteTrack, all integrity checks, ONNX Runtime **CPU**: **4.99 processed frames/s** over 301 frames on the hardware below (PROMPT D1 target ≥ 1 fps per camera). Scenario runs above may use the CUDA provider for turnaround; the graph and outputs are the same.

## Hardware

Intel(R) Xeon(R) CPU @ 2.00GHz · 4 logical CPUs · ONNX Runtime CPU · Linux-6.18.55+-x86_64-with-glibc2.39

## Known limits

- MEVA is US school footage with adult actors; Indian skilling-centre footage (own recordings) will be evaluated with the same scripts and reported separately.
- Per-frame count ground truth on MEVA covers annotated actors; on the door camera that is effectively everyone in view, on the busy lobby it is not, so lobby MAE is not reported.
- The computer-lab clip (Wikimedia Commons, 11 s) yields one Whisper packet: the TC0198 run only checks that the head model, asset zones and screen-on path run end to end. Asset rules (S1 OAI, S2 identity) are evaluated by the R7/R8 simulations until a longer lab recording (own footage) exists.
- Simulated scenarios inherit the measured detector noise but not every real-world failure mode (e.g. occlusion bursts at the door).
