# E2 Third-Arm Report: Repair Driven by the Fully Interval-Sound Audit
# Generated 2026-11-19 13:51 by scripts/14_e2_strict_arm_analysis.py
# Design: design/e2_strict_arm_design.md (frozen 2026-11-19 before the pilot).
# Model meta-llama/llama-3.3-70b-instruct via OpenRouter, temperature 0.1,
# max_tokens 4000. CP and SI checkpoints: 2026-07-16. fs, fe and the SI
# replicate sr: 2026-11-19. Bootstrap: 1,000 person-level resamples, seed 42,
# percentile CIs. CP and SI columns hard-asserted against the frozen 2026-07-16
# metrics CSV.

## 1. Drift check (read this before the arm comparison)
Rows with identical prompts: any difference between the two outputs is
run-to-run or provider drift, not the verifier. Row sr compares the whole
replicate with the July SI run (all 203 prompts identical).
| arm   | compared_with      |   identical_prompt_persons |   walk_share_reference |   walk_share_arm |   walk_diff_pp | walk_diff_ci   |   trips_per_person_reference |   trips_per_person_arm |   same_mode_multiset_persons | walk_ci_excludes_zero   |
|:------|:-------------------|---------------------------:|-----------------------:|-----------------:|---------------:|:---------------|-----------------------------:|-----------------------:|-----------------------------:|:------------------------|
| fs    | July SI            |                        151 |                   19.5 |             18.1 |           -1.4 | [-2.9,-0.1]    |                         2.69 |                   2.68 |                          130 | True                    |
| fs    | November replicate |                        151 |                   18.6 |             18.1 |           -0.5 | [-1.8,0.8]     |                         2.71 |                   2.68 |                          133 | False                   |
| fe    | July SI            |                        143 |                   19.9 |             17.7 |           -2.2 | [-3.9,-0.6]    |                         2.67 |                   2.64 |                          122 | True                    |
| fe    | November replicate |                        143 |                   19   |             17.7 |           -1.3 | [-3.2,0.2]     |                         2.69 |                   2.64 |                          127 | False                   |
| sr    | July SI            |                        203 |                   20.8 |             20   |           -0.8 | [-1.7,0.0]     |                         2.7  |                   2.71 |                          175 | False                   |

- Against July, 2 of 3 paired walk-share CIs exclude zero (design section 5 rule: drift flagged; the like-for-like reference for fs and fe is the same-day replicate sr, not the July SI run).
- Against the same-day replicate, 0 of 2 paired walk-share CIs exclude zero on the identical-prompt persons.

## 2. Arm comparison (same 250 persons in every row)
Reference: cohort before repair, walk share 40.6%, 3.83 trips per person, 332 auditor-v2 events,
276 events under the fully interval-sound referee.
| label                                |   persons_sent |   pass_through |   trips_after |   walk_share_after | walk_ci     |   modeshare_L1 |   jsd_tc_vs_prerepair | jsd_ci          |   residual_auditor_v2_events |   residual_cp_events |   residual_fully_sound_events | walk_diff_vs_cp_pp   | walk_diff_vs_si_july_pp   | walk_diff_vs_sr_nov_pp   |
|:-------------------------------------|---------------:|---------------:|--------------:|-------------------:|:------------|---------------:|----------------------:|:----------------|-----------------------------:|---------------------:|------------------------------:|:---------------------|:--------------------------|:-------------------------|
| corrected point (July)               |            250 |              0 |          2.68 |               21   | [16.7,25.6] |         0.4123 |                0.3503 | [0.3247,0.3926] |                          191 |                  212 |                           178 | nan                  | nan                       | nan                      |
| deployed mixed audit (July)          |            203 |             47 |          2.74 |               31.8 | [26.8,37.0] |         0.2033 |                0.3371 | [0.3083,0.3793] |                          174 |                  273 |                           170 | +10.8 [8.0,14.2]     | nan                       | nan                      |
| deployed mixed audit (Nov replicate) |            203 |             47 |          2.75 |               31.1 | [26.2,36.4] |         0.2062 |                0.3364 | [0.3097,0.3781] |                          192 |                  287 |                           185 | +10.1 [7.3,13.4]     | -0.7 [-1.4,-0.0]          | nan                      |
| fully interval-sound (Nov)           |            174 |             76 |          2.86 |               32.1 | [27.0,37.4] |         0.1868 |                0.298  | [0.2704,0.3426] |                          198 |                  298 |                           159 | +11.1 [8.2,14.6]     | +0.3 [-1.1,1.9]           | +1.0 [-0.3,2.5]          |
| fully sound + enclosing radius (Nov) |            169 |             81 |          2.86 |               33.1 | [28.1,38.7] |         0.1621 |                0.2948 | [0.2689,0.3414] |                          202 |                  303 |                           164 | +12.1 [8.9,15.8]     | +1.3 [-0.5,3.3]           | +2.0 [0.1,4.1]           |

## Conventions
- A condition repairs a person only if its audit marks them broken; the rest
  pass through unedited and count in every cohort-level metric.
- walk_diff columns are paired differences in walk share after repair (row
  minus the named column), percentage points, with bootstrap CIs.
- residual_auditor_v2_events includes the point-valued dwell rules; never call
  them provable violations. The fully sound arms do not send persons whose only
  events are those point-rule events, so those events stay in this column.
- residual_fully_sound_events is NOT in the design's endpoint list; it was added
  after the first results for the reason above and must be labelled post hoc.
- fe raises no kinematic flag in this corpus; it differs from fs only where a
  person's flags were kinematic.
- One backend only. The five-family robustness table remains CP versus SI.

## Outputs
- outputs/reports/e2_strict_arm_metrics_20261119.csv (source of truth, arm comparison)
- outputs/reports/e2_strict_arm_drift_20261119.csv (source of truth, drift check)
- outputs/reports/e2_strict_arm_20261119.md
- Checkpoints: outputs/e2/batch_repaired_e2_{fs,fe,sr}_llama-3.3-70b-or_20261119_*.jsonl