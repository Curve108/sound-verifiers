"""Enclosing-radius audit: A1 with containment that holds by construction.

Raised in peer review: the equal-area disc of radius
rho_z = sqrt(Area/pi) need not contain its zone, so the distance lower bound
of Lemma 1 is model-conditional. The zone register carries each zone's
boundary length (column Length; an earlier audit in the companion study identified
it as the zone perimeter). For a connected zone with boundary length P, any
two of its points lie within P/2 of each other, and a centroid inside the
zone's convex hull is within the zone's diameter of every zone point, so
R_z = P_z / 2 encloses the zone. This script re-runs the geometry-carried
rules (K1 K2 K3 L1) with R_z in place of rho_z, plus a radius-multiplier
sweep, under both the deployed mixed audit and the fully interval-sound
variant.

Baselines are hard-asserted against the frozen freezes before anything is
written: audit_v2_freeze_20260703.md (02) and t9_strict_soundness_20260703.md.
Reads source-pipeline canonical v2 tables in place. No model is called.

Usage:
  python scripts/10_enclosing_radius_audit.py

Outputs:
  outputs/reports/enclosing_radius_audit_metrics_20261119.csv
  outputs/reports/enclosing_radius_audit_20261119.md
"""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "outputs" / "reports"
STAMP = "20261119"
MULTIPLIERS = (1.0, 1.25, 1.5, 2.0, 3.0)

# frozen: audit_v2_freeze_20260703.md (mixed) and t9_strict_soundness_20260703.md
ANCHOR_MIXED = {"k1": 55, "k2": 12, "k3": 0, "l1": 0, "broken": 1313}
ANCHOR_STRICT_BROKEN = 1139
ANCHOR_WALK_N = 3358
ANCHOR_PERSONS = 4057


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


t9 = _load("t9_strict", ROOT / "scripts" / "03_t9_strict_soundness.py")
e3 = t9.e3


def with_radius(t: pd.DataFrame, radius: pd.Series) -> pd.DataFrame:
    out = t.copy()
    inter = out["dist_basis"] == "interzonal"
    lb = (out["dist_centroid_m"] - out["dep_zone_admin"].map(radius)
          - out["dest_zone_admin"].map(radius)).clip(lower=0)
    if lb[inter].isna().any():
        raise AssertionError("interzonal trip without a zone radius")
    out.loc[inter, "dist_lower_bound_m"] = lb[inter]
    return out


def flag_l1(t: pd.DataFrame, zones: pd.DataFrame, radius: pd.Series, tol: float) -> pd.Series:
    z = zones.set_index("Code")
    grp = t.groupby("idx", sort=False)
    prev_dest = grp["dest_zone_admin"].shift(1)
    first = grp.cumcount() == 0
    mismatch = (~first) & prev_dest.notna() & t["dep_zone_admin"].notna() \
        & (t["dep_zone_admin"] != prev_dest)
    euclid = np.sqrt((t["dep_zone_admin"].map(z["X"]) - prev_dest.map(z["X"])) ** 2
                     + (t["dep_zone_admin"].map(z["Y"]) - prev_dest.map(z["Y"])) ** 2)
    disp = (euclid - prev_dest.map(radius) - t["dep_zone_admin"].map(radius)).clip(lower=0)
    return (mismatch & (disp > tol)).fillna(False)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ax = yaml.safe_load(e3.AXIOM_YAML.read_text(encoding="utf-8"))
    t, persons, zones = e3.prepare()
    const = e3.constant_flags(t, ax, persons)
    z = zones.set_index("Code")

    if z["Length"].isna().any() or z["Area"].isna().any() or (z[["Length", "Area"]] <= 0).any().any():
        raise AssertionError("zone register has a missing or non-positive Length/Area")
    rho = np.sqrt(z["Area"] / np.pi)
    r_enc = z["Length"] / 2.0
    iso = z["Length"] ** 2 / (4 * np.pi * z["Area"])
    # a planar region cannot beat the circle: P^2 >= 4*pi*A. A violation
    # would mean Length is not this zone's boundary length.
    if (iso < 1.0).any():
        raise AssertionError(f"isoperimetric violation in {int((iso < 1).sum())} zone(s)")
    if (r_enc < rho).any():
        raise AssertionError("enclosing radius below the equal-area radius")

    sum_h, missing = t9.leg_slack(t)
    t3_mixed = e3.flag_t3(t, ax["transfer_logic"], 1, 1)
    t3_strict = t9.strict_t3(t, ax["transfer_logic"], sum_h, missing)
    b1_s, b2_s = t9.strict_b1_b2(t, ax["behavioral"])
    l2_s = t9.strict_l2(t)
    b3 = e3.flag_b3(t, ax["behavioral"], 1)
    person_bools = {"b3": b3, "b4": const["b4"], "l3": const["l3"]}
    tol = ax["logical_continuity"]["spatiotemporal_continuity"]["tolerance_distance"]
    walk = (t["main_mode_code"] == e3.WALK_MODE) & (t["n_legs"] == 1) \
        & (t["dist_basis"] != "external")
    n_persons = int(t["idx"].nunique())
    if int(walk.sum()) != ANCHOR_WALK_N or n_persons != ANCHOR_PERSONS:
        raise AssertionError("walk or person denominator differs from the freeze")

    variants = [(f"equal-area disc x {m:g}", rho * m) for m in MULTIPLIERS]
    variants.append(("enclosing, P/2", r_enc))
    rows, prev = [], None
    for label, radius in variants:
        tv = with_radius(t, radius)
        k1, k2, k3 = e3.kinematic_flags(tv, ax["kinematic"], 1, 1, 1)
        l1 = flag_l1(t, zones, radius, tol)
        mixed = {"k1": k1, "k2": k2, "k3": k3, "b1": const["b1"], "b2": const["b2"],
                 "t3": t3_mixed, "l1": l1, "l2": const["l2"]}
        strict = dict(mixed, t3=t3_strict, b1=b1_s, b2=b2_s, l2=l2_s)
        broken_mixed = int(t9.person_broken(t, mixed, person_bools).sum())
        broken_strict = int(t9.person_broken(t, strict, person_bools).sum())
        geo = k1 | k2 | k3 | l1
        if prev is not None and int((geo & ~prev).sum()) != 0:
            raise AssertionError(f"{label}: a wider radius added a flag (nesting broken)")
        prev = geo
        rows.append({
            "radius": label,
            "median_radius_m": round(float(radius.median()), 0),
            "n_k1": int(k1.sum()), "n_k2": int(k2.sum()), "n_k3": int(k3.sum()),
            "n_l1": int(l1.sum()),
            "walk_flag_pct": round(100.0 * k1[walk].mean(), 2),
            "walk_n": int(walk.sum()),
            "broken_mixed": broken_mixed,
            "broken_mixed_pct": round(100.0 * broken_mixed / n_persons, 1),
            "broken_strict": broken_strict,
            "broken_strict_pct": round(100.0 * broken_strict / n_persons, 1),
            "n_persons": n_persons,
        })
    res = pd.DataFrame(rows)

    base = res.iloc[0]
    for key, want in ANCHOR_MIXED.items():
        got = int(base["broken_mixed" if key == "broken" else f"n_{key}"])
        if got != want:
            raise AssertionError(f"baseline {key}={got} != frozen {want}")
    if int(base["broken_strict"]) != ANCHOR_STRICT_BROKEN:
        raise AssertionError(f"strict baseline {base['broken_strict']} != frozen {ANCHOR_STRICT_BROKEN}")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORT_DIR / f"enclosing_radius_audit_metrics_{STAMP}.csv"
    res.to_csv(csv_path, index=False)

    enc = res.iloc[-1]
    lines = [
        "# Enclosing-Radius Audit Report: A1 Without the Equal-Area Disc",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/10_enclosing_radius_audit.py",
        "# Data: data/02_intermediate/ (read in place). Baselines hard-asserted",
        "# against audit_v2_freeze_20260703.md (55 / 12 / 0 / 0, 1,313 broken) and",
        "# t9_strict_soundness_20260703.md (1,139 broken). No model called; no random step.",
        "",
        "## Why an enclosing radius is available",
        f"- The zone register (zones_canonical_v2.csv, {len(z)} zones) carries Length and",
        "  Area for every zone; none is missing.",
        "- Isoperimetric check P^2 >= 4*pi*A holds in every zone (quotient min "
        f"{iso.min():.2f}, median {iso.median():.2f}, max {iso.max():.2f}), consistent with",
        "  Length being each zone's boundary length. A quotient of 1 is a circle; the",
        "  register's zones are far from circular.",
        "- For a connected zone with boundary length P, two zone points are at most P/2",
        "  apart, and a centroid inside the zone's convex hull is within that diameter",
        "  of every zone point. R = P/2 therefore contains the zone by construction.",
        f"- Median radius: equal-area {rho.median():.0f} m, enclosing {r_enc.median():.0f} m",
        f"  (median ratio {(r_enc / rho).median():.2f}).",
        "",
        "## Assumptions this result still carries (not verified here)",
        "- Each zone is one connected part. A zone made of separate parts can exceed P/2.",
        "- The register centroid lies inside the zone's convex hull.",
        "- Length is the full boundary length in the same metric units as X, Y, Area.",
        "  the companion study's audit identified the raw Length column as the origin-zone perimeter;",
        "  the isoperimetric check above is consistent with that reading for all zones.",
        "",
        "## Results (events; persons where marked)",
        res.to_markdown(index=False),
        "",
        f"- Walk-speed flags: {int(base['n_k1'])} of {ANCHOR_WALK_N} "
        f"({base['walk_flag_pct']:.2f}%) under the equal-area disc; "
        f"{int(enc['n_k1'])} ({enc['walk_flag_pct']:.2f}%) under the enclosing radius.",
        f"- Broken persons, deployed mixed audit: {int(base['broken_mixed'])} "
        f"({base['broken_mixed_pct']:.1f}%) -> {int(enc['broken_mixed'])} "
        f"({enc['broken_mixed_pct']:.1f}%) of {n_persons}.",
        f"- Broken persons, fully interval-sound audit: {int(base['broken_strict'])} "
        f"({base['broken_strict_pct']:.1f}%) -> {int(enc['broken_strict'])} "
        f"({enc['broken_strict_pct']:.1f}%) of {n_persons}.",
        "- Every wider radius flags a subset of the narrower one (asserted).",
        "",
        "## Reading",
        "- P/2 is close to the loosest radius that perimeter and area alone can justify,",
        "  so the enclosing row is a floor on what the geometry rules can certify from",
        "  the register, and the equal-area row is a ceiling. The certified walk-speed",
        "  flag rate lies between the two.",
        "- The multiplier rows show how fast the equal-area flags disappear as the",
        "  radius grows; they carry no containment guarantee of their own.",
        "- Rules without a geometry input (B1 B2 B3 B4 T3 L2 L3) are unchanged.",
        "",
        "## Outputs",
        f"- outputs/reports/{csv_path.name} (source of truth)",
        f"- outputs/reports/enclosing_radius_audit_{STAMP}.md",
    ]
    (REPORT_DIR / f"enclosing_radius_audit_{STAMP}.md").write_text("\n".join(lines), encoding="utf-8")
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
