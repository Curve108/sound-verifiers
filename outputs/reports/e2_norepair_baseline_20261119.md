# E2 No-Repair Baseline Report: Auditor-v2 Events Before and After Repair
# Generated 2026-11-19 12:37 by scripts/11_e2_norepair_baseline.py
# Inputs: frozen E2 checkpoints (outputs/e2/), cohort e2_cohort_20260716.csv,
# the source pipeline's trip_flags_v2.csv and full_audit_results_v2.csv. No model called; no
# random step. After-repair totals hard-asserted against
# e2_robustness_metrics_20260717.csv and the per-model metrics CSVs; the
# pre-repair total against the source pipeline's shipped audit for the same persons.

## Events by backend (auditor-v2 referee, same persons in every column)
| model                 |   n_persons |   no repair |   after corrected-point repair |   after interval-aware repair |
|:----------------------|------------:|------------:|-------------------------------:|------------------------------:|
| Llama-3.3-70B         |         250 |         332 |                            191 |                           174 |
| Mistral-Small-3.2-24B |         250 |         332 |                            211 |                           210 |
| Gemma-3-27B           |         249 |         331 |                            284 |                           250 |
| Phi-4-14B             |         250 |         332 |                            204 |                           205 |
| Granite-4.1-8B        |         249 |         330 |                            269 |                           279 |

## Primary backend, per rule (Llama-3.3-70B, 250 persons)
| stage                        |   n_persons |   n_k1 |   n_k2 |   n_k3 |   n_b1 |   n_b2 |   n_t3 |   n_l1 |   n_l2 |   b3_viol |   b4_viol |   l3_viol |   auditor_v2_events |   persons_with_event |   corrected_point_events |
|:-----------------------------|------------:|-------:|-------:|-------:|-------:|-------:|-------:|-------:|-------:|----------:|----------:|----------:|--------------------:|---------------------:|-------------------------:|
| no repair                    |         250 |     11 |      1 |      0 |     48 |    224 |      6 |      0 |      0 |        21 |         0 |        21 |                 332 |                  203 |                      474 |
| after corrected-point repair |         250 |      1 |      0 |      0 |     33 |     97 |      0 |      6 |      0 |        53 |         0 |         1 |                 191 |                  126 |                      212 |
| after interval-aware repair  |         250 |      1 |      0 |      0 |     32 |     87 |      0 |      6 |      0 |        48 |         0 |         0 |                 174 |                  113 |                      273 |

- No repair leaves 332 auditor-v2 events in the cohort and, by
  definition, zero distortion on every distortion metric.
- Corrected-point repair leaves 191; interval-aware repair leaves 174.

## Conventions
- Auditor-v2 events include the point-valued dwell rules (B1, B2); call them
  auditor-v2 events, never provable violations.
- Repaired trips are reconstructed as single-leg trips without reported leg
  times (the source pipeline's reconstruct_and_reaudit mapping), so the transfer rule (T3) can
  fire before repair and cannot fire after it. The per-rule table shows how
  much of the before-after difference that accounts for.
- corrected_point_events is the secondary corrected-point referee, E3 (0,0,0).
- Gemma and Granite rows use 249 persons (one paired exclusion each: 201135,
  44946), as in the frozen robustness table.

## Outputs
- outputs/reports/e2_norepair_baseline_metrics_20261119.csv (source of truth)
- outputs/reports/e2_norepair_baseline_20261119.md