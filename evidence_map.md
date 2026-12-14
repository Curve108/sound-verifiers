# Evidence map

This map links the paper's quantitative claims to the frozen files in this
repository. Rates must be read with their stated denominators and uncertainty
intervals.

| Evidence | Frozen source |
|---|---|
| Canonical sample: 11,933 trips and 4,057 persons | `outputs/reports/p1b_distance_report_20260703.md`; `outputs/reports/audit_v2_freeze_20260703.md` |
| Corrected-point versus interval-aware flag collapse, by uncertainty source | `outputs/reports/e3_ablation_metrics_20260703.csv` |
| Sweep of 75 verifier configurations and the 55-flag sound corner (Section 5.3) | `outputs/reports/e4_frontier_metrics_20260722.csv` |
| Fully interval-sound variant: 1,139 persons (28.1%) against the deployed mixed audit: 1,313 (32.4%) | `outputs/reports/t9_strict_soundness_metrics_20260703.csv` |
| Walk-ceiling sensitivity at 1.8, 2.0, and 2.2 m/s | `outputs/reports/threshold_sensitivity_20260718.csv` |
| Zone polygons: 39 of the 55 walk-speed flags remain certified, 34 with a 500 m allowance | `outputs/reports/zone_polygon_audit_metrics_20261127.csv`; per zone: `zone_polygon_audit_zones_20261127.csv` |
| Zone radius enlarged to half the perimeter | `outputs/reports/enclosing_radius_audit_metrics_20261119.csv` |
| Primary controlled repair comparison, 250-person cohort | `outputs/reports/e2_controlled_repair_metrics_llama-3.3-70b-or_20260716.csv` |
| Replication across seven model families | `outputs/reports/e2_robustness_metrics_20261210.csv`; one `e2_controlled_repair_metrics_<model>_<date>.csv` per family |
| Persons repaired under both verifiers (within-exposure comparison) | `outputs/reports/e2_both_broken_metrics_20261210.csv` |
| Figure 3, walk-share differences in seven families | the two tables above, drawn by `scripts/23_walk_share_families.py` |
| Re-run of the 203 interval-aware prompts four months later: 192 residual events | `outputs/reports/e2_strict_arm_metrics_20261119.csv`, row `sr` |
| Second dataset, Chicago taxi trips | Not included (see `THIRD_PARTY_NOTICE.md`); `scripts/17_taxi_second_dataset.py` rebuilds the table from the public download |

The seven-family tables replace the five-family tables of July 2026. The July
within-exposure values are asserted inside
`scripts/09_e2_both_broken_analysis.py`, so that script stops if any of them
changes.

## Reading rules

- The deployed interval-aware condition (SI in filenames) mixes interval and
  point-valued rules. It is not the fully interval-sound strict variant.
- Whenever the deployed broken-person rate of 32.4% is used as a soundness
  result, pair it with the strict-variant rate of 28.1%.
- The mode-composition difference in the repair comparison must be reported
  with the trip-count result, which does not separate the two conditions.
- Residual-event differences vary in sign across the model families; do not
  claim a universal no-cost result.
- The within-exposure analysis is secondary and does not replace the
  250-person pipeline comparison.
- `outputs/reports/e2_strict_arm_20261119.md` and
  `e2_norepair_baseline_20261119.md` also report two further repair arms and
  a no-repair row. The paper quotes only the replicate's residual-event count
  from them.
