# Audit v2 Freeze Report
# Generated 2026-07-03 10:07 by scripts/auditor_v2.py
# Data: canonical v2 layer (see p1 intake + p1b distance reports)

## Event totals (trip-level axioms)
- n_k1: 55 events across 37 persons
- n_k2: 12 events across 10 persons
- n_k3: 0 events across 0 persons
- n_b1: 265 events across 209 persons
- n_b2: 1463 events across 953 persons
- n_t3: 19 events across 18 persons
- n_l1: 0 events across 0 persons
- n_l2: 0 events across 0 persons

## Person-level axioms
- B3 daily travel > 240 min (provable lb): 127 persons
- B4 > 12 trips: 0 persons
- L3 open tour (external-waived): 131 persons
- DC infant flag (excluded from totals): 44 persons (v1: 49)

## Broken set
- v2 broken persons: 1313 / 4057 (32.4%)
- v2 total violation events: 2072
- v1 broken persons: 2677 / 4057 (66.0%)

## Diff vs v1 (data/03_processed/full_audit_results.csv)
Cross-tab (rows = v1 broken, cols = v2 broken):
```
is_broken_v2  False  True 
is_broken_v1              
False          1373      7
True           1371   1306
```
- Persons leaving the broken set (v1 broken -> v2 clean): 1371
- Persons newly broken (v1 clean -> v2 broken): 7

## Continuity checks vs v1 (verified 2026-07-03)
- B1 + B2 = 265 + 1,463 = 1,728 events — EXACTLY v1's n_behav total. Same
  dwell logic on the same clock fields, now split per axiom and computed
  from verified place-type semantics: full continuity where v1 was sound.
- L2: 0 events in both versions.
- K family: 67 events (55 K1 + 12 K2 + 0 K3) vs 3,947 phantom-era — the
  defect's entire footprint. K2 is newly executable (age wired in); K3's
  12 v1-persons were perimeter artifacts (0 provable).
- L1: 0 vs v1's 59 — every v1 "teleport" sits within the manifest's own
  500 m tolerance once edge-corrected geometry is applied.
- L3: 131 vs v1's 659 — definitional correction, not data change: v2
  implements the manifest math literally (first-trip origin zone ==
  last-trip destination zone, external persons waived); v1's chain-based
  variant was stricter than the declared axiom.
- B3: 127 vs 150 (provable daily lower bound absorbs clock rounding).
- DC: 44 vs 49 (v2 matches any adult on the manifest's five exact fields;
  v1's matching rule was implemented elsewhere — 5-person delta).
- New broken set is B-dominated: 953 persons carry B2 events; K-family
  persons: 47.

## Scope decisions in force
- K4 dropped (untestable at centroid resolution) — P0.2(c).
- T1/T2 dropped (per-transfer waits unobservable in this survey); T3 aggregate form.
- K-family + L1 flag on provable lower bounds only.
- Executed manifest: K1 K2 K3 | B1 B2 B3 B4 | T3 | L1 L2 L3 | DC = 12 of 15 declared axioms; 3 dropped with justification.

## Outputs
- data\03_processed\trip_flags_v2.csv
- data\03_processed\full_audit_results_v2.csv