# Strict-Soundness Report
# Generated 2026-07-03 20:16 by scripts/03_t9_strict_soundness.py
# Data: ../source-pipeline/data/02_intermediate/ (read in place); baseline hard-asserted
# against source-pipeline audit_v2_freeze_20260703.md (all axioms + broken set).

## Strict variants applied
- T3': slack = delta + sum of leg band half-widths (h: 0.5/2.5/5.0 by band)
  instead of flat 10 min; trips with an unreported leg time (code 0) waived
  (no provable residual lower bound).
- B1'/B2': dwell upper bound (dwell + 10 min) below threshold, not point dwell.
- L2': certain overlap only (dep < prev_arr - 10 min).
- K1 K2 K3 B3 L1 unchanged (already sound, Props 1-3); B4 L3 DC unchanged
  (exactly coded).

## Results (events; persons where marked)
| axiom          |   auditor_v2 |   strict_sound |   delta |
|:---------------|-------------:|---------------:|--------:|
| K1             |           55 |             55 |       0 |
| K2             |           12 |             12 |       0 |
| K3             |            0 |              0 |       0 |
| B1             |          265 |            256 |      -9 |
| B2             |         1463 |           1129 |    -334 |
| T3             |           19 |             18 |      -1 |
| L1             |            0 |              0 |       0 |
| L2             |            0 |              0 |       0 |
| B3 (persons)   |          127 |            127 |       0 |
| B4 (persons)   |            0 |              0 |       0 |
| L3 (persons)   |          131 |            131 |       0 |
| broken persons |         1313 |           1139 |    -174 |

- Broken persons: 1313 (32.4%) auditor v2 ->
  1139 (28.1%) fully interval-sound audit,
  of 4057 persons.
- T3 events removed by the strict slack or missing-leg waiver: 1 of 19 (of which 0 by the missing-leg waiver).
- Multi-leg trips in corpus: 1286; trips with any unreported
  leg time among them: 0.

## Reading
- The B-family point rules carry the remaining unsoundness: making B1/B2
  interval-sound is the single largest change to the broken set, and the
  resulting fully-sound broken rate is the number the manuscript should
  pair with the mixed 32.4% wherever both are quoted.
- T3's flat 10-minute slack was close to sound in practice; the strict
  form changes little, and the missing-leg waiver is the principled fix.
- L2 stays at zero under the tolerance, confirming the Section 7 exposure
  is theoretical on this corpus.

## Outputs
- outputs/reports/t9_strict_soundness_metrics_20260703.csv (source of truth for these numbers)
- outputs/reports/t9_strict_soundness_20260703.md