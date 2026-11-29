"""H1 — event-level, anonymous attendance reconciliation.

Every check-in from the attendance log (face-auth / AEBAS, via the mock SIDH adapter) must be
explained by a physical door-entry event seen on CCTV. Nobody is identified: we only have
timestamps of check-ins and timestamps of anonymous line crossings.

Pure functions over plain numbers so the engine is testable without a DB. All times are unix
seconds. See docs/ARCHITECTURE.md §H1 for the signal definitions and weights.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.stats import betabinom, binom, poisson

# Defaults; every one is overridable through `Params` (cloud config / API query).
@dataclass
class Params:
    window_s: float = 300          # check-in ↔ entry must be within ±window_s
    burst_k: int = 10              # ≥ k check-ins ...
    burst_s: float = 60            # ... within s seconds = bulk marking
    leave_grace_s: float = 900     # ignore exits in the first/last 15 min of a session
    leave_frac: float = 0.1        # net departures ≥ 10 % of check-ins → checkin_then_leave, and they must also be
    exit_precision: float = 0.9    # improbable as false exits (Poisson test with the MEASURED exit precision, < alpha)
    inflation_frac: float = 0.8    # peak occupancy < 80 % of claimed → inflation
    ghost_occ: float = 0.5         # occupancy ≤ this around a check-in = empty room
    ghost_frac: float = 0.2
    unmatched_frac: float = 0.1    # minimum share of unmatched check-ins before flagging ...
    door_recall: float = 0.9       # ... and it must also be improbable given the MEASURED door recall
    alpha: float = 0.01            #     (binomial test: P(≥ k unmatched | n, miss = 1 − recall) < alpha)
    hours_gap_frac: float = 0.2
    min_coverage: float = 0.7      # occupancy samples must cover ≥ 70 % of session time
    sample_s: float = 60           # occupancy sample spacing in the cloud (Whisper = 60 s)
    # Per-camera door calibration (entries TP, FN) from an officer-counted arrival window and/or inspection days.
    # When set, missed-detection uncertainty is carried into the null (beta-binomial) instead of a point recall.
    door_calib: tuple[int, int] | None = None
    # Walk-out fusion: weaker door evidence (p < leave_alpha_fused) counts when the room camera independently shows a
    # sustained occupancy drop. Door errors and room-count errors are independent, so both agreeing is rare by chance.
    leave_alpha_fused: float = 0.1
    drop_min: float = 3.0          # occupancy drop (people) between the medians before / after the best split
    drop_side: int = 20            # samples on each side of the split (minutes)


# Weights of each signal in the 0–100 Integrity Score. Sum = 100.
WEIGHTS = {"unmatched_checkin": 35, "trainee_hours_gap": 25, "inflation": 15,
           "ghost_session": 10, "burst": 10, "checkin_then_leave": 5}


def match_checkins(checkins, entries, window_s=300):
    """Hungarian matching of check-ins to door entries (one entry explains one check-in).

    Returns (matched_pairs, unmatched_checkin_indices).
    """
    checkins = np.asarray(checkins, float)
    entries = np.asarray(entries, float)
    if checkins.size == 0:
        return [], []
    if entries.size == 0:
        return [], list(range(len(checkins)))
    big = 1e9
    cost = np.abs(checkins[:, None] - entries[None, :])
    cost[cost > window_s] = big
    rows, cols = linear_sum_assignment(cost)
    pairs = [(int(r), int(c)) for r, c in zip(rows, cols) if cost[r, c] < big]
    matched = {r for r, _ in pairs}
    return pairs, [i for i in range(len(checkins)) if i not in matched]


def max_in_window(ts, span_s):
    """Largest number of timestamps inside any window of length span_s."""
    ts = np.sort(np.asarray(ts, float))
    if ts.size == 0:
        return 0
    right = np.searchsorted(ts, ts + span_s, side="right")
    return int((right - np.arange(ts.size)).max())


def _in_slots(t, slots):
    t = np.asarray(t, float)
    m = np.zeros(t.shape, bool)
    for s, e in slots:
        m |= (t >= s) & (t < e)
    return m


def unmatched_p_value(k: int, n: int, p: Params) -> float:
    """P(≥ k of n check-ins unmatched | everyone present), from missed door detections only."""
    if not n:
        return 1.0
    if p.door_calib:
        tp, fn = p.door_calib
        return float(betabinom.sf(k - 1, n, fn + 1, tp + 1))     # miss rate ~ Beta(FN + 1, TP + 1)
    return float(binom.sf(k - 1, n, 1 - p.door_recall))


def occupancy_drop(occ_t, occ, lo, hi, breaks, side=20) -> float:
    """Largest sustained fall in room occupancy inside [lo, hi): max over split points of median(before) − median(after),
    with ≥ `side` samples on each side, break slots excluded. Relative, so a per-camera count bias cancels."""
    t, o = np.asarray(occ_t, float), np.asarray(occ, float)
    if not t.size:
        return 0.0
    m = (t >= lo) & (t < hi) & ~_in_slots(t, breaks)
    o = o[m]
    if o.size < 2 * side:
        return 0.0
    return float(max(np.median(o[:k]) - np.median(o[k:]) for k in range(side, o.size - side + 1)))


def chronic_unmatched(sessions: list[tuple[int, int]], calib: tuple[int, int], alpha: float = 0.001,
                      min_sessions: int = 5, min_excess: float = 0.05) -> dict:
    """Centre-level H1: unmatched check-ins pooled over recent FULL-evidence sessions.

    sessions: (check-ins, unmatched) per session. calib: this door camera's (TP, FN) for entries. A centre that proxies
    3 of 30 every day is invisible in one session but accumulates evidence; the null carries the calibration's own
    uncertainty (beta-binomial), so a poorly calibrated camera cannot produce a confident flag. Stricter alpha than the
    session test because the window is re-tested every day.
    """
    n = sum(a for a, _ in sessions)
    k = sum(b for _, b in sessions)
    tp, fn = calib
    miss = (fn + 1) / (tp + fn + 2)
    pv = float(betabinom.sf(k - 1, n, fn + 1, tp + 1)) if n and k else 1.0
    share = k / n if n else 0.0
    flag = len(sessions) >= min_sessions and pv < alpha and share - miss >= min_excess
    return {"flag": flag, "sessions": len(sessions), "checkins": n, "unmatched": k, "p_value": round(pv, 6),
            "severity": min(1.0, max(0.0, share - miss) / max(1 - miss, 1e-9)),
            "detail": f"{k}/{n} check-ins over {len(sessions)} sessions had no door entry; this camera's calibrated "
                      f"miss rate explains ≈{miss * n:.0f} (calibration {tp + fn} entries; p={pv:.2g})"}


@dataclass
class Session:
    """One batch-session (a timetable day for one batch in one room)."""
    start: float
    end: float
    checkins: list[float]
    entries: list[float] = field(default_factory=list)   # door camera LineZone 'in'
    exits: list[float] = field(default_factory=list)     # door camera LineZone 'out'
    occ_t: list[float] = field(default_factory=list)     # occupancy sample times (room camera)
    occ: list[float] = field(default_factory=list)       # occupancy values
    breaks: list[tuple[float, float]] = field(default_factory=list)
    trainers: int = 1
    evidence_level: str = "FULL"  # FULL | REDUCED | INSUFFICIENT (from edge + cloud gap check)


def reconcile_session(s: Session, p: Params = Params()) -> dict:
    """Run every H1 signal on one session and return score, signals and evidence."""
    n = len(s.checkins)
    occ_t = np.asarray(s.occ_t, float)
    occ = np.asarray(s.occ, float)
    session_s = s.end - s.start
    break_s = sum(max(0, min(e, s.end) - max(b, s.start)) for b, e in s.breaks)
    teach_s = max(session_s - break_s, 1)

    # Coverage: silence is not compliance. Missing occupancy = data gap, not "OK".
    in_session = (occ_t >= s.start) & (occ_t < s.end) if occ_t.size else np.zeros(0, bool)
    coverage = min(1.0, in_session.sum() * p.sample_s / session_s) if session_s > 0 else 0.0
    ev = s.evidence_level
    if ev != "INSUFFICIENT" and coverage < p.min_coverage:
        ev = "INSUFFICIENT"
    has_door = ev == "FULL"

    signals: dict[str, dict] = {}

    # burst — needs only the check-in log, so it runs at every evidence level.
    peak_burst = max_in_window(s.checkins, p.burst_s)
    signals["burst"] = {"value": peak_burst, "flag": peak_burst >= p.burst_k,
                        "severity": min(1.0, peak_burst / max(n, 1)) if peak_burst >= p.burst_k else 0.0,
                        "detail": f"{peak_burst} check-ins within {p.burst_s:.0f} s (threshold {p.burst_k})"}

    result = {"checkins": n, "coverage": round(coverage, 3), "evidence_level": ev,
              "matched": [], "unmatched": []}

    if ev == "INSUFFICIENT":
        result.update(status="INSUFFICIENT_EVIDENCE", score=None, signals=signals,
                      unverified_trainee_hours=None,
                      reason="evidence insufficient (tamper, low quality or data gap)")
        return result

    if has_door:
        pairs, unmatched = match_checkins(s.checkins, s.entries, p.window_s)
        uf = len(unmatched) / n if n else 0.0
        k = len(unmatched)
        p_val = unmatched_p_value(k, n, p)
        # severity = unmatched share beyond what missed detections explain
        rec = (p.door_calib[0] + 1) / (sum(p.door_calib) + 2) if p.door_calib else p.door_recall
        excess = max(0.0, uf - (1 - rec)) / max(rec, 1e-9)
        signals["unmatched_checkin"] = {
            "value": k, "flag": uf >= p.unmatched_frac and k >= 2 and p_val < p.alpha,
            "severity": excess, "p_value": round(p_val, 5),
            "detail": f"{k}/{n} check-ins have no door entry within ±{p.window_s:.0f} s "
                      f"(expected ≤{(1 - rec) * n:.0f} from missed detections; p={p_val:.3g})"}
        result["matched"] = [[float(s.checkins[a]), float(s.entries[b])] for a, b in pairs]
        result["unmatched"] = [float(s.checkins[i]) for i in unmatched]

        # checkin_then_leave — anonymous, count-based: exits in the session interior that
        # are not balanced by re-entries, outside break slots.
        lo, hi = s.start + p.leave_grace_s, s.end - p.leave_grace_s
        ex = np.asarray(s.exits, float); en = np.asarray(s.entries, float)
        ex = ex[(ex >= lo) & (ex < hi) & ~_in_slots(ex, s.breaks)] if ex.size else ex
        en = en[(en >= lo) & (en < hi) & ~_in_slots(en, s.breaks)] if en.size else en
        departures = max(0, len(ex) - len(en))
        lf = departures / n if n else 0.0
        # honest explanation: false exits (measured precision) + re-entries the door camera missed (measured recall)
        lam = max(0.5, len(ex) * (1 - p.exit_precision) + len(en) * (1 - p.door_recall))
        p_leave = float(poisson.sf(departures - 1, lam)) if departures else 1.0
        drop = occupancy_drop(occ_t, occ, lo, hi, s.breaks, p.drop_side)
        door_alone = lf >= p.leave_frac and departures >= 2 and p_leave < p.alpha
        fused = departures >= 2 and p_leave < p.leave_alpha_fused and drop >= max(p.drop_min, 0.5 * departures)
        signals["checkin_then_leave"] = {"value": departures, "flag": door_alone or fused,
                                         "severity": min(1.0, max(lf, drop / n if n else 0.0)), "p_value": round(p_leave, 5),
                                         "occupancy_drop": round(drop, 1),
                                         "detail": f"{departures} net departures mid-session (not breaks); "
                                                   f"≈{lam:.1f} expected from door errors, p={p_leave:.3g}; "
                                                   f"room occupancy fell by {drop:.0f}"
                                                   + (" (door and room camera agree)" if fused and not door_alone else "")}

    # Occupancy-based signals (room camera; available at FULL and REDUCED).
    teach_mask = in_session & ~_in_slots(occ_t, s.breaks)
    trainee_occ = np.clip(occ[teach_mask] - s.trainers, 0, None) if occ.size else np.zeros(0)
    peak = float(np.percentile(trainee_occ, 95)) if trainee_occ.size else 0.0
    inf_ratio = peak / n if n else 1.0
    signals["inflation"] = {"value": round(peak, 1), "flag": n > 0 and inf_ratio < p.inflation_frac,
                            "severity": max(0.0, 1 - inf_ratio) if n else 0.0,
                            "detail": f"peak trainee occupancy {peak:.0f} vs {n} claimed"}

    ghosts = 0
    if occ.size:
        for c in s.checkins:
            near = (occ_t >= c - 120) & (occ_t <= c + 600)
            if near.any() and np.median(np.clip(occ[near] - s.trainers, 0, None)) <= p.ghost_occ:
                ghosts += 1
    gf = ghosts / n if n else 0.0
    signals["ghost_session"] = {"value": ghosts, "flag": gf > p.ghost_frac, "severity": gf,
                                "detail": f"{ghosts}/{n} check-ins while the room was empty"}

    # trainee-hours: claimed (check-ins × teaching time) vs area under the occupancy curve.
    claimed_h = n * teach_s / 3600
    observed_h = float(np.minimum(trainee_occ, n).sum() * p.sample_s / 3600) if trainee_occ.size else 0.0
    observed_h /= max(coverage, 1e-9)  # scale up for sampled coverage (coverage ≥ min_coverage here)
    observed_h = min(observed_h, claimed_h)
    gap = claimed_h - observed_h
    hf = gap / claimed_h if claimed_h else 0.0
    signals["trainee_hours_gap"] = {"value": round(gap, 2), "flag": hf > p.hours_gap_frac, "severity": hf,
                                    "detail": f"claimed {claimed_h:.1f} trainee-h, observed {observed_h:.1f} trainee-h"}

    # Integrity Score: 100 − Σ weight × severity, over the signals we could compute.
    # REDUCED evidence (no door camera) drops door-based signals and renormalises the rest.
    used = {k: WEIGHTS[k] for k in signals}
    total_w = sum(used.values())
    penalty = sum(used[k] * min(1.0, signals[k]["severity"]) for k in used) / total_w
    score = round(100 * (1 - penalty), 1)
    flagged = [k for k, v in signals.items() if v["flag"]]
    result.update(status="DISCREPANCY" if flagged else "CONSISTENT", score=score, signals=signals,
                  flags=flagged, claimed_trainee_hours=round(claimed_h, 2),
                  observed_trainee_hours=round(observed_h, 2),
                  unverified_trainee_hours=round(gap, 2))
    return result
