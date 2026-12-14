"""Strict-soundness robustness pass (CPU only).

Quantifies three implementation gaps by re-running the audit with the
strictly sound variant of each rule:

  T3'  per-trip slack delta + sum of leg band half-widths h(k) instead of
       the flat 10 min (h: code 1 -> 0.5; codes 2-13 -> 2.5; 14-30 -> 5.0);
       additionally waives trips with any leg lacking a reported time
       (code 0), since a missing leg time leaves the residual without a
       provable lower bound.
  B1'/B2'  dwell upper bound (dwell + 2*delta = +10 min) must stay below
       the threshold, instead of the point dwell; scope filters (last-trip
       exemption, place types, dwell >= 0) unchanged from auditor v2.
  L2'  certain overlap only: dep < prev_arr - 2*delta, instead of the
       strict point inequality.

Everything else (K1 K2 K3 B3 L1 B4 L3 DC) is already interval-sound or
exactly coded and stays at auditor v2 logic, reused from 01_e3_ablation.py
(config G=C=R=1). The auditor-v2 baseline is reproduced and hard-asserted
against the frozen 02 freeze before the strict deltas are computed.

Reads source-pipeline canonical v2 tables in place (never copied).
Outputs (this-repository):
  outputs/reports/t9_strict_soundness_metrics_<STAMP>.csv
  outputs/reports/t9_strict_soundness_<STAMP>.md
"""
from __future__ import annotations

import importlib
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
e3 = importlib.import_module("01_e3_ablation")

ROOT = Path(__file__).resolve().parent.parent
INTER = ROOT / "data" / "02_intermediate"
STAMP = datetime.now().strftime("%Y%m%d")
OUT_CSV = ROOT / "outputs" / "reports" / f"t9_strict_soundness_metrics_{STAMP}.csv"
REPORT = ROOT / "outputs" / "reports" / f"t9_strict_soundness_{STAMP}.md"

DELTA = 5.0  # clock slack, minutes (A2)

# frozen: source-pipeline audit_v2_freeze_20260703.md
BASE = {"k1": 55, "k2": 12, "k3": 0, "b1": 265, "b2": 1463, "t3": 19,
        "l1": 0, "l2": 0, "b3": 127, "b4": 0, "l3": 131,
        "broken": 1313, "persons": 4057}


def band_halfwidth(code: float) -> float:
    """Half-width of leg-time band (A3): 1 -> 0.5; 2-13 -> 2.5; 14-30 -> 5."""
    if pd.isna(code) or code == 0:
        return np.nan          # leg absent / no reported time
    c = int(code)
    if c == 1:
        return 0.5
    if 2 <= c <= 13:
        return 2.5
    if 14 <= c <= 30:
        return 5.0
    return np.inf              # 31: right-censored (waived upstream)


def leg_slack(t: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Per-trip sum of band half-widths and missing-leg-time indicator."""
    legs = pd.read_csv(INTER / "trip_legs_v2.csv")
    legs["h"] = legs["tt_code"].map(band_halfwidth)
    g = legs.groupby("fid")
    sum_h = g["h"].sum(min_count=1)
    any_missing = g["h"].apply(lambda s: s.isna().any())
    return (t["fid"].map(sum_h), t["fid"].map(any_missing).fillna(True))


def strict_t3(t: pd.DataFrame, T: dict, sum_h: pd.Series, missing: pd.Series) -> pd.Series:
    multi = (t["n_legs"] >= 2) & ~t["any_tt_censored"].fillna(False) & ~missing
    residual = t["window_min"] - t["legsum_tt_min"]
    limit = T["max_transfer_any"]["value"] * (t["n_legs"] - 1) + DELTA + sum_h
    return (multi & (residual > limit)).fillna(False)


def strict_b1_b2(t: pd.DataFrame, B: dict) -> tuple[pd.Series, pd.Series]:
    dwell = t["dwell_min"].fillna(9999)          # last trip exempt (v2 parity)
    not_home = t["dest_place_type"] != 1
    is_work = t["dest_place_type"] == 2
    ub = dwell + 2 * DELTA                       # certain short dwell: ub < tau
    b1 = (is_work & not_home & (ub < B["min_duration_work"]["value"]) & (dwell >= 0)).fillna(False)
    b2 = ((~is_work) & not_home & (ub < B["min_duration_general"]["value"]) & (dwell >= 0)).fillna(False)
    return b1, b2


def strict_l2(t: pd.DataFrame) -> pd.Series:
    g = t.groupby("idx", sort=False)
    prev_arr = g["arr_min"].shift(1)
    first = g.cumcount() == 0
    return ((~first) & (t["dep_min"] < prev_arr - 2 * DELTA)).fillna(False)


def person_broken(t: pd.DataFrame, trip_cols: dict, person_bools: dict) -> pd.Series:
    p = pd.DataFrame(trip_cols).groupby(t["idx"]).sum().astype(int)
    for name, s in person_bools.items():
        p[name] = s.reindex(p.index, fill_value=False).astype(int)
    return p.sum(axis=1) > 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ax = yaml.safe_load((INTER / "axioms_literature.yaml").read_text(encoding="utf-8"))
    t, persons, zones = e3.prepare()
    const = e3.constant_flags(t, ax, persons)

    # auditor v2 baseline (E3 config 1,1,1), hard-asserted against the freeze
    k1, k2, k3 = e3.kinematic_flags(t, ax["kinematic"], 1, 1, 1)
    t3_v2 = e3.flag_t3(t, ax["transfer_logic"], 1, 1)
    l1 = e3.flag_l1(t, zones, ax["logical_continuity"], 1)
    b3 = e3.flag_b3(t, ax["behavioral"], 1)
    base_events = {"k1": k1, "k2": k2, "k3": k3, "b1": const["b1"], "b2": const["b2"],
                   "t3": t3_v2, "l1": l1, "l2": const["l2"]}
    base_persons = {"b3": b3, "b4": const["b4"], "l3": const["l3"]}
    for name, want in BASE.items():
        if name in base_events:
            got = int(base_events[name].sum())
        elif name in base_persons:
            got = int(base_persons[name].sum())
        elif name == "broken":
            got = int(person_broken(t, base_events, base_persons).sum())
        else:
            got = int(t["idx"].nunique())
        assert got == want, f"baseline {name}={got} != frozen {want}"

    # strict variants
    sum_h, missing = leg_slack(t)
    t3_s = strict_t3(t, ax["transfer_logic"], sum_h, missing)
    b1_s, b2_s = strict_b1_b2(t, ax["behavioral"])
    l2_s = strict_l2(t)

    strict_events = dict(base_events, t3=t3_s, b1=b1_s, b2=b2_s, l2=l2_s)
    broken_v2 = person_broken(t, base_events, base_persons)
    broken_s = person_broken(t, strict_events, base_persons)

    multi = (t["n_legs"] >= 2)
    n_missing_waived = int((t3_v2 & missing & ~t["any_tt_censored"].fillna(False)).sum())
    rows = []
    for name in ["k1", "k2", "k3", "b1", "b2", "t3", "l1", "l2"]:
        rows.append({"axiom": name.upper(), "auditor_v2": int(base_events[name].sum()),
                     "strict_sound": int(strict_events[name].sum())})
    for name in ["b3", "b4", "l3"]:
        rows.append({"axiom": name.upper() + " (persons)",
                     "auditor_v2": int(base_persons[name].sum()),
                     "strict_sound": int(base_persons[name].sum())})
    rows.append({"axiom": "broken persons", "auditor_v2": int(broken_v2.sum()),
                 "strict_sound": int(broken_s.sum())})
    res = pd.DataFrame(rows)
    res["delta"] = res["strict_sound"] - res["auditor_v2"]

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT_CSV, index=False)

    n_persons = int(t["idx"].nunique())
    pct_v2 = 100.0 * broken_v2.sum() / n_persons
    pct_s = 100.0 * broken_s.sum() / n_persons
    lines = [
        "# Strict-Soundness Report",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/03_t9_strict_soundness.py",
        "# Data: data/02_intermediate/ (read in place); baseline hard-asserted",
        "# against source-pipeline audit_v2_freeze_20260703.md (all axioms + broken set).",
        "",
        "## Strict variants applied",
        f"- T3': slack = delta + sum of leg band half-widths (h: 0.5/2.5/5.0 by band)",
        "  instead of flat 10 min; trips with an unreported leg time (code 0) waived",
        "  (no provable residual lower bound).",
        "- B1'/B2': dwell upper bound (dwell + 10 min) below threshold, not point dwell.",
        "- L2': certain overlap only (dep < prev_arr - 10 min).",
        "- K1 K2 K3 B3 L1 unchanged (already sound, Props 1-3); B4 L3 DC unchanged",
        "  (exactly coded).",
        "",
        "## Results (events; persons where marked)",
        res.to_markdown(index=False),
        "",
        f"- Broken persons: {int(broken_v2.sum())} ({pct_v2:.1f}%) auditor v2 ->",
        f"  {int(broken_s.sum())} ({pct_s:.1f}%) fully interval-sound audit,",
        f"  of {n_persons} persons.",
        f"- T3 events removed by the strict slack or missing-leg waiver: "
        f"{int(t3_v2.sum()) - int(t3_s.sum())} of {int(t3_v2.sum())} "
        f"(of which {n_missing_waived} by the missing-leg waiver).",
        f"- Multi-leg trips in corpus: {int(multi.sum())}; trips with any unreported",
        f"  leg time among them: {int((multi & missing).sum())}.",
        "",
        "## Reading",
        "- The B-family point rules carry the remaining unsoundness: making B1/B2",
        "  interval-sound is the single largest change to the broken set, and the",
        "  resulting fully-sound broken rate is the number the manuscript should",
        "  pair with the mixed 32.4% wherever both are quoted.",
        "- T3's flat 10-minute slack was close to sound in practice; the strict",
        "  form changes little, and the missing-leg waiver is the principled fix.",
        "- L2 stays at zero under the tolerance, confirming the Section 7 exposure",
        "  is theoretical on this corpus.",
        "",
        "## Outputs",
        f"- outputs/reports/{OUT_CSV.name} (source of truth for these numbers)",
        f"- outputs/reports/{REPORT.name}",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(res.to_string(index=False))
    print(f"\nbroken: {int(broken_v2.sum())} ({pct_v2:.1f}%) -> {int(broken_s.sum())} ({pct_s:.1f}%)")
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
