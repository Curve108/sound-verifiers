# E2 Robustness — direction-of-effect across 7 model families
# Generated 2026-12-10 14:51 by scripts/06_e2_robustness_table.py
# Inputs: the frozen per-model metrics CSVs (source column).
# Same cohort, same conditions, same prompts for every model. Paired
# exclusions (unrecoverable malformed output, one person each):
# gemma 201135, granite 44946. z-ai/glm-4.7-flash was dropped at its
# 25-person pilot (19 of 25 usable) and never analysed. GPT-OSS-120B and
# Qwen3-235B joined on 2026-12-10 under the same rules.

                model       role  walk_drop_cp_pp  walk_drop_si_pp walk_diff_ci  h2a_mode  L1_cp  L1_si  L1_ratio      jsd_diff_ci           h2b_jsd  resid_cp  resid_si  resid_delta     h3_no_tax cpo_touched   cpo_walk                                                     source
        Llama-3.3-70B    primary             19.6              8.8 [-14.2,-8.0] SUPPORTED 0.4123 0.2033       2.0 [-0.0068,0.0337] INDISTINGUISHABLE       191       174          -17     SUPPORTED       36/47 76.5->37.5 e2_controlled_repair_metrics_llama-3.3-70b-or_20260716.csv
Mistral-Small-3.2-24B robustness             22.8             11.9 [-14.4,-7.7] SUPPORTED 0.4689 0.2531       1.9 [-0.0227,0.0219] INDISTINGUISHABLE       211       210           -1     SUPPORTED       42/47 76.5->24.8 e2_controlled_repair_metrics_mistral-small-or_20260716.csv
          Gemma-3-27B robustness             19.9              7.5 [-15.8,-9.4] SUPPORTED 0.4098 0.1591       2.6 [-0.0222,0.0253] INDISTINGUISHABLE       284       250          -34     SUPPORTED       38/47 76.5->32.8   e2_controlled_repair_metrics_gemma-3-27b-or_20260717.csv
            Phi-4-14B robustness             15.5              6.6 [-12.2,-6.2] SUPPORTED 0.3370 0.1566       2.2 [-0.0057,0.0544] INDISTINGUISHABLE       204       205            1 NOT SUPPORTED       39/47 76.5->38.0         e2_controlled_repair_metrics_phi-4-or_20260717.csv
       Granite-4.1-8B robustness             15.8              3.8 [-16.0,-8.7] SUPPORTED 0.3421 0.0925       3.7 [-0.0043,0.0545] INDISTINGUISHABLE       269       279           10 NOT SUPPORTED       40/47 76.5->29.8    e2_controlled_repair_metrics_granite-8b-or_20260717.csv
         GPT-OSS-120B robustness             22.1             10.2 [-15.3,-8.6] SUPPORTED 0.4795 0.2518       1.9 [-0.0203,0.0602] INDISTINGUISHABLE        32        27           -5     SUPPORTED       40/47 76.5->25.8  e2_controlled_repair_metrics_gpt-oss-120b-or_20261210.csv
           Qwen3-235B robustness             18.8              8.8 [-13.1,-7.0] SUPPORTED 0.3873 0.1966       2.0  [0.0040,0.0699]         SUPPORTED       204       219           15 NOT SUPPORTED       36/47 76.5->33.9    e2_controlled_repair_metrics_qwen3-235b-or_20261210.csv

Verdicts unanimous across families on H2a/H2b/H3: False
Reading: the corrected-point verifier produces the larger walk-share
drop (paired CI excludes 0 in 7 of 7 families) and
1.9x-3.7x the mode-share L1 distortion;
trip-count JSD separates the conditions in 1 of 7 families.
H3 is heterogeneous: residual-event deltas (SI minus CP, resid_delta
column) range -34 to +15, positive at Phi-4-14B (+1), Granite-4.1-8B (+10), Qwen3-235B (+15).
No equivalence margin or uncertainty test was defined for residual
events, and model size is confounded with family, so the range is
descriptive: it supports no mechanism claim and no claim that the
interval-aware verifier is free of cost in every family. The primary
model's counts are 174 (SI) and 191 (CP). Headline numbers
stay the primary model's.

## Outputs
- e2_robustness_metrics_20261210.csv (source of truth for the robustness table)