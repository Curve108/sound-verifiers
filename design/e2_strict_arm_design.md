# Repair driven by the fully interval-sound audit, and the same-day replicate

Addendum to `e2_design.md`, fixed on 2026-11-19 before the pilot. It is
implemented by `scripts/13_e2_strict_arm.py` and analyzed by
`scripts/14_e2_strict_arm_analysis.py`. Results:
`outputs/reports/e2_strict_arm_20261119.md`.

The paper quotes one number from this record: the residual-event count of the
same-day replicate (tag `sr`), which re-ran the 203 interval-aware prompts
four months after the first run. The two further arms below were run in
response to peer review and are reported here in full; they are not results
of the paper.

## 1. Why

The controlled experiment feeds the deployed mixed audit (artifact label SI,
32.4% of persons broken), not the fully interval-sound audit (28.1%). The
paper pairs the two rates but does not run the repair under the second. These
arms run it.

## 2. Conditions

| Tag | Flag set | Persons broken in the corpus (frozen) |
|---|---|---|
| fs | The strict rules of `03_t9_strict_soundness.py` with the equal-area disc, as the paper defines "fully interval-sound" | 1,139 (`t9_strict_soundness_20260703.md`) |
| fe | fs with the geometry rules on the enclosing radius, half the zone perimeter | 1,107 (`enclosing_radius_audit_20261119.md`) |
| sr | The deployed mixed audit again: flag tables and prompts identical to the 2026-07-16 SI run | as SI |

Both new flag sets are subsets of the deployed audit's, rule by rule (asserted
in `prepare`). fe raises no speed flag at all in this corpus.

## 3. Held constant

The 250-person cohort (drawn by `scripts/04_e2_controlled_repair.py`), the prompt
templates, the model (`meta-llama/llama-3.3-70b-instruct` through OpenRouter,
temperature 0.1, 4,000 output tokens), the referee, and the metrics of
`05_e2_analysis.py`. A person is sent to the model only if the arm's audit
marks them broken; the rest pass through unedited.

## 4. Counts from `prepare`

| Tag | Sent | Pass-through | Prompts byte-identical to the SI prompt |
|---|---|---|---|
| fs | 174 | 76 | 151 of 174 |
| fe | 169 | 81 | 143 of 169 |

## 5. The four-month gap

CP and SI ran on 2026-07-16. A run in November reaches the same model name,
but the hosting service may route it to a different host or quantization. The
byte-identical prompts are the control: for those persons the new output and
the July output answer the same prompt, so any difference between them is
run-to-run or provider drift, not the verifier. The analysis reports that
drift before any arm comparison. The rule fixed in advance: if the paired
walk-share difference on the identical-prompt persons has a 95% bootstrap
interval that excludes zero, a same-day replicate of SI is run and the arm
comparison uses the replicate. The rule fired, so `sr` was run the same day
(203 encounters, no errors).

## 6. Endpoints (fixed before the run)

The table of the frozen controlled-repair report, on the same 250 persons:
walk share after repair with paired intervals, mode-share L1, trip-count
Jensen-Shannon distance, trips per person, and residual events under the
common referee beside the no-repair row
(`e2_norepair_baseline_20261119.md`). No new hypothesis was added; the arms
are reported whichever way they fall.

Added after the first results, and labeled post hoc in the report: residual
events under the fully interval-sound referee. The common referee counts
point-rule dwell events that fs and fe never send to repair.

## 7. What these arms cannot show

They do not test other models (the cross-family table stays CP against SI),
and they inherit every limit of the controlled experiment: relative
distortion at a fixed cohort and prompt, with no ground truth for repair
quality.
