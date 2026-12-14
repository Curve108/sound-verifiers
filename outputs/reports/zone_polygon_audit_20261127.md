# Zone-Polygon Audit Report: A1 on Public Boundary Polygons
# Generated 2026-11-27 10:53 by scripts/15_zone_polygon_audit.py
# Survey data: data/02_intermediate/ (read in place).
# Polygons: data/01_raw/admdong_boundaries_20210701/HangJeongDong_ver20210701.geojson
# (github.com/vuski/admdongkor, CC BY 4.0, from Statistics Korea SGIS; SHA-256 5e4e30ea5e828ae4...).
# Baselines hard-asserted (disc row and half-P row). No model called; no random step.

## Do the public polygons describe the register's zones?
- All 79 register codes match one polygon; every polygon is one connected
  part without holes (asserted), which settles the connectivity assumption of
  enclosing_radius_audit_20261119.md for these boundaries.
- Register centroid inside the polygon: 79 of 79 zones.
- Polygon area / register area: median 1.001, range 0.806 to 2.666.
- Polygon perimeter / register Length: median 0.931 (the public file is generalised, so its outlines are shorter).
- Polygon centroid to register centroid: median 51 m, max 2628 m.
- Agreement rule (area within 10%, centroid within 0.25 equal-area
  radii): 59 zones agree, 20 do not (3023060000, 3011066500, 3011055100, 3011053000, 3017059000, 3017057000, 3017057500, 3017052000, 3017053000, 3017064000, 3017054000, 3017058700, 3020054600, 3020054700, 3020061000, 3020053000, 3020052000, 3014063000, 3014062000, 3014069000).
  A disagreeing zone means the survey's zone and the July 2021 dong differ; its
  polygon is not evidence about the survey zone.
- Radius about the register centroid, median: equal-area 715 m, polygon 1319 m, P/2 3342 m.
- The equal-area disc contains its polygon in 0 of 79 zones.
- Zone pairs at polygon distance 0 (touching or overlapping): 220 of 3081.

## Results (events; persons where marked)
| geometry                            |   n_k1 |   n_k2 |   n_k3 |   n_l1 |   k1_both_zones_agree |   walk_flag_pct |   walk_n |   broken_mixed |   broken_strict |   n_persons |   broken_mixed_pct |   broken_strict_pct |
|:------------------------------------|-------:|-------:|-------:|-------:|----------------------:|----------------:|---------:|---------------:|----------------:|------------:|-------------------:|--------------------:|
| disc (equal-area, submitted A1)     |     55 |     12 |      0 |      0 |                    23 |            1.64 |     3358 |           1313 |            1139 |        4057 |               32.4 |                28.1 |
| polyrad (polygon radius, all zones) |     31 |      5 |      0 |      0 |                    18 |            0.92 |     3358 |           1302 |            1125 |        4057 |               32.1 |                27.7 |
| polyrad* (disagreeing zones -> P/2) |     21 |      3 |      0 |      0 |                    18 |            0.63 |     3358 |           1295 |            1118 |        4057 |               31.9 |                27.6 |
| polydist, buffer 0 m                |     39 |      9 |      0 |      0 |                    19 |            1.16 |     3358 |           1307 |            1133 |        4057 |               32.2 |                27.9 |
| polydist, buffer 50 m               |     39 |      9 |      0 |      0 |                    19 |            1.16 |     3358 |           1307 |            1133 |        4057 |               32.2 |                27.9 |
| polydist, buffer 100 m              |     39 |      9 |      0 |      0 |                    19 |            1.16 |     3358 |           1307 |            1133 |        4057 |               32.2 |                27.9 |
| polydist, buffer 250 m              |     38 |      6 |      0 |      0 |                    18 |            1.13 |     3358 |           1305 |            1131 |        4057 |               32.2 |                27.9 |
| polydist, buffer 500 m              |     34 |      5 |      0 |      0 |                    18 |            1.01 |     3358 |           1303 |            1128 |        4057 |               32.1 |                27.8 |
| half-P (register only)              |      0 |      0 |      0 |      0 |                     0 |            0    |     3358 |           1284 |            1107 |        4057 |               31.6 |                27.3 |

- k1_both_zones_agree: walk-speed flags whose two zones both pass the agreement
  rule.
- polyrad flags are a subset of polydist-0 flags, and each larger buffer flags a
  subset of the smaller one (both asserted).

## Reading
- polydist is the displacement bound A1 intends: both endpoints anywhere inside
  their zones. polyrad is the same bound through an enclosing circle, the form
  Lemma 1 uses.
- The polygon rows are conditional on the public file describing the survey's
  zones. The buffer rows show how much boundary error the result tolerates; the
  polyrad* row removes the disagreeing zones from the polygon evidence.
- The disc row is not sound for these polygons wherever the disc does not
  contain its zone; its flags outside the polygon rows are uncertified, not
  shown false.

## Outputs
- outputs/reports/zone_polygon_audit_metrics_20261127.csv (source of truth)
- outputs/reports/zone_polygon_audit_zones_20261127.csv (per-zone agreement and radii)
- outputs/reports/zone_polygon_audit_20261127.md