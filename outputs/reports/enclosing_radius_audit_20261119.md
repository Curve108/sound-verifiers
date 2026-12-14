# Enclosing-Radius Audit Report: A1 Without the Equal-Area Disc
# Generated 2026-11-19 12:37 by scripts/10_enclosing_radius_audit.py
# Data: data/02_intermediate/ (read in place). Baselines hard-asserted
# against audit_v2_freeze_20260703.md (55 / 12 / 0 / 0, 1,313 broken) and
# t9_strict_soundness_20260703.md (1,139 broken). No model called; no random step.

## Why an enclosing radius is available
- The zone register (zones_canonical_v2.csv, 79 zones) carries Length and
  Area for every zone; none is missing.
- Isoperimetric check P^2 >= 4*pi*A holds in every zone (quotient min 1.23, median 2.10, max 3.76), consistent with
  Length being each zone's boundary length. A quotient of 1 is a circle; the
  register's zones are far from circular.
- For a connected zone with boundary length P, two zone points are at most P/2
  apart, and a centroid inside the zone's convex hull is within that diameter
  of every zone point. R = P/2 therefore contains the zone by construction.
- Median radius: equal-area 715 m, enclosing 3342 m
  (median ratio 4.55).

## Assumptions this result still carries (not verified here)
- Each zone is one connected part. A zone made of separate parts can exceed P/2.
- The register centroid lies inside the zone's convex hull.
- Length is the full boundary length in the same metric units as X, Y, Area.
  the companion study's audit identified the raw Length column as the origin-zone perimeter;
  the isoperimetric check above is consistent with that reading for all zones.

## Results (events; persons where marked)
| radius                 |   median_radius_m |   n_k1 |   n_k2 |   n_k3 |   n_l1 |   walk_flag_pct |   walk_n |   broken_mixed |   broken_mixed_pct |   broken_strict |   broken_strict_pct |   n_persons |
|:-----------------------|------------------:|-------:|-------:|-------:|-------:|----------------:|---------:|---------------:|-------------------:|----------------:|--------------------:|------------:|
| equal-area disc x 1    |               715 |     55 |     12 |      0 |      0 |            1.64 |     3358 |           1313 |               32.4 |            1139 |                28.1 |        4057 |
| equal-area disc x 1.25 |               893 |     48 |      8 |      0 |      0 |            1.43 |     3358 |           1309 |               32.3 |            1134 |                28   |        4057 |
| equal-area disc x 1.5  |              1072 |     43 |      6 |      0 |      0 |            1.28 |     3358 |           1306 |               32.2 |            1130 |                27.9 |        4057 |
| equal-area disc x 2    |              1429 |     36 |      3 |      0 |      0 |            1.07 |     3358 |           1301 |               32.1 |            1125 |                27.7 |        4057 |
| equal-area disc x 3    |              2144 |     12 |      0 |      0 |      0 |            0.36 |     3358 |           1291 |               31.8 |            1114 |                27.5 |        4057 |
| enclosing, P/2         |              3342 |      0 |      0 |      0 |      0 |            0    |     3358 |           1284 |               31.6 |            1107 |                27.3 |        4057 |

- Walk-speed flags: 55 of 3358 (1.64%) under the equal-area disc; 0 (0.00%) under the enclosing radius.
- Broken persons, deployed mixed audit: 1313 (32.4%) -> 1284 (31.6%) of 4057.
- Broken persons, fully interval-sound audit: 1139 (28.1%) -> 1107 (27.3%) of 4057.
- Every wider radius flags a subset of the narrower one (asserted).

## Reading
- P/2 is close to the loosest radius that perimeter and area alone can justify,
  so the enclosing row is a floor on what the geometry rules can certify from
  the register, and the equal-area row is a ceiling. The certified walk-speed
  flag rate lies between the two.
- The multiplier rows show how fast the equal-area flags disappear as the
  radius grows; they carry no containment guarantee of their own.
- Rules without a geometry input (B1 B2 B3 B4 T3 L2 L3) are unchanged.

## Outputs
- outputs/reports/enclosing_radius_audit_metrics_20261119.csv (source of truth)
- outputs/reports/enclosing_radius_audit_20261119.md