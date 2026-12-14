# E2 Controlled Repair Report — corrected-point vs sound-interval verifier
# Generated 2026-12-10 13:13 by scripts/05_e2_analysis.py
# Design: design/e2_design.md (FROZEN 2026-07-16); model openai/gpt-oss-120b via OpenRouter,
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
       cp           250             0          3.83         2.92                    201                    89               40.6              18.5 [14.6,22.4]               0.3521 [0.3279,0.3950]        0.4795                     32                  44            -15.3             -8.6         -0.0203          0.0602         40.0   47.0             76.5            25.8             4.05         2.99         2.97
       si           203            47          3.83         2.96                    194                    92               40.6              30.4 [25.6,35.5]               0.3331 [0.3076,0.3748]        0.2518                     27                 121              NaN              NaN             NaN             NaN          NaN    NaN              NaN             NaN              NaN          NaN          NaN

## Hypothesis verdicts (design §1)
- H1 (aggressiveness): cohort trips/person after CP 2.92 vs SI 2.96 (before 3.83); both-broken subgroup (n=203): before 4.05, CP 2.99, SI 2.97 -> MIXED
- H2a (mode distortion): walk-share drop CP 22.1pp vs SI 10.2pp; paired diff CI [-15.3,-8.6]pp (excludes 0: True); mode-share L1 0.4795 vs 0.2518 -> SUPPORTED
- H2b (trip-count distortion): JSD CP 0.3521 vs SI 0.3331, paired diff CI [-0.0203,0.0602] -> INDISTINGUISHABLE (CI spans 0)
- H3 (no soundness tax): residual provable events SI 27 vs CP 32 -> SUPPORTED
- H4 (phantom-repair): 40/47 cp_only persons materially modified under CP (trip count, deletion/merge, or mode multiset); trips 2.89 -> 2.64/person; walk share among cp_only trips 76.5% -> 25.8% under CP; under SI all 47 pass through untouched by construction

## Conventions
- Sound referee: auditor v2 flag logic on reconstructed chains
  (reconstruct_and_reaudit mapping: prose->codes, single-leg, P1b
  provable-bound distances). CP referee: E3 (0,0,0) events, secondary.
- Self-reported deletion/merge counts come from the model's own JSON and
  are secondary to the computed trip-count deltas.
- Denominators: walk shares are trip-weighted over the whole cohort's
  trips; JSD is over per-person daily trip counts (250 persons).

## Outputs
- e2_controlled_repair_metrics_gpt-oss-120b-or_20261210.csv (source of truth for E2 numbers)
- fig_e2_repair_distortion_gpt-oss-120b-or.png/.pdf (outputs/figures/publication/)
- Batch checkpoints: outputs/e2/batch_repaired_e2_{cp,si}_*.jsonl