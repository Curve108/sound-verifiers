# E2 Controlled Repair Report — corrected-point vs sound-interval verifier
# Generated 2026-12-10 14:51 by scripts/05_e2_analysis.py
# Design: design/e2_design.md (FROZEN 2026-07-16); model qwen/qwen3-235b-a22b-2507 via OpenRouter,
# temperature 0.1, max_tokens 4000; bootstrap: 1,000 person-level resamples,
# seed 42, percentile CIs; JSD base 2, trip-count PMF bins 0..13+.

Cohort: N=250 (203 both-broken / 47 cp_only), seed 42 stratified sample of
the 1,615 CP-broken persons (e2_cohort_*.csv). Reference distribution =
cohort pre-repair (958 trips, walk share 40.6%).
Exclusions: none.
Secondary context: the source pipeline's clean-cohort walk share 35.7% (labelled,
not the reference). Pipeline semantics: a condition repairs a person only
if its verifier flags them; SI passes the 47 cp_only persons through
untouched. All cohort-level rows cover the same 250 persons.

## Comparison table
condition  persons_sent  pass_through  trips_before  trips_after  self_reported_deleted  self_reported_merges  walk_share_before  walk_share_after     walk_ci  jsd_tc_vs_prerepair          jsd_ci  modeshare_L1  residual_sound_events  residual_cp_events  walk_diff_ci_lo  walk_diff_ci_hi  jsd_diff_ci_lo  jsd_diff_ci_hi  cpo_touched  cpo_n  cpo_walk_before  cpo_walk_after  bb_trips_before  bb_trips_cp  bb_trips_si
       cp           250             0          3.83         2.88                    228                   154               40.6              21.8 [17.3,26.3]               0.3399 [0.3103,0.3838]        0.3873                    204                 226            -13.1             -7.0           0.004          0.0699         36.0   47.0             76.5            33.9             4.05         2.96         3.07
       si           203            47          3.83         3.04                    196                   137               40.6              31.8 [26.7,36.8]               0.3047 [0.2809,0.3471]        0.1966                    219                 329              NaN              NaN             NaN             NaN          NaN    NaN              NaN             NaN              NaN          NaN          NaN

## Hypothesis verdicts (design §1)
- H1 (aggressiveness): cohort trips/person after CP 2.88 vs SI 3.04 (before 3.83); both-broken subgroup (n=203): before 4.05, CP 2.96, SI 3.07 -> SUPPORTED
- H2a (mode distortion): walk-share drop CP 18.8pp vs SI 8.8pp; paired diff CI [-13.1,-7.0]pp (excludes 0: True); mode-share L1 0.3873 vs 0.1966 -> SUPPORTED
- H2b (trip-count distortion): JSD CP 0.3399 vs SI 0.3047, paired diff CI [0.0040,0.0699] -> SUPPORTED
- H3 (no soundness tax): residual provable events SI 219 vs CP 204 -> NOT SUPPORTED
- H4 (phantom-repair): 36/47 cp_only persons materially modified under CP (trip count, deletion/merge, or mode multiset); trips 2.89 -> 2.51/person; walk share among cp_only trips 76.5% -> 33.9% under CP; under SI all 47 pass through untouched by construction

## Conventions
- Sound referee: auditor v2 flag logic on reconstructed chains
  (reconstruct_and_reaudit mapping: prose->codes, single-leg, P1b
  provable-bound distances). CP referee: E3 (0,0,0) events, secondary.
- Self-reported deletion/merge counts come from the model's own JSON and
  are secondary to the computed trip-count deltas.
- Denominators: walk shares are trip-weighted over the whole cohort's
  trips; JSD is over per-person daily trip counts (250 persons).

## Outputs
- e2_controlled_repair_metrics_qwen3-235b-or_20261210.csv (source of truth for E2 numbers)
- fig_e2_repair_distortion_qwen3-235b-or.png/.pdf (outputs/figures/publication/)
- Batch checkpoints: outputs/e2/batch_repaired_e2_{cp,si}_*.jsonl