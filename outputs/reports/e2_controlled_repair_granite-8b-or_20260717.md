# E2 Controlled Repair Report — corrected-point vs sound-interval verifier
# Generated 2026-07-17 21:40 by scripts/05_e2_analysis.py
# Design: design/e2_design.md (FROZEN 2026-07-16); model ibm-granite/granite-4.1-8b via OpenRouter,
# temperature 0.1, max_tokens 4000; bootstrap: 1,000 person-level resamples,
# seed 42, percentile CIs; JSD base 2, trip-count PMF bins 0..13+.

Cohort: N=249 (202 both-broken / 47 cp_only), seed 42 stratified sample of
the 1,615 CP-broken persons (e2_cohort_*.csv). Reference distribution =
cohort pre-repair (956 trips, walk share 40.5%).
EXCLUDED from both conditions (paired; unrecoverable model errors): [44946].
Secondary context: the source pipeline's clean-cohort walk share 35.7% (labelled,
not the reference). Pipeline semantics: a condition repairs a person only
if its verifier flags them; SI passes the 47 cp_only persons through
untouched. All cohort-level rows cover the same 250 persons.

## Comparison table
condition  persons_sent  pass_through  trips_before  trips_after  self_reported_deleted  self_reported_merges  walk_share_before  walk_share_after     walk_ci  jsd_tc_vs_prerepair          jsd_ci  modeshare_L1  residual_sound_events  residual_cp_events  walk_diff_ci_lo  walk_diff_ci_hi  jsd_diff_ci_lo  jsd_diff_ci_hi  cpo_touched  cpo_n  cpo_walk_before  cpo_walk_after  bb_trips_before  bb_trips_cp  bb_trips_si
       cp           249             0          3.84         3.33                    142                   178               40.5              24.7 [20.3,29.1]               0.2091 [0.1812,0.2737]        0.3421                    269                 304            -16.0             -8.7         -0.0043          0.0545         40.0   47.0             76.5            29.8             4.06         3.46         3.49
       si           202            47          3.84         3.38                    125                   178               40.5              36.7 [31.7,41.9]               0.1769 [0.1547,0.2513]        0.0925                    279                 403              NaN              NaN             NaN             NaN          NaN    NaN              NaN             NaN              NaN          NaN          NaN

## Hypothesis verdicts (design §1)
- H1 (aggressiveness): cohort trips/person after CP 3.33 vs SI 3.38 (before 3.84); both-broken subgroup (n=202): before 4.06, CP 3.46, SI 3.49 -> SUPPORTED
- H2a (mode distortion): walk-share drop CP 15.8pp vs SI 3.8pp; paired diff CI [-16.0,-8.7]pp (excludes 0: True); mode-share L1 0.3421 vs 0.0925 -> SUPPORTED
- H2b (trip-count distortion): JSD CP 0.2091 vs SI 0.1769, paired diff CI [-0.0043,0.0545] -> INDISTINGUISHABLE (CI spans 0)
- H3 (no soundness tax): residual provable events SI 279 vs CP 269 -> NOT SUPPORTED
- H4 (phantom-repair): 40/47 cp_only persons materially modified under CP (trip count, deletion/merge, or mode multiset); trips 2.89 -> 2.79/person; walk share among cp_only trips 76.5% -> 29.8% under CP; under SI all 47 pass through untouched by construction

## Conventions
- Sound referee: auditor v2 flag logic on reconstructed chains
  (reconstruct_and_reaudit mapping: prose->codes, single-leg, P1b
  provable-bound distances). CP referee: E3 (0,0,0) events, secondary.
- Self-reported deletion/merge counts come from the model's own JSON and
  are secondary to the computed trip-count deltas.
- Denominators: walk shares are trip-weighted over the whole cohort's
  trips; JSD is over per-person daily trip counts (250 persons).

## Outputs
- e2_controlled_repair_metrics_granite-8b-or_20260717.csv (source of truth for E2 numbers)
- fig_e2_repair_distortion_granite-8b-or.png/.pdf (outputs/figures/publication/)
- Batch checkpoints: outputs/e2/batch_repaired_e2_{cp,si}_*.jsonl