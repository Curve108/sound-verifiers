"""Second dataset: point versus interval verification on zone-coded taxi trips.

Raised in peer review: one survey only. The check uses a public taxi-trip release with zone-coded endpoints and
rounded clocks that also records distance and duration.

Data (City of Chicago open-data API, downloaded 2026-11-27, hashes asserted):
  data/01_raw/chicago_taxi_20240304_0310/taxi_trips_ajtu-isnz_20240304_0310.csv
      "Taxi Trips (2024-)", every trip starting 2024-03-04 to 2024-03-10.
      Published start and end times are rounded to the nearest 15 minutes;
      endpoints are published as community areas; trip_seconds and
      trip_miles are published beside them.
  data/01_raw/chicago_taxi_20240304_0310/community_areas_igwz-8jzy.geojson
      "Boundaries - Community Areas".
Neither file is redistributed with this repository.

Design (fixed before the first run):
  rule       average trip speed at most a declared ceiling: 40, 55, 70 mph.
             The ceilings are operational choices, not validated limits.
  reference  trip_miles / trip_seconds, the recorded values the published
             zone codes and rounded clocks stand in for.
  verifiers  see only the two community areas and the two rounded clocks.
    point     1.2 x centroid distance (0.5 equal-area radii inside one
              area) over the clock window, floored at half the grid
    disc      interval test, equal-area discs: lower distance bound over
              window + 15 min
    polygon   interval test, polygon-to-polygon distance over window + 15 min
  The 15-minute slack is the banded-clock bound A2 with a 15-minute grid.
  kept       trips with both community areas, positive seconds and miles.
  consistent the recorded duration lies within 15 minutes of the clock window
             (what A2 requires of the rounding).
  coherent   consistent, and the recorded miles are at least the distance
             between the two areas. Added after the first run (2026-11-27)
             showed 2,826 consistent trips whose recorded miles are shorter
             than that distance (airport trips recorded at under a mile), so
             the reference speed is wrong for them. Not a design endpoint.

Usage:
  python scripts/17_taxi_second_dataset.py

Outputs:
  outputs/reports/taxi_second_dataset_metrics_20261127.csv
  outputs/reports/taxi_second_dataset_20261127.md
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

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "outputs" / "reports"
RAW = ROOT / "data" / "01_raw" / "chicago_taxi_20240304_0310"
TRIPS = RAW / "taxi_trips_ajtu-isnz_20240304_0310.csv"
AREAS = RAW / "community_areas_igwz-8jzy.geojson"
SHA256 = {TRIPS: "a286abd26cdbfa7325010ab183e2c39873d91beb92e35ddea904a97d19e5942e",
          AREAS: "3468ac30bd813fa17d755b12a911a43c44f251465604bbe8e1ca1b1b540dca66"}
STAMP = "20261127"
CEILINGS_MPH = (40.0, 55.0, 70.0)
GRID_MIN = 15.0
POINT_CIRCUITY = 1.2
MILE_M = 1609.344
N_DOWNLOADED = 114509

# local transverse Mercator on WGS84, centred on Chicago, scale 1
WGS_A, WGS_F = 6378137.0, 1 / 298.257223563
LAT0, LON0 = np.radians(41.85), np.radians(-87.68)
E2 = WGS_F * (2 - WGS_F)
EP2 = E2 / (1 - E2)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


poly = _load("zone_polygon_audit", ROOT / "scripts" / "15_zone_polygon_audit.py")


def _meridian(phi):
    return WGS_A * ((1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256) * phi
                    - (3 * E2 / 8 + 3 * E2**2 / 32 + 45 * E2**3 / 1024) * np.sin(2 * phi)
                    + (15 * E2**2 / 256 + 45 * E2**3 / 1024) * np.sin(4 * phi)
                    - (35 * E2**3 / 3072) * np.sin(6 * phi))


def to_local(lon, lat) -> np.ndarray:
    phi, lam = np.radians(lat), np.radians(lon)
    n = WGS_A / np.sqrt(1 - E2 * np.sin(phi) ** 2)
    t = np.tan(phi) ** 2
    c = EP2 * np.cos(phi) ** 2
    a = (lam - LON0) * np.cos(phi)
    x = n * (a + (1 - t + c) * a**3 / 6 + (5 - 18 * t + t**2 + 72 * c - 58 * EP2) * a**5 / 120)
    y = _meridian(phi) - _meridian(LAT0) + n * np.tan(phi) * (
        a**2 / 2 + (5 - t + 9 * c + 4 * c**2) * a**4 / 24
        + (61 - 58 * t + t**2 + 600 * c - 330 * EP2) * a**6 / 720)
    return np.column_stack([x, y])


def check_hash(path: Path) -> bytes:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256[path]:
        raise AssertionError(f"{path.name}: hash differs from the frozen download")
    return raw


def load_areas() -> dict[int, list[np.ndarray]]:
    """Exterior rings per community area; holes dropped (a superset of the area)."""
    areas = {}
    for feat in json.loads(check_hash(AREAS).decode("utf-8"))["features"]:
        geom = feat["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        rings = []
        for p in polys:
            lonlat = np.asarray(p[0], dtype=float)
            rings.append(to_local(lonlat[:, 0], lonlat[:, 1]))
        areas[int(feat["properties"]["area_numbe"])] = rings
    return areas


def area_summary(rings: list[np.ndarray]) -> tuple[float, float, float]:
    parts = [poly.ring_metrics(r) for r in rings]
    area = sum(p[0] for p in parts)
    return area, sum(p[0] * p[2] for p in parts) / area, sum(p[0] * p[3] for p in parts) / area


def area_distance(a: list[np.ndarray], b: list[np.ndarray]) -> float:
    return min(poly.ring_distance(ra, rb) for ra in a for rb in b)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    check_hash(TRIPS)
    raw = pd.read_csv(TRIPS)
    if len(raw) != N_DOWNLOADED:
        raise AssertionError(f"{len(raw)} rows, {N_DOWNLOADED} downloaded")
    areas = load_areas()
    summ = pd.DataFrame({k: area_summary(v) for k, v in areas.items()},
                        index=["area_m2", "cx", "cy"]).T
    summ["rho"] = np.sqrt(summ["area_m2"] / np.pi)

    keep = raw["pickup_community_area"].notna() & raw["dropoff_community_area"].notna() \
        & (raw["trip_seconds"] > 0) & (raw["trip_miles"] > 0)
    t = raw[keep].copy()
    t["o"] = t["pickup_community_area"].astype(int)
    t["d"] = t["dropoff_community_area"].astype(int)
    if not set(t["o"]).union(t["d"]) <= set(areas):
        raise AssertionError("a community area code has no polygon")
    t["window_min"] = (pd.to_datetime(t["trip_end_timestamp"])
                       - pd.to_datetime(t["trip_start_timestamp"])).dt.total_seconds() / 60.0
    if (t["window_min"] % GRID_MIN != 0).any() or (t["window_min"] < 0).any():
        raise AssertionError("a clock window is negative or off the 15-minute grid")
    t["true_min"] = t["trip_seconds"] / 60.0
    t["true_mph"] = t["trip_miles"] / (t["trip_seconds"] / 3600.0)
    consistent = (t["true_min"] - t["window_min"]).abs() <= GRID_MIN

    pairs = t[["o", "d"]].drop_duplicates()
    pairs["centroid_m"] = np.hypot(pairs["o"].map(summ["cx"]) - pairs["d"].map(summ["cx"]),
                                   pairs["o"].map(summ["cy"]) - pairs["d"].map(summ["cy"]))
    pairs["poly_m"] = [0.0 if o == d else area_distance(areas[o], areas[d])
                       for o, d in zip(pairs["o"], pairs["d"])]
    t = t.merge(pairs, on=["o", "d"], how="left", validate="many_to_one")
    consistent = consistent.to_numpy()
    same = (t["o"] == t["d"]).to_numpy()
    rho_o, rho_d = t["o"].map(summ["rho"]).to_numpy(), t["d"].map(summ["rho"]).to_numpy()

    point_m = np.where(same, 0.5 * rho_o, POINT_CIRCUITY * t["centroid_m"])
    disc_m = np.where(same, 0.0, np.clip(t["centroid_m"] - rho_o - rho_d, 0, None))
    poly_m = t["poly_m"].to_numpy()
    hours_point = np.maximum(t["window_min"], GRID_MIN / 2) / 60.0
    hours_upper = (t["window_min"] + GRID_MIN) / 60.0
    speed = {"point": point_m / MILE_M / hours_point,
             "disc": disc_m / MILE_M / hours_upper,
             "polygon": poly_m / MILE_M / hours_upper}
    miles_ok = t["trip_miles"].to_numpy() * MILE_M + 1e-6 >= poly_m
    below_bound = int((~miles_ok)[consistent].sum())

    rows = []
    for scope, mask in (("all kept", np.ones(len(t), bool)), ("consistent", consistent),
                        ("coherent", consistent & miles_ok)):
        for ceiling in CEILINGS_MPH:
            truth = (t["true_mph"].to_numpy() > ceiling) & mask
            valid = (~(t["true_mph"].to_numpy() > ceiling)) & mask
            for name, v in speed.items():
                flag = (v > ceiling) & mask
                rows.append({
                    "scope": scope, "ceiling_mph": ceiling, "verifier": name,
                    "n_trips": int(mask.sum()), "n_true_violations": int(truth.sum()),
                    "n_flags": int(flag.sum()),
                    "flag_pct": round(100.0 * flag.sum() / mask.sum(), 3),
                    "false_flags": int((flag & valid).sum()),
                    "false_flag_pct_of_valid": round(100.0 * (flag & valid).sum() / valid.sum(), 3),
                    "detected": int((flag & truth).sum()),
                    "detected_pct_of_violations": round(100.0 * (flag & truth).sum() / truth.sum(), 2)
                    if truth.sum() else np.nan,
                })
    res = pd.DataFrame(rows)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORT_DIR / f"taxi_second_dataset_metrics_{STAMP}.csv"
    if csv_path.exists():
        frozen = pd.read_csv(csv_path)
        cols = ["n_trips", "n_true_violations", "n_flags", "false_flags", "detected"]
        if not (frozen[cols].to_numpy() == res[cols].to_numpy()).all():
            raise AssertionError("counts differ from the frozen CSV")
    res.to_csv(csv_path, index=False)

    n_keep, n_cons = len(t), int(consistent.sum())
    lines = [
        "# Second-Dataset Report: Point Versus Interval Verification on Chicago Taxi Trips",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/17_taxi_second_dataset.py",
        "# Data: City of Chicago 'Taxi Trips (2024-)' (ajtu-isnz), trips starting 2024-03-04 to",
        "# 2024-03-10, and 'Boundaries - Community Areas' (igwz-8jzy); downloaded 2026-11-27,",
        "# hashes asserted. No model called; no random step. Nothing is redistributed.",
        "",
        "## Records",
        f"- Downloaded: {len(raw)} trips (every trip in the week).",
        f"- Kept: {n_keep} with both community areas, positive seconds and positive miles "
        f"({100 * n_keep / len(raw):.1f}%).",
        f"- Consistent with the 15-minute rounding (recorded duration within 15 minutes of the",
        f"  clock window): {n_cons} of {n_keep} ({100 * n_cons / n_keep:.2f}%).",
        f"- Same-area trips: {int(same.sum())} ({100 * same.mean():.1f}%); zone pairs at polygon",
        f"  distance 0 among the kept trips: {100 * (poly_m == 0).mean():.1f}% of trips.",
        f"- Community areas: {len(areas)}; median equal-area radius {summ['rho'].median():.0f} m.",
        f"- Consistent trips whose recorded miles are below the polygon distance: {below_bound}.",
        "  For such a trip either the miles or an area code is wrong, or the trip is not",
        "  what the measurement model assumes. The 'coherent' scope drops them; it was",
        "  added after the first run and is not a design endpoint.",
        "",
        "## Results",
        res.to_markdown(index=False),
        "",
        "## Reading",
        "- A flag on a trip whose recorded speed is within the ceiling is a false flag",
        "  against the recorded values. The recorded values are the release's own fields,",
        "  not adjudicated truth.",
        "- The interval tests cannot flag a same-area or adjacent-area trip; the polygon",
        "  distance is 0 there.",
        "- One city, one week, one rule family. The rule and the ceilings were declared for",
        "  this test.",
        "",
        "## Outputs",
        f"- outputs/reports/{csv_path.name} (source of truth)",
        f"- outputs/reports/taxi_second_dataset_{STAMP}.md",
    ]
    (REPORT_DIR / f"taxi_second_dataset_{STAMP}.md").write_text("\n".join(lines), encoding="utf-8")
    pd.set_option("display.width", 250)
    print("downloaded", len(raw), "kept", n_keep, "consistent", n_cons, "same-area", int(same.sum()),
          "below-bound", below_bound)
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
