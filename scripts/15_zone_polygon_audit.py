"""Zone-polygon audit: A1 evaluated on public boundary polygons.

Raised in peer review: the equal-area disc need not
contain its zone. 10_enclosing_radius_audit.py bracketed the answer from the
register alone (55 walk-speed flags under the equal-area disc, 0 under P/2).
This script replaces the bracket with boundary polygons that the survey's
zone register does not carry: the 79 register zones are administrative dongs,
and their July 2021 boundaries are public.

Polygon source:
  data/01_raw/admdong_boundaries_20210701/HangJeongDong_ver20210701.geojson
  from github.com/vuski/admdongkor (data CC BY 4.0; derived from Statistics
  Korea SGIS boundaries, Korea Open Government License Type 1). WGS84;
  projected here to EPSG:5179, the register's coordinate system. SHA-256 is
  asserted below. The file is a generalised copy of the official boundaries,
  so every polygon variant is also run with a safety buffer.

Geometry variants for the rules that use distance (K1 K2 K3 L1):
  disc      equal-area disc about the register centroid (the submitted A1)
  polyrad   smallest radius about the register centroid that contains the
            public polygon (centroid distance minus the two radii)
  polyrad*  polyrad, but a zone whose polygon disagrees with the register
            (AGREE_* thresholds) falls back to P/2
  polydist  shortest distance between the two public polygons, minus a
            buffer per zone pair (the tightest displacement bound the
            polygons allow)
  half-P    P/2 from the register (10_enclosing_radius_audit.py)

Baselines are hard-asserted against audit_v2_freeze_20260703.md,
t9_strict_soundness_20260703.md and enclosing_radius_audit_20261119.md
before anything is written. No model is called; no random step.

Usage:
  python scripts/15_zone_polygon_audit.py

Outputs:
  outputs/reports/zone_polygon_audit_metrics_20261127.csv
  outputs/reports/zone_polygon_audit_zones_20261127.csv
  outputs/reports/zone_polygon_audit_20261127.md
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "outputs" / "reports"
STAMP = "20261127"
GEOJSON = ROOT / "data" / "01_raw" / "admdong_boundaries_20210701" / "HangJeongDong_ver20210701.geojson"
GEOJSON_SHA256 = "5e4e30ea5e828ae4a10aa5414eeaf0a9f04c1f29287ba1a7ee95c725b887533e"
BUFFERS_M = (0.0, 50.0, 100.0, 250.0, 500.0)
AGREE_AREA = 0.10        # polygon area within 10% of the register area
AGREE_SHIFT = 0.25       # polygon centroid within 0.25 equal-area radii of the register centroid

# frozen: audit_v2_freeze_20260703.md, t9_strict_soundness_20260703.md,
# enclosing_radius_audit_20261119.md (half-P row)
ANCHOR_DISC = {"n_k1": 55, "n_k2": 12, "n_k3": 0, "n_l1": 0,
               "broken_mixed": 1313, "broken_strict": 1139}
ANCHOR_HALFP = {"n_k1": 0, "n_k2": 0, "n_k3": 0, "n_l1": 0,
                "broken_mixed": 1284, "broken_strict": 1107}
ANCHOR_WALK_N = 3358
ANCHOR_PERSONS = 4057
# frozen by this script's first run, 2026-11-27: (n_k1, n_k2) per row, and zones agreeing
FROZEN_K1_K2 = [(55, 12), (31, 5), (21, 3), (39, 9), (39, 9), (39, 9), (38, 6), (34, 5), (0, 0)]
FROZEN_ZONES_AGREE = 59

# EPSG:5179 (Korea 2000 / Unified CS): GRS80, transverse Mercator
GRS80_A, GRS80_F = 6378137.0, 1 / 298.257222101
LAT0, LON0, K0, X0, Y0 = np.radians(38.0), np.radians(127.5), 0.9996, 1_000_000.0, 2_000_000.0
E2 = GRS80_F * (2 - GRS80_F)
EP2 = E2 / (1 - E2)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


t9 = _load("t9_strict", ROOT / "scripts" / "03_t9_strict_soundness.py")
e3 = t9.e3


def _meridian(phi):
    return GRS80_A * ((1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256) * phi
                      - (3 * E2 / 8 + 3 * E2**2 / 32 + 45 * E2**3 / 1024) * np.sin(2 * phi)
                      + (15 * E2**2 / 256 + 45 * E2**3 / 1024) * np.sin(4 * phi)
                      - (35 * E2**3 / 3072) * np.sin(6 * phi))


def to_epsg5179(lon, lat) -> np.ndarray:
    phi, lam = np.radians(lat), np.radians(lon)
    n = GRS80_A / np.sqrt(1 - E2 * np.sin(phi) ** 2)
    t = np.tan(phi) ** 2
    c = EP2 * np.cos(phi) ** 2
    a = (lam - LON0) * np.cos(phi)
    x = X0 + K0 * n * (a + (1 - t + c) * a**3 / 6
                       + (5 - 18 * t + t**2 + 72 * c - 58 * EP2) * a**5 / 120)
    y = Y0 + K0 * (_meridian(phi) - _meridian(LAT0) + n * np.tan(phi) * (
        a**2 / 2 + (5 - t + 9 * c + 4 * c**2) * a**4 / 24
        + (61 - 58 * t + t**2 + 600 * c - 330 * EP2) * a**6 / 720))
    return np.column_stack([x, y])


def load_polygons(codes) -> dict[int, np.ndarray]:
    """Closed exterior ring per zone code, in EPSG:5179 metres."""
    raw = GEOJSON.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != GEOJSON_SHA256:
        raise AssertionError(f"boundary file hash {digest} differs from the frozen one")
    wanted = {int(c) for c in codes}
    rings = {}
    for feat in json.loads(raw.decode("utf-8"))["features"]:
        code = int(feat["properties"]["adm_cd2"])
        if code not in wanted:
            continue
        geom = feat["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        if len(polys) != 1 or len(polys[0]) != 1:
            raise AssertionError(f"zone {code}: {len(polys)} part(s), "
                                 f"{len(polys[0]) - 1} hole(s); one simple polygon expected")
        lonlat = np.asarray(polys[0][0], dtype=float)
        rings[code] = to_epsg5179(lonlat[:, 0], lonlat[:, 1])
    missing = wanted - set(rings)
    if missing:
        raise AssertionError(f"no polygon for zone(s) {sorted(missing)}")
    return rings


def ring_metrics(xy: np.ndarray) -> tuple[float, float, float, float]:
    x, y = xy[:, 0], xy[:, 1]
    cross = x[:-1] * y[1:] - x[1:] * y[:-1]
    area = cross.sum() / 2
    cx = ((x[:-1] + x[1:]) * cross).sum() / (6 * area)
    cy = ((y[:-1] + y[1:]) * cross).sum() / (6 * area)
    return abs(area), float(np.hypot(np.diff(x), np.diff(y)).sum()), cx, cy


def points_in_ring(pts: np.ndarray, ring: np.ndarray) -> np.ndarray:
    x, y = pts[:, 0][:, None], pts[:, 1][:, None]
    x1, y1, x2, y2 = ring[:-1, 0], ring[:-1, 1], ring[1:, 0], ring[1:, 1]
    straddle = (y1 > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xcross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
    return (straddle & (x < xcross)).sum(axis=1) % 2 == 1


def _point_segment_min(pts: np.ndarray, ring: np.ndarray) -> float:
    a, b = ring[:-1], ring[1:]
    ab = b - a
    ap = pts[:, None, :] - a[None, :, :]
    denom = (ab ** 2).sum(axis=1)
    u = np.clip((ap * ab[None]).sum(axis=2) / np.where(denom == 0, 1.0, denom), 0.0, 1.0)
    near = a[None] + u[..., None] * ab[None]
    return float(np.sqrt(((pts[:, None, :] - near) ** 2).sum(axis=2)).min())


def ring_distance(ra: np.ndarray, rb: np.ndarray) -> float:
    """Shortest distance between two simple polygons; 0 if one holds a vertex of the other."""
    if points_in_ring(ra[:-1], rb).any() or points_in_ring(rb[:-1], ra).any():
        return 0.0
    return min(_point_segment_min(ra[:-1], rb), _point_segment_min(rb[:-1], ra))


def zone_table(zones: pd.DataFrame, rings: dict[int, np.ndarray]) -> pd.DataFrame:
    rows = []
    for code, z in zones.set_index("Code").iterrows():
        ring = rings[int(code)]
        area, perim, cx, cy = ring_metrics(ring)
        rho = float(np.sqrt(z["Area"] / np.pi))
        shift = float(np.hypot(cx - z["X"], cy - z["Y"]))
        rows.append({
            "Code": int(code), "n_vertices": len(ring) - 1,
            "area_ratio": area / z["Area"], "perimeter_ratio": perim / z["Length"],
            "centroid_shift_m": shift, "rho_m": rho, "half_p_m": z["Length"] / 2.0,
            "polyrad_m": float(np.hypot(ring[:, 0] - z["X"], ring[:, 1] - z["Y"]).max()),
            "centroid_inside": bool(points_in_ring(np.array([[z["X"], z["Y"]]]), ring)[0]),
            "agrees": bool(abs(area / z["Area"] - 1) <= AGREE_AREA and shift <= AGREE_SHIFT * rho),
        })
    return pd.DataFrame(rows).set_index("Code")


def pair_distances(codes: list[int], rings: dict[int, np.ndarray]) -> pd.DataFrame:
    d = np.zeros((len(codes), len(codes)))
    for i, a in enumerate(codes):
        for j in range(i + 1, len(codes)):
            d[i, j] = d[j, i] = ring_distance(rings[a], rings[codes[j]])
    return pd.DataFrame(d, index=codes, columns=codes)


def lower_bounds(o: pd.Series, d: pd.Series, centroid_m: pd.Series, variant: tuple,
                 zt: pd.DataFrame, pdist: pd.DataFrame) -> pd.Series:
    kind, arg = variant
    if kind == "radius":
        return (centroid_m - o.map(arg) - d.map(arg)).clip(lower=0)
    ok = o.notna() & d.notna()
    out = pd.Series(np.nan, index=o.index)
    out[ok] = pdist.to_numpy()[pdist.index.get_indexer(o[ok].astype(int)),
                               pdist.columns.get_indexer(d[ok].astype(int))] - arg
    return out.clip(lower=0)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ax = yaml.safe_load(e3.AXIOM_YAML.read_text(encoding="utf-8"))
    t, persons, zones = e3.prepare()
    const = e3.constant_flags(t, ax, persons)
    z = zones.set_index("Code")
    rings = load_polygons(z.index)
    zt = zone_table(zones, rings)
    codes = [int(c) for c in z.index]
    pdist = pair_distances(codes, rings)

    rho, half_p, polyrad = zt["rho_m"], zt["half_p_m"], zt["polyrad_m"]
    polyrad_fb = polyrad.where(zt["agrees"], half_p)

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
    inter = t["dist_basis"] == "interzonal"
    n_persons = int(t["idx"].nunique())
    if int(walk.sum()) != ANCHOR_WALK_N or n_persons != ANCHOR_PERSONS:
        raise AssertionError("walk or person denominator differs from the freeze")

    grp = t.groupby("idx", sort=False)
    prev_dest = grp["dest_zone_admin"].shift(1)
    mismatch = (grp.cumcount() != 0) & prev_dest.notna() & t["dep_zone_admin"].notna() \
        & (t["dep_zone_admin"] != prev_dest)
    cen = zones.set_index("Code")
    gap_centroid = np.sqrt((t["dep_zone_admin"].map(cen["X"]) - prev_dest.map(cen["X"])) ** 2
                           + (t["dep_zone_admin"].map(cen["Y"]) - prev_dest.map(cen["Y"])) ** 2)

    variants = [("disc (equal-area, submitted A1)", ("radius", rho)),
                ("polyrad (polygon radius, all zones)", ("radius", polyrad)),
                ("polyrad* (disagreeing zones -> P/2)", ("radius", polyrad_fb))]
    variants += [(f"polydist, buffer {b:g} m", ("pair", b)) for b in BUFFERS_M]
    variants.append(("half-P (register only)", ("radius", half_p)))

    rows, flags = [], {}
    for label, variant in variants:
        lb = lower_bounds(t["dep_zone_admin"], t["dest_zone_admin"], t["dist_centroid_m"],
                          variant, zt, pdist)
        if lb[inter].isna().any():
            raise AssertionError(f"{label}: interzonal trip without a distance bound")
        tv = t.copy()
        tv.loc[inter, "dist_lower_bound_m"] = lb[inter]
        k1, k2, k3 = e3.kinematic_flags(tv, ax["kinematic"], 1, 1, 1)
        gap = lower_bounds(prev_dest, t["dep_zone_admin"], gap_centroid, variant, zt, pdist)
        l1 = (mismatch & (gap > tol)).fillna(False)
        mixed = {"k1": k1, "k2": k2, "k3": k3, "b1": const["b1"], "b2": const["b2"],
                 "t3": t3_mixed, "l1": l1, "l2": const["l2"]}
        strict = dict(mixed, t3=t3_strict, b1=b1_s, b2=b2_s, l2=l2_s)
        flags[label] = k1 | k2 | k3 | l1
        k1_zone_ok = (t.loc[k1, "dep_zone_admin"].map(zt["agrees"])
                      & t.loc[k1, "dest_zone_admin"].map(zt["agrees"]))
        rows.append({
            "geometry": label,
            "n_k1": int(k1.sum()), "n_k2": int(k2.sum()), "n_k3": int(k3.sum()),
            "n_l1": int(l1.sum()),
            "k1_both_zones_agree": int(k1_zone_ok.sum()),
            "walk_flag_pct": round(100.0 * k1[walk].mean(), 2), "walk_n": int(walk.sum()),
            "broken_mixed": int(t9.person_broken(t, mixed, person_bools).sum()),
            "broken_strict": int(t9.person_broken(t, strict, person_bools).sum()),
            "n_persons": n_persons,
        })
    res = pd.DataFrame(rows)
    res["broken_mixed_pct"] = (100.0 * res["broken_mixed"] / n_persons).round(1)
    res["broken_strict_pct"] = (100.0 * res["broken_strict"] / n_persons).round(1)

    for anchor, row in ((ANCHOR_DISC, res.iloc[0]), (ANCHOR_HALFP, res.iloc[-1])):
        for key, want in anchor.items():
            if int(row[key]) != want:
                raise AssertionError(f"{row['geometry']}: {key}={row[key]} != frozen {want}")
    if list(zip(res["n_k1"], res["n_k2"])) != FROZEN_K1_K2 \
            or int(zt["agrees"].sum()) != FROZEN_ZONES_AGREE:
        raise AssertionError("result differs from the 2026-11-27 freeze")
    # triangle inequality: centroid distance minus enclosing radii never exceeds
    # the polygon-to-polygon distance, so polyrad flags must sit inside polydist-0
    names = [v[0] for v in variants]
    if int((flags[names[1]] & ~flags[names[3]]).sum()) != 0:
        raise AssertionError("a polyrad flag is missing under polydist with no buffer")
    for a, b in zip(names[3:7], names[4:8]):
        if int((flags[b] & ~flags[a]).sum()) != 0:
            raise AssertionError(f"{b}: a larger buffer added a flag")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORT_DIR / f"zone_polygon_audit_metrics_{STAMP}.csv"
    zones_path = REPORT_DIR / f"zone_polygon_audit_zones_{STAMP}.csv"
    res.to_csv(csv_path, index=False)
    zt.round(4).to_csv(zones_path)

    bad = zt[~zt["agrees"]]
    adjacent = int(((pdist.to_numpy() == 0).sum() - len(codes)) / 2)
    lines = [
        "# Zone-Polygon Audit Report: A1 on Public Boundary Polygons",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/15_zone_polygon_audit.py",
        "# Survey data: data/02_intermediate/ (read in place).",
        "# Polygons: data/01_raw/admdong_boundaries_20210701/HangJeongDong_ver20210701.geojson",
        f"# (github.com/vuski/admdongkor, CC BY 4.0, from Statistics Korea SGIS; SHA-256 {GEOJSON_SHA256[:16]}...).",
        "# Baselines hard-asserted (disc row and half-P row). No model called; no random step.",
        "",
        "## Do the public polygons describe the register's zones?",
        f"- All {len(zt)} register codes match one polygon; every polygon is one connected",
        "  part without holes (asserted), which settles the connectivity assumption of",
        "  enclosing_radius_audit_20261119.md for these boundaries.",
        f"- Register centroid inside the polygon: {int(zt['centroid_inside'].sum())} of {len(zt)} zones.",
        f"- Polygon area / register area: median {zt['area_ratio'].median():.3f}, "
        f"range {zt['area_ratio'].min():.3f} to {zt['area_ratio'].max():.3f}.",
        f"- Polygon perimeter / register Length: median {zt['perimeter_ratio'].median():.3f} "
        "(the public file is generalised, so its outlines are shorter).",
        f"- Polygon centroid to register centroid: median {zt['centroid_shift_m'].median():.0f} m, "
        f"max {zt['centroid_shift_m'].max():.0f} m.",
        f"- Agreement rule (area within {AGREE_AREA:.0%}, centroid within {AGREE_SHIFT} equal-area",
        f"  radii): {int(zt['agrees'].sum())} zones agree, {len(bad)} do not "
        f"({', '.join(str(c) for c in bad.index)}).",
        "  A disagreeing zone means the survey's zone and the July 2021 dong differ; its",
        "  polygon is not evidence about the survey zone.",
        f"- Radius about the register centroid, median: equal-area {rho.median():.0f} m, "
        f"polygon {polyrad.median():.0f} m, P/2 {half_p.median():.0f} m.",
        f"- The equal-area disc contains its polygon in {int((polyrad <= rho).sum())} of {len(zt)} zones.",
        f"- Zone pairs at polygon distance 0 (touching or overlapping): {adjacent} of "
        f"{len(codes) * (len(codes) - 1) // 2}.",
        "",
        "## Results (events; persons where marked)",
        res.to_markdown(index=False),
        "",
        "- k1_both_zones_agree: walk-speed flags whose two zones both pass the agreement",
        "  rule.",
        "- polyrad flags are a subset of polydist-0 flags, and each larger buffer flags a",
        "  subset of the smaller one (both asserted).",
        "",
        "## Reading",
        "- polydist is the displacement bound A1 intends: both endpoints anywhere inside",
        "  their zones. polyrad is the same bound through an enclosing circle, the form",
        "  Lemma 1 uses.",
        "- The polygon rows are conditional on the public file describing the survey's",
        "  zones. The buffer rows show how much boundary error the result tolerates; the",
        "  polyrad* row removes the disagreeing zones from the polygon evidence.",
        "- The disc row is not sound for these polygons wherever the disc does not",
        "  contain its zone; its flags outside the polygon rows are uncertified, not",
        "  shown false.",
        "",
        "## Outputs",
        f"- outputs/reports/{csv_path.name} (source of truth)",
        f"- outputs/reports/{zones_path.name} (per-zone agreement and radii)",
        f"- outputs/reports/zone_polygon_audit_{STAMP}.md",
    ]
    (REPORT_DIR / f"zone_polygon_audit_{STAMP}.md").write_text("\n".join(lines), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(res.to_string(index=False))
    print(bad[["area_ratio", "perimeter_ratio", "centroid_shift_m", "rho_m"]].round(3).to_string())
    print("centroid inside:", int(zt["centroid_inside"].sum()), "| disc contains polygon:",
          int((polyrad <= rho).sum()), "| touching pairs:", adjacent)


if __name__ == "__main__":
    main()
