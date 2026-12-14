# Controlled-repair design

This document records the frozen comparison implemented by
`scripts/04_e2_controlled_repair.py`. It was fixed on 2026-07-16, before the
first model call. The completed model responses are not part of this
repository (see the README, Data).

## Question and conditions

The experiment holds the sampled persons, LLM, prompt, decoding settings, and
analysis pipeline fixed. The manipulated input is the verifier flag set.

- Corrected point (CP): the `(G,C,R)=(0,0,0)` configuration in
  `scripts/01_e3_ablation.py`.
- Interval-aware (SI in filenames): the deployed mixed audit represented by
  `data/03_processed/full_audit_results_v2.csv` and
  `data/03_processed/trip_flags_v2.csv`, which `scripts/auditor_v2.py` writes
  (not included).

Point-valued rules are identical across conditions. The contrast changes the
rules that carry measurement intervals. The SI label is historical; this
condition is not the fully interval-sound strict variant evaluated separately
by `scripts/03_t9_strict_soundness.py`.

## Cohort

The frame contains the 1,615 persons flagged by CP. A seed-42 stratified
sample of 250 persons was frozen before any model call:

- 203 were flagged by both conditions.
- 47 were flagged only by CP.

CP sends all 250 persons to the LLM. The interval-aware condition sends the
203 shared persons and passes the 47 CP-only persons through unchanged. Every
cohort-level metric therefore covers the same 250 persons. The secondary
within-exposure analysis restricts both conditions to persons with completed
repairs in both arms.

## Constants and execution

- Primary backend: `meta-llama/llama-3.3-70b-instruct`.
- Replication backends (July 2026): Mistral Small 3.2 24B, Gemma 3 27B,
  Phi-4 14B, and Granite 4.1 8B.
- Temperature: 0.1.
- Maximum output tokens: 4,000.
- Maximum retries: 3.
- Checkpoint schema: one JSON object per line, flushed after every record.
- Checkpoint names:
  `batch_repaired_e2_{cp|si}_{model}_{YYYYMMDD_HHMMSS}.jsonl`.

The prompt and alert templates are byte-identical across conditions; only
flag membership and the quoted speed value differ. The preparation command
hard-asserts the frozen CP and interval-aware anchors and checks that the
interval-aware broken set is a subset of the CP broken set.

Every backend first runs a 25-person pilot under the CP condition and must
complete it without an error. One candidate, GLM 4.7 Flash, returned
malformed output for 6 of its 25 pilot persons and was dropped before any
analysis. When a full run leaves a person whose response cannot be recovered,
that person is left out of both conditions for that backend (one person each
for Gemma and Granite).

## Roster extension, 2026-12-10

Two larger open-weights models were added as replication backends before the
camera-ready version: `openai/gpt-oss-120b` and `qwen/qwen3-235b-a22b-2507`.
The rules were written down before the first call. The cohort, conditions,
prompts, temperature, and output limit are unchanged; each model passes the
same 25-person pilot or is dropped; an unrecoverable person is left out of
both conditions; both conditions of a model run on the same day; and the
result is reported whichever way it falls. The two models are replications
only. The headline numbers stay those of the primary backend.

## Outcomes

The primary analysis reports:

- mean trips per person and trip-count Jensen-Shannon distance;
- walking share and mode-share L1 distortion;
- residual events under the common audit referee;
- CP-only persons materially changed under CP;
- person-cluster bootstrap 95% intervals (1,000 resamples, seed 42).

The secondary within-exposure analysis uses 10,000 paired person-cluster
bootstrap resamples with seed 42. It is descriptive and was not a
preregistered endpoint.

Frozen results are under `outputs/reports/`.
