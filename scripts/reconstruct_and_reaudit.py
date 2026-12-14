"""P4a: reconstruct repaired chains from v2 batch JSONL and re-audit them
with AuditorV2 — the authoritative post-repair violation measurement.

Reconstruction mapping (documented for the manuscript):
- mode/purpose prose -> survey codes via inverse of the runner's KB
  (case-insensitive; unknown -> 97 Other).
- "TAZ<digits>" -> admin zone code; "TAZ_EXTERNAL"/unknown -> NaN.
- dest place type from purpose: Return Home->Home(1); Return to Work /
  Commute to Work->Workplace(2); School->School(3); else Other(97).
  dep place type = previous trip's dest type; first trip = Home iff the
  repaired chain string starts with "H".
- Repaired trips are single-leg by construction (n_legs=1, no leg times)
  -> T3 not applicable; K-family uses the clock window + 5 min slack.
- Distances recomputed from zones_canonical_v2 with the P1b model
  (basis, provable lower bound), so K/L flags stay sound.

Usage: python reconstruct_and_reaudit.py --model gpt-4o
Outputs:
  data/03_processed/reaudit_repaired_{model}.csv   per-person before/after
  outputs/reports/p4a_reaudit_{model}_{YYYYMMDD}.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from auditor_v2 import AuditorV2, load_axioms
# Keep analysis independent of the OpenAI client imported by the inference
# runner.  These are the exact frozen dictionaries used in
# run_repair_batch_v2.py; duplicating them here lets the archived outputs be
# audited on a machine without the inference SDK installed.
MODE_PROSE = {1: "Walk", 2: "Private Car", 3: "City Bus", 4: "Express Bus",
              5: "Other Bus", 7: "Subway/Metro", 8: "Train", 9: "KTX/SRT",
              10: "Taxi", 11: "Truck", 12: "Bicycle", 13: "Motorcycle",
              14: "E-Kickboard", 15: "Wheelchair", 16: "Airplane", 17: "Ship",
              97: "Other"}
PURPOSE_PROSE = {1: "Return Home", 2: "Return to Work", 3: "Commute to Work",
                 4: "School", 5: "Academy/Cram School", 6: "Business/Work-Related",
                 7: "Shopping", 8: "Leisure/Tourism", 9: "Dining",
                 10: "Visit Family/Friends", 11: "Medical/Hospital",
                 12: "Pick-up / Drop-off", 97: "Other"}

ROOT = Path(__file__).resolve().parent.parent
INTER = ROOT / "data" / "02_intermediate"
PROC = ROOT / "data" / "03_processed"
CIRCUITY_MID = 1.2
INTRAZONAL_RADIUS_SHARE = 0.5

MODE_CODE = {v.lower(): k for k, v in MODE_PROSE.items()}
PURPOSE_CODE = {v.lower(): k for k, v in PURPOSE_PROSE.items()}
PURPOSE_TO_PLACE = {1: 1, 2: 2, 3: 2, 4: 3}


def parse_time(s: str) -> float:
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(s).strip())
    return float(int(m.group(1)) * 60 + int(m.group(2))) if m else np.nan


def parse_taz(s: str) -> float:
    m = re.match(r"^TAZ(\d+)$", str(s).strip())
    return float(m.group(1)) if m else np.nan


def to_code(name: str, kb: dict, default: int = 97) -> int:
    key = str(name).strip().lower()
    if key in kb:
        return kb[key]
    for k, v in kb.items():
        if k in key or key in k:
            return v
    return default


def load_records(model: str) -> list[dict]:
    recs: dict[int, dict] = {}
    for f in sorted(PROC.glob(f"batch_repaired_v2_{model}_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("status") == "ok":
                recs[r["person_id"]] = r  # last completed wins
    return list(recs.values())


def reconstruct(recs: list[dict], persons: pd.DataFrame, zones: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in recs:
        chain = str(r.get("repaired_chain", ""))
        prev_place = 1 if chain.strip().startswith("H") else 97
        for seq, t in enumerate(r.get("repaired_trips", []), start=1):
            purpose = to_code(t.get("purpose", ""), PURPOSE_CODE)
            dest_place = PURPOSE_TO_PLACE.get(purpose, 97)
            rows.append(dict(
                idx=r["person_id"], fid=r["person_id"] * 100 + seq, th_seq=seq,
                dep_min=parse_time(t.get("departure", "")),
                arr_min=parse_time(t.get("arrival", "")),
                main_mode_code=to_code(t.get("mode", ""), MODE_CODE),
                purpose=purpose,
                dep_zone_admin=parse_taz(t.get("origin_taz", "")),
                dest_zone_admin=parse_taz(t.get("dest_taz", "")),
                dep_place_type=prev_place, dest_place_type=dest_place,
                n_legs=1, legsum_tt_min=np.nan, any_tt_censored=False,
            ))
            prev_place = dest_place
    t = pd.DataFrame(rows).sort_values(["idx", "th_seq"]).reset_index(drop=True)
    t["window_min"] = t["arr_min"] - t["dep_min"]
    t["age"] = t["idx"].map(persons.set_index("idx")["SQ3_1"])
    t["dwell_min"] = t.groupby("idx", sort=False)["dep_min"].shift(-1) - t["arr_min"]

    z = zones.set_index("Code")
    dep = t["dep_zone_admin"].where(t["dep_zone_admin"].isin(z.index))
    dst = t["dest_zone_admin"].where(t["dest_zone_admin"].isin(z.index))
    both = dep.notna() & dst.notna()
    same = both & (dep == dst)
    t["dist_basis"] = np.select([~both, same], ["external", "intrazonal"], default="interzonal")
    eu = np.sqrt((dst.map(z["X"]) - dep.map(z["X"])) ** 2 + (dst.map(z["Y"]) - dep.map(z["Y"])) ** 2)
    r_o = np.sqrt(dep.map(z["Area"]) / np.pi)
    r_d = np.sqrt(dst.map(z["Area"]) / np.pi)
    lb = (eu - r_o - r_d).clip(lower=0)
    t["dist_lower_bound_m"] = np.select(
        [t["dist_basis"] == "interzonal", t["dist_basis"] == "intrazonal"], [lb, 0.0], default=np.nan)
    t["dist_est_mid_m"] = np.select(
        [t["dist_basis"] == "interzonal", t["dist_basis"] == "intrazonal"],
        [eu * CIRCUITY_MID, INTRAZONAL_RADIUS_SHARE * np.sqrt(dep.map(z["Area"]) / np.pi)],
        default=np.nan)
    return t


def audit(t: pd.DataFrame, persons: pd.DataFrame, zones: pd.DataFrame) -> pd.DataFrame:
    aud = AuditorV2(load_axioms())
    t = t.copy()
    t["k1"], t["k2"], t["k3"] = aud.flag_k1(t), aud.flag_k2(t), aud.flag_k3(t)
    t["b1"], t["b2"] = aud.flag_b1_b2(t)
    t["t3"] = aud.flag_t3(t)
    t["l1"], t["l2"] = aud.flag_l1(t, zones), aud.flag_l2(t)
    cols = ["k1", "k2", "k3", "b1", "b2", "t3", "l1", "l2"]
    p = t.groupby("idx")[cols].sum().astype(int)
    p.columns = [f"n_{c}" for c in cols]
    p["b3_viol"] = aud.flag_b3(t).reindex(p.index, fill_value=False)
    p["b4_viol"] = aud.flag_b4(t).reindex(p.index, fill_value=False)
    p["l3_viol"] = aud.flag_l3(t).reindex(p.index, fill_value=False)
    p["total_violations"] = p[[f"n_{c}" for c in cols]].sum(axis=1) + \
        p[["b3_viol", "b4_viol", "l3_viol"]].sum(axis=1).astype(int)
    return p.reset_index()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    args = ap.parse_args()

    persons = pd.read_csv(INTER / "persons_canonical_v2.csv")
    zones = pd.read_csv(INTER / "zones_canonical_v2.csv")
    before = pd.read_csv(PROC / "full_audit_results_v2.csv")
    orig_trips = pd.read_csv(PROC / "trip_flags_v2.csv")

    recs = load_records(args.model)
    print(f"[load] {len(recs)} repaired persons for {args.model}")
    t = reconstruct(recs, persons, zones)
    after = audit(t, persons, zones)

    m = before[before["is_broken"]][["idx", "total_violations", "n_trips"]].rename(
        columns={"total_violations": "viol_before", "n_trips": "trips_before"}).merge(
        after.rename(columns={"total_violations": "viol_after"}), on="idx", how="inner")
    m["fixed"] = m["viol_after"] == 0
    n_trips_after = t.groupby("idx")["fid"].size()
    m["trips_after"] = m["idx"].map(n_trips_after)

    stamp = datetime.now().strftime("%Y%m%d")
    out_csv = PROC / f"reaudit_repaired_{args.model}.csv"
    m.to_csv(out_csv, index=False)

    # mode-share preview: repaired trips vs original broken-person trips vs clean cohort
    clean_idx = set(before.loc[~before["is_broken"], "idx"])
    def walk_share(df, modecol): return (df[modecol] == 1).mean() * 100
    ws_clean = walk_share(orig_trips[orig_trips["idx"].isin(clean_idx)], "main_mode_code")
    ws_broken_before = walk_share(orig_trips[~orig_trips["idx"].isin(clean_idx)], "main_mode_code")
    ws_after = walk_share(t, "main_mode_code")

    resid = {c: int(after[c].sum()) for c in after.columns if c.startswith("n_")}
    resid.update({c: int(after[c].sum()) for c in ("b3_viol", "b4_viol", "l3_viol")})
    lines = [
        f"# P4a Re-Audit Report — {args.model} (v2 repairs)",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/reconstruct_and_reaudit.py",
        "",
        f"- Repaired persons re-audited: {len(m)} (of 1,313 broken)",
        f"- FULLY FIXED (0 residual violations): {int(m['fixed'].sum())} ({m['fixed'].mean()*100:.1f}%)",
        f"- Violation events: {int(m['viol_before'].sum())} before -> {int(m['viol_after'].sum())} after "
        f"({(1 - m['viol_after'].sum()/m['viol_before'].sum())*100:.1f}% resolved)",
        f"- Residual events by axiom: {resid}",
        f"- Trips per person: {m['trips_before'].mean():.2f} before -> {m['trips_after'].mean():.2f} after",
        f"- Walk share preview: clean cohort {ws_clean:.1f}% | broken-before {ws_broken_before:.1f}% | repaired {ws_after:.1f}%",
        "",
        "Notes: repaired chains are single-leg by construction (T3 n/a);",
        "K/L flags recomputed on the P1b provable-bound distance model;",
        "DC excluded (person-level, unchanged semantics). Authoritative",
        "for P4 benchmarking; feeds publication metrics v2.",
        f"Per-person table: {out_csv.name}",
    ]
    rep = ROOT / "outputs" / "reports" / f"p4a_reaudit_{args.model}_{stamp}.md"
    rep.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[3:12]))
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
