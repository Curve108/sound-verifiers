"""Unit tests for auditor_v2.AuditorV2 — one violating and one clean case
per implemented axiom, on hand-built fixtures. Run: python test_auditor_v2.py
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from auditor_v2 import AuditorV2, load_axioms

AUD = AuditorV2(load_axioms())
PASSES: list[str] = []


def check(name: str, cond: bool) -> None:
    if not cond:
        raise AssertionError(f"FAIL: {name}")
    PASSES.append(name)


def trip_row(**kw) -> dict:
    base = dict(idx=1, fid=1, th_seq=1, main_mode_code=1, n_legs=1,
                window_min=10.0, legsum_tt_min=10.0, any_tt_censored=False,
                dist_basis="interzonal", dist_lower_bound_m=500.0,
                dep_zone_admin=1.0, dest_zone_admin=2.0,
                dep_place_type=1, dest_place_type=97,
                dep_min=480.0, arr_min=490.0, age=40.0, dwell_min=60.0)
    base.update(kw)
    return base


# ---------------- K1 ----------------
# 3,000 m provable in <=15 min upper bound -> 3.33 m/s walk: flag.
t = pd.DataFrame([trip_row(dist_lower_bound_m=3000.0, window_min=10.0, legsum_tt_min=10.0),
                  trip_row(fid=2, dist_lower_bound_m=500.0)])
f = AUD.flag_k1(t)
check("K1 flags provable fast walk", bool(f.iloc[0]))
check("K1 passes plausible walk (500m/15min ub = 0.56 m/s)", not f.iloc[1])
# time upper bound uses max(window+5, legsum): legsum 60 rescues a fast window
t2 = pd.DataFrame([trip_row(dist_lower_bound_m=3000.0, window_min=10.0, legsum_tt_min=60.0)])
check("K1 respects reported leg time as upper bound", not AUD.flag_k1(t2).iloc[0])
# external basis waived; multi-leg out of scope
t3 = pd.DataFrame([trip_row(dist_basis="external", dist_lower_bound_m=np.nan),
                   trip_row(fid=2, n_legs=2, dist_lower_bound_m=3000.0)])
check("K1 waives external + multi-leg", not AUD.flag_k1(t3).any())

# ---------------- K2 ----------------
# 1,000 m in <=15 min ub -> 1.11 m/s: legal adult, violates elderly 0.96.
t = pd.DataFrame([trip_row(age=70.0, dist_lower_bound_m=1000.0),
                  trip_row(fid=2, age=40.0, dist_lower_bound_m=1000.0)])
check("K2 flags elderly-fast walk", bool(AUD.flag_k2(t).iloc[0]))
check("K2 ignores non-elderly", not AUD.flag_k2(t).iloc[1])
# K1-flagged trips not double-counted by K2
t = pd.DataFrame([trip_row(age=70.0, dist_lower_bound_m=3000.0)])
check("K2 excludes K1-flagged trip", not AUD.flag_k2(t).iloc[0])

# ---------------- K3 ----------------
# 60 m/s over 15 min ub = 54 km provable: flag car; bus same numbers not in scope.
t = pd.DataFrame([trip_row(main_mode_code=2, dist_lower_bound_m=60000.0),
                  trip_row(fid=2, main_mode_code=3, dist_lower_bound_m=60000.0),
                  trip_row(fid=3, main_mode_code=2, dist_lower_bound_m=10000.0)])
f = AUD.flag_k3(t)
check("K3 flags impossible car speed", bool(f.iloc[0]))
check("K3 leaves buses out of automobile scope", not f.iloc[1])
check("K3 passes plausible car", not f.iloc[2])

# ---------------- B1/B2 ----------------
t = pd.DataFrame([trip_row(dest_place_type=2, dwell_min=100.0),          # work 100' < 150 -> B1
                  trip_row(fid=2, dest_place_type=97, dwell_min=10.0),   # general 10' < 30 -> B2
                  trip_row(fid=3, dest_place_type=1, dwell_min=5.0),     # home: exempt
                  trip_row(fid=4, dest_place_type=97, dwell_min=np.nan)])# last trip: exempt
b1, b2 = AUD.flag_b1_b2(t)
check("B1 flags short work dwell", bool(b1.iloc[0]) and not b2.iloc[0])
check("B2 flags short general dwell", bool(b2.iloc[1]) and not b1.iloc[1])
check("B1/B2 exempt home destination", not b1.iloc[2] and not b2.iloc[2])
check("B1/B2 exempt final trip", not b1.iloc[3] and not b2.iloc[3])

# ---------------- B3/B4 ----------------
rows = [trip_row(fid=i, window_min=90.0) for i in range(1, 5)]           # 4x(90-5)=340 > 240
t = pd.DataFrame(rows)
check("B3 flags provable heavy travel day", bool(AUD.flag_b3(t).loc[1]))
t = pd.DataFrame([trip_row(fid=i, window_min=30.0) for i in range(1, 5)])  # 4x25=100
check("B3 passes normal day", not AUD.flag_b3(t).loc[1])
t = pd.DataFrame([trip_row(fid=i) for i in range(1, 14)])                 # 13 trips
check("B4 flags 13 trips", bool(AUD.flag_b4(t).loc[1]))
t = pd.DataFrame([trip_row(fid=i) for i in range(1, 13)])                 # 12 trips
check("B4 passes 12 trips", not AUD.flag_b4(t).loc[1])

# ---------------- T3 ----------------
# 2 legs -> limit 30*1+10=40 residual; window 120 vs legsum 60 -> residual 60: flag
t = pd.DataFrame([trip_row(n_legs=2, window_min=120.0, legsum_tt_min=60.0),
                  trip_row(fid=2, n_legs=2, window_min=90.0, legsum_tt_min=60.0),
                  trip_row(fid=3, n_legs=2, window_min=120.0, legsum_tt_min=60.0, any_tt_censored=True),
                  trip_row(fid=4, n_legs=1, window_min=120.0, legsum_tt_min=60.0)])
f = AUD.flag_t3(t)
check("T3 flags excessive transfer residual", bool(f.iloc[0]))
check("T3 passes residual within limit", not f.iloc[1])
check("T3 waives censored leg times", not f.iloc[2])
check("T3 ignores single-leg trips", not f.iloc[3])

# ---------------- L1/L2/L3 ----------------
zones = pd.DataFrame({"Code": [1, 2, 3],
                      "X": [0.0, 200.0, 50000.0], "Y": [0.0, 0.0, 0.0],
                      "Area": [np.pi * 100**2] * 3})   # r = 100 m each
# person 1: trip1 dest zone 2; trip2 departs zone 3 (50 km away): lb = 49.8-0.2-0.2 km > 500 m
t = pd.DataFrame([trip_row(idx=1, fid=1, th_seq=1, dep_zone_admin=1.0, dest_zone_admin=2.0),
                  trip_row(idx=1, fid=2, th_seq=2, dep_zone_admin=3.0, dest_zone_admin=1.0),
                  trip_row(idx=2, fid=3, th_seq=1, dep_zone_admin=1.0, dest_zone_admin=2.0),
                  trip_row(idx=2, fid=4, th_seq=2, dep_zone_admin=1.0, dest_zone_admin=1.0)])
f = AUD.flag_l1(t, zones)
check("L1 flags far teleport", bool(f.iloc[1]))
check("L1 tolerates adjacent-zone mismatch (200m centroids, r=100m)", not f.iloc[3])
t = pd.DataFrame([trip_row(idx=1, fid=1, th_seq=1, dep_min=480.0, arr_min=520.0),
                  trip_row(idx=1, fid=2, th_seq=2, dep_min=500.0, arr_min=560.0),
                  trip_row(idx=2, fid=3, th_seq=1, dep_min=480.0, arr_min=520.0),
                  trip_row(idx=2, fid=4, th_seq=2, dep_min=530.0, arr_min=560.0)])
f = AUD.flag_l2(t)
check("L2 flags time travel", bool(f.iloc[1]))
check("L2 passes ordered trips", not f.iloc[3])
t = pd.DataFrame([trip_row(idx=1, fid=1, th_seq=1, dep_zone_admin=1.0, dest_zone_admin=2.0),
                  trip_row(idx=1, fid=2, th_seq=2, dep_zone_admin=2.0, dest_zone_admin=1.0),
                  trip_row(idx=2, fid=3, th_seq=1, dep_zone_admin=1.0, dest_zone_admin=2.0),
                  trip_row(idx=3, fid=4, th_seq=1, dep_zone_admin=1.0, dest_zone_admin=2.0,
                           dist_basis="external")])
f = AUD.flag_l3(t)
check("L3 passes closed tour", not f.loc[1])
check("L3 flags open tour", bool(f.loc[2]))
check("L3 waives external persons", not f.loc[3])

# ---------------- DC ----------------
persons = pd.DataFrame({"idx": [10, 11, 12], "SQ3_1": [4, 35, 4]})
t = pd.DataFrame([trip_row(idx=10, fid=1, dep_min=480.0, arr_min=500.0, main_mode_code=2),
                  trip_row(idx=11, fid=2, dep_min=480.0, arr_min=500.0, main_mode_code=2),
                  trip_row(idx=12, fid=3, dep_min=600.0, arr_min=630.0, main_mode_code=2)])
f = AUD.flag_dc(t, persons)
check("DC passes escorted infant", not f.loc[10])
check("DC flags unescorted infant", bool(f.loc[12]))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"ALL {len(PASSES)} CHECKS PASS")
    for name in PASSES:
        print(f"  ok - {name}")
