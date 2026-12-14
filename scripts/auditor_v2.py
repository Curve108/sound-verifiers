"""Auditor v2 — manifest=code parity on the canonical v2 data layer.

Executes the axiom manifest (data/02_intermediate/axioms_literature.yaml
v1.1) against data/02_intermediate/*_canonical_v2.csv + trips_distance_v2.csv.

Scope decisions (P0.2, user-approved 2026-07-03; details in
docs/methodology/axiom_column_contract.md and the freeze report):
- K-family flags use the PROVABLE speed lower bound:
  dist_lower_bound_m / (60 * max(window_min + 5, legsum_tt_min)).
  Clock rounding (5-min grid) is absorbed by the +5; reported leg times
  give the alternative time upper bound. External-basis trips waived.
- K3 mode family = automobiles per manifest ("private automobile"):
  {2 Car/Van, 10 Taxi, 11 Cargo, 13 Motorcycle}. Buses/rail out of scope.
- K4 DROPPED: untestable at centroid resolution (P0.2(c)).
- T1/T2 DROPPED: the survey records no per-transfer wait times. T3 is
  implemented in aggregate: transfer residual (window - leg-time sum)
  must not exceed 30 min per transfer; +10 min rounding slack; trips
  with a censored leg time waived.
- B-family thresholds applied manifest-literal (as v1); the +/-5-min
  clock rounding is a documented caveat, revisited in P4 robustness.
  B3 uses the provable daily lower bound sum(max(window-5, 0)).
- L1 flags only when zone codes mismatch AND the edge-corrected
  displacement lower bound exceeds the 500 m tolerance.
- L3 per manifest: first-trip origin zone == last-trip destination zone;
  waived for persons with any external-endpoint trip.
- DC (infant-guardian): trip-level exact match on the manifest's
  fields_must_match against any candidate guardian (age >= 18);
  person-level flag, EXCLUDED from event totals (as in v1).

Outputs:
  data/03_processed/trip_flags_v2.csv        per-trip axiom flags
  data/03_processed/full_audit_results_v2.csv per-person summary
  outputs/reports/audit_v2_freeze_<YYYYMMDD>.md  freeze + diff vs v1
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import yaml

# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
INTER = ROOT / "data" / "02_intermediate"
AXIOM_YAML = INTER / "axioms_literature.yaml"
TRIPS_CSV = INTER / "trips_canonical_v2.csv"
LEGS_CSV = INTER / "trip_legs_v2.csv"
DIST_CSV = INTER / "trips_distance_v2.csv"
PERSONS_CSV = INTER / "persons_canonical_v2.csv"
ZONES_CSV = INTER / "zones_canonical_v2.csv"
OLD_AUDIT_CSV = ROOT / "data" / "03_processed" / "full_audit_results.csv"

OUT_TRIP = ROOT / "data" / "03_processed" / "trip_flags_v2.csv"
OUT_PERSON = ROOT / "data" / "03_processed" / "full_audit_results_v2.csv"
STAMP = datetime.now().strftime("%Y%m%d")
REPORT_PATH = ROOT / "outputs" / "reports" / f"audit_v2_freeze_{STAMP}.md"

CLOCK_SLACK_MIN = 5.0        # 5-min recording grid, one-sided
T3_ROUNDING_SLACK_MIN = 10.0
ELDERLY_AGE_MIN = 65         # manifest note: elderly = >=65 yr
K3_MODES = {2, 10, 13, 11}   # Car/Van, Taxi, Motorcycle, Cargo
WALK_MODE = 1
AGE_COL = "SQ3_1"


def load_axioms() -> dict:
    return yaml.safe_load(AXIOM_YAML.read_text(encoding="utf-8"))


class AuditorV2:
    """Trip- and person-level axiom flags on the canonical v2 tables."""

    def __init__(self, axioms: dict) -> None:
        self.K = axioms["kinematic"]
        self.B = axioms["behavioral"]
        self.T = axioms["transfer_logic"]
        self.LC = axioms["logical_continuity"]
        self.DC = axioms["demographic_coupling"]["infant_guardian_rule"]

    # ---------------- kinematic ----------------
    @staticmethod
    def speed_lower_bound(t: pd.DataFrame) -> pd.Series:
        """Provable m/s lower bound; NaN where unverifiable."""
        time_upper_min = np.maximum(t["window_min"] + CLOCK_SLACK_MIN,
                                    t["legsum_tt_min"].fillna(0.0))
        ok = (t["dist_basis"] != "external") & (time_upper_min > 0)
        sp = t["dist_lower_bound_m"] / (time_upper_min * 60.0)
        return sp.where(ok)

    def flag_k1(self, t: pd.DataFrame) -> pd.Series:
        sp = self.speed_lower_bound(t)
        walk = (t["main_mode_code"] == WALK_MODE) & (t["n_legs"] == 1)
        return (walk & (sp > self.K["walk_speed_max"]["value"])).fillna(False)

    def flag_k2(self, t: pd.DataFrame) -> pd.Series:
        sp = self.speed_lower_bound(t)
        walk = (t["main_mode_code"] == WALK_MODE) & (t["n_legs"] == 1)
        elderly = t["age"] >= ELDERLY_AGE_MIN
        exceed = sp > self.K["walk_speed_elderly_max"]["value"]
        return (walk & elderly & exceed & ~self.flag_k1(t)).fillna(False)

    def flag_k3(self, t: pd.DataFrame) -> pd.Series:
        sp = self.speed_lower_bound(t)
        auto = t["main_mode_code"].isin(K3_MODES) & (t["n_legs"] == 1)
        return (auto & (sp > self.K["auto_speed_max"]["value"])).fillna(False)

    # ---------------- behavioral ----------------
    def flag_b1_b2(self, t: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
        dwell = t["dwell_min"].fillna(9999)  # last trip of day exempt (v1 parity)
        not_home = t["dest_place_type"] != 1
        is_work = t["dest_place_type"] == 2
        b1 = is_work & not_home & (dwell < self.B["min_duration_work"]["value"]) & (dwell >= 0)
        b2 = (~is_work) & not_home & (dwell < self.B["min_duration_general"]["value"]) & (dwell >= 0)
        return b1.fillna(False), b2.fillna(False)

    def flag_b3(self, t: pd.DataFrame) -> pd.Series:
        daily_lb = (t["window_min"] - CLOCK_SLACK_MIN).clip(lower=0).groupby(t["idx"]).sum()
        return daily_lb > self.B["max_daily_travel_time"]["value"]

    def flag_b4(self, t: pd.DataFrame) -> pd.Series:
        return t.groupby("idx")["fid"].size() > self.B["max_daily_trips"]["value"]

    # ---------------- transfer logic ----------------
    def flag_t3(self, t: pd.DataFrame) -> pd.Series:
        multi = (t["n_legs"] >= 2) & ~t["any_tt_censored"].fillna(False)
        residual = t["window_min"] - t["legsum_tt_min"]
        limit = (self.T["max_transfer_any"]["value"] * (t["n_legs"] - 1)
                 + T3_ROUNDING_SLACK_MIN)
        return (multi & (residual > limit)).fillna(False)

    # ---------------- logical continuity ----------------
    def flag_l1(self, t: pd.DataFrame, zones: pd.DataFrame) -> pd.Series:
        z = zones.set_index("Code")
        g = t.groupby("idx", sort=False)
        prev_dest = g["dest_zone_admin"].shift(1)
        first = g.cumcount() == 0
        mismatch = (~first) & prev_dest.notna() & t["dep_zone_admin"].notna() \
                   & (t["dep_zone_admin"] != prev_dest)
        xo = prev_dest.map(z["X"]); yo = prev_dest.map(z["Y"])
        xd = t["dep_zone_admin"].map(z["X"]); yd = t["dep_zone_admin"].map(z["Y"])
        r1 = np.sqrt(prev_dest.map(z["Area"]) / np.pi)
        r2 = np.sqrt(t["dep_zone_admin"].map(z["Area"]) / np.pi)
        disp_lb = (np.sqrt((xd - xo) ** 2 + (yd - yo) ** 2) - r1 - r2).clip(lower=0)
        tol = self.LC["spatiotemporal_continuity"]["tolerance_distance"]
        # both zones must resolve in Zones.xlsx for a provable flag
        return (mismatch & (disp_lb > tol)).fillna(False)

    def flag_l2(self, t: pd.DataFrame) -> pd.Series:
        g = t.groupby("idx", sort=False)
        prev_arr = g["arr_min"].shift(1)
        first = g.cumcount() == 0
        return ((~first) & (t["dep_min"] < prev_arr)).fillna(False)

    def flag_l3(self, t: pd.DataFrame) -> pd.Series:
        """Person-level: open tour (first origin zone != last dest zone).
        Waived for persons with any external-endpoint trip (manifest scope:
        internal-Daejeon personas only)."""
        s = t.sort_values(["idx", "th_seq"])
        first = s.groupby("idx").first()
        last = s.groupby("idx").last()
        has_external = (s["dist_basis"] == "external").groupby(s["idx"]).any()
        open_tour = first["dep_zone_admin"] != last["dest_zone_admin"]
        return open_tour & ~has_external

    # ---------------- demographic coupling ----------------
    def flag_dc(self, t: pd.DataFrame, persons: pd.DataFrame) -> pd.Series:
        """Person-level infant flag: any trip by a child (age <= 5) with no
        exactly-matching trip by any candidate guardian (age >= 18).
        Match fields per manifest: origin zone, destination zone,
        departure time, arrival time, travel mode."""
        age = persons.set_index("idx")[AGE_COL]
        child_max = self.DC["age_threshold_child"]
        guard_min = self.DC["age_threshold_guardian"]
        t = t.assign(age=t["idx"].map(age))
        keys = ["dep_zone_admin", "dest_zone_admin", "dep_min", "arr_min", "main_mode_code"]
        guardians = t.loc[t["age"] >= guard_min, keys].drop_duplicates()
        guardians["guardian_present"] = True
        kids = t[t["age"] <= child_max].merge(guardians, on=keys, how="left")
        kids["guardian_present"] = kids["guardian_present"].notna() & kids["guardian_present"].eq(True)
        unmatched = kids.groupby("idx")["guardian_present"].apply(lambda s: (~s).any())
        return unmatched


# ------------------------------------------------------------------
# Assembly
# ------------------------------------------------------------------
def prepare() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    trips = pd.read_csv(TRIPS_CSV)
    dist = pd.read_csv(DIST_CSV)
    persons = pd.read_csv(PERSONS_CSV)
    zones = pd.read_csv(ZONES_CSV)
    t = trips.merge(dist, on="fid", how="left", validate="one_to_one")
    t = t.sort_values(["idx", "th_seq"]).reset_index(drop=True)
    t["age"] = t["idx"].map(persons.set_index("idx")["SQ3_1"])
    nxt = t.groupby("idx", sort=False)["dep_min"].shift(-1)
    t["dwell_min"] = nxt - t["arr_min"]
    return t, persons, zones


def run_audit() -> tuple[pd.DataFrame, pd.DataFrame]:
    aud = AuditorV2(load_axioms())
    t, persons, zones = prepare()

    t["k1"] = aud.flag_k1(t)
    t["k2"] = aud.flag_k2(t)
    t["k3"] = aud.flag_k3(t)
    t["b1"], t["b2"] = aud.flag_b1_b2(t)
    t["t3"] = aud.flag_t3(t)
    t["l1"] = aud.flag_l1(t, zones)
    t["l2"] = aud.flag_l2(t)

    per_trip_cols = ["k1", "k2", "k3", "b1", "b2", "t3", "l1", "l2"]
    p = t.groupby("idx")[per_trip_cols].sum().astype(int)
    p.columns = [f"n_{c}" for c in per_trip_cols]
    p["b3_viol"] = aud.flag_b3(t).reindex(p.index, fill_value=False)
    p["b4_viol"] = aud.flag_b4(t).reindex(p.index, fill_value=False)
    p["l3_viol"] = aud.flag_l3(t).reindex(p.index, fill_value=False)
    p["dc_infant_flag"] = aud.flag_dc(t, persons).reindex(p.index, fill_value=False)

    event_cols = [f"n_{c}" for c in per_trip_cols]
    p["total_violations"] = (p[event_cols].sum(axis=1)
                             + p[["b3_viol", "b4_viol", "l3_viol"]].sum(axis=1).astype(int))
    p["is_broken"] = p["total_violations"] > 0
    p["age"] = p.index.map(persons.set_index("idx")["SQ3_1"])
    p["n_trips"] = t.groupby("idx")["fid"].size()
    return t, p.reset_index()


# ------------------------------------------------------------------
# Freeze report + diff
# ------------------------------------------------------------------
def write_report(t: pd.DataFrame, p: pd.DataFrame) -> None:
    old = pd.read_csv(OLD_AUDIT_CSV)
    old = old.rename(columns={"person_id": "idx"})
    m = p.merge(old[["idx", "is_broken", "total_violations", "infant_flag"]],
                on="idx", suffixes=("_v2", "_v1"), how="outer", indicator=True)

    lines: List[str] = [
        "# Audit v2 Freeze Report",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/auditor_v2.py",
        "# Data: canonical v2 layer (see p1 intake + p1b distance reports)",
        "",
        "## Event totals (trip-level axioms)",
    ]
    for c in ["n_k1", "n_k2", "n_k3", "n_b1", "n_b2", "n_t3", "n_l1", "n_l2"]:
        lines.append(f"- {c}: {int(p[c].sum())} events across {(p[c] > 0).sum()} persons")
    lines += [
        "",
        "## Person-level axioms",
        f"- B3 daily travel > 240 min (provable lb): {int(p['b3_viol'].sum())} persons",
        f"- B4 > 12 trips: {int(p['b4_viol'].sum())} persons",
        f"- L3 open tour (external-waived): {int(p['l3_viol'].sum())} persons",
        f"- DC infant flag (excluded from totals): {int(p['dc_infant_flag'].sum())} persons (v1: {int(old['infant_flag'].sum())})",
        "",
        "## Broken set",
        f"- v2 broken persons: {int(p['is_broken'].sum())} / {len(p)} ({p['is_broken'].mean()*100:.1f}%)",
        f"- v2 total violation events: {int(p['total_violations'].sum())}",
        f"- v1 broken persons: {int(old['is_broken'].sum())} / {len(old)} ({old['is_broken'].mean()*100:.1f}%)",
        "",
        "## Diff vs v1 (data/03_processed/full_audit_results.csv)",
    ]
    both = m[m["_merge"] == "both"]
    ct = pd.crosstab(both["is_broken_v1"], both["is_broken_v2"])
    lines.append("Cross-tab (rows = v1 broken, cols = v2 broken):")
    lines.append("```")
    lines.append(ct.to_string())
    lines.append("```")
    left_broken = both[both["is_broken_v1"] & ~both["is_broken_v2"]]
    new_broken = both[~both["is_broken_v1"] & both["is_broken_v2"]]
    lines += [
        f"- Persons leaving the broken set (v1 broken -> v2 clean): {len(left_broken)}",
        f"- Persons newly broken (v1 clean -> v2 broken): {len(new_broken)}",
        "",
        "## Scope decisions in force",
        "- K4 dropped (untestable at centroid resolution) — P0.2(c).",
        "- T1/T2 dropped (per-transfer waits unobservable in this survey); T3 aggregate form.",
        "- K-family + L1 flag on provable lower bounds only.",
        "- Executed manifest: K1 K2 K3 | B1 B2 B3 B4 | T3 | L1 L2 L3 | DC = 12 of 15 declared axioms; 3 dropped with justification.",
        "",
        "## Outputs",
        f"- {OUT_TRIP.relative_to(ROOT)}",
        f"- {OUT_PERSON.relative_to(ROOT)}",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t, p = run_audit()
    OUT_TRIP.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(OUT_TRIP, index=False)
    p.to_csv(OUT_PERSON, index=False)
    write_report(t, p)
    print(f"v2 broken: {int(p['is_broken'].sum())}/{len(p)}; events {int(p['total_violations'].sum())}")
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
