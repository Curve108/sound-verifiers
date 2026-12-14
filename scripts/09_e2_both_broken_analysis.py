"""Freeze the E2 within-exposure comparison on persons repaired in both conditions.

This secondary analysis addresses the coverage difference in the pipeline-level
comparison: the corrected-point (CP) condition repairs all 250 cohort persons,
whereas the interval-aware (SI, historical artifact label) condition repairs
203. Here each model is evaluated only on persons with completed repairs under
both conditions. No model is called; the script reads the frozen E2 checkpoints.

Usage:
  python scripts/09_e2_both_broken_analysis.py

Outputs:
  outputs/reports/e2_both_broken_metrics_20261210.csv
  outputs/reports/e2_both_broken_20261210.md

The 20260727 five-family freeze stays on disk untouched; its nine values per
family are the first five LOCKS rows and must still reproduce.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
ROOT02 = ROOT
REPORT_DIR = ROOT / "outputs" / "reports"
STAMP = "20261210"
N_BOOT = 10_000
SEED = 42

MODELS = (
    ("llama-3.3-70b-or", []),
    ("mistral-small-or", []),
    ("gemma-3-27b-or", [201135]),
    ("phi-4-or", []),
    ("granite-8b-or", [44946]),
    ("gpt-oss-120b-or", []),
    ("qwen3-235b-or", []),
)

# Locks are rounded only at the precision emitted by this frozen analysis.
# If any lock fails, stop: do not adjust the expected value to force a pass.
LOCKS = {
    "llama-3.3-70b-or": (203, 34.672, 17.455, 20.765, -3.310, -5.253, -1.522, 0.3664, 0.3063),
    "mistral-small-or": (203, 34.672, 16.460, 18.454, -1.995, -4.560, 0.326, 0.3765, 0.3376),
    "gemma-3-27b-or": (202, 34.884, 18.462, 24.224, -5.762, -8.087, -3.586, 0.3391, 0.2212),
    "phi-4-or": (203, 34.672, 22.383, 24.842, -2.459, -4.736, -0.364, 0.2741, 0.2209),
    "granite-8b-or": (202, 34.512, 23.748, 29.078, -5.330, -8.624, -2.437, 0.2450, 0.1276),
    "gpt-oss-120b-or": (203, 34.672, 16.969, 20.066, -3.098, -5.626, -0.617, 0.3957, 0.3446),
    "qwen3-235b-or": (203, 34.672, 19.468, 21.990, -2.523, -4.870, -0.273, 0.3150, 0.2718),
}


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    sys.path.pop(0)
    return module


e2 = _load_module("e2_analysis", ROOT / "scripts" / "05_e2_analysis.py")


def _per_person_walks(trips: pd.DataFrame, ids: list[int]) -> pd.DataFrame:
    work = trips.copy()
    work["main_mode_code"] = pd.to_numeric(work["main_mode_code"], errors="coerce")
    grouped = work.assign(walk=work["main_mode_code"].eq(1)).groupby("idx")["walk"].agg(["sum", "size"])
    return grouped.reindex(ids, fill_value=0).rename(columns={"sum": "walks", "size": "trips"})


def _walk_share(per: pd.DataFrame) -> float:
    return float(per["walks"].sum() / per["trips"].sum() * 100)


def _mode_l1(after: pd.DataFrame, before: pd.DataFrame) -> float:
    after_mode = pd.to_numeric(after["main_mode_code"], errors="coerce").value_counts(normalize=True)
    before_mode = pd.to_numeric(before["main_mode_code"], errors="coerce").value_counts(normalize=True)
    modes = after_mode.index.union(before_mode.index)
    return float(
        (after_mode.reindex(modes, fill_value=0) - before_mode.reindex(modes, fill_value=0))
        .abs()
        .sum()
    )


def _paired_walk_ci(cp: pd.DataFrame, si: pd.DataFrame) -> tuple[float, float]:
    paired = cp.join(si, lsuffix="_cp", rsuffix="_si")
    ids = paired.index.to_numpy()
    rng = np.random.default_rng(SEED)
    values = np.empty(N_BOOT)
    for i in range(N_BOOT):
        draw = paired.loc[rng.choice(ids, len(ids), replace=True)]
        cp_share = draw["walks_cp"].sum() / draw["trips_cp"].sum()
        si_share = draw["walks_si"].sum() / draw["trips_si"].sum()
        values[i] = (cp_share - si_share) * 100
    lo, hi = np.percentile(values, [2.5, 97.5])
    return float(lo), float(hi)


def _assert_lock(row: dict) -> None:
    observed = (
        row["n_persons"],
        round(row["walk_before_pct"], 3),
        round(row["walk_cp_pct"], 3),
        round(row["walk_si_pct"], 3),
        round(row["walk_diff_cp_minus_si_pp"], 3),
        round(row["walk_diff_ci_lo_pp"], 3),
        round(row["walk_diff_ci_hi_pp"], 3),
        round(row["mode_l1_cp"], 4),
        round(row["mode_l1_si"], 4),
    )
    expected = LOCKS.get(row["model_key"])
    if expected is None:
        print(f"[lock] {row['model_key']} first freeze: {observed}")
        return
    assert observed == expected, (
        f"{row['model_key']} frozen-value mismatch\n"
        f"observed={observed}\nexpected={expected}"
    )


def _markdown_table(rows: list[dict]) -> list[str]:
    lines = [
        "| Model | n | Exclusions | Walk before | CP | Interval-aware | CP-SI (pp) | 95% CI | Mode L1 CP / interval-aware |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        exclusions = row["excluded_person_ids"] or "none"
        lines.append(
            f"| {row['model_key']} | {row['n_persons']} | {exclusions} | "
            f"{row['walk_before_pct']:.3f}% | {row['walk_cp_pct']:.3f}% | "
            f"{row['walk_si_pct']:.3f}% | {row['walk_diff_cp_minus_si_pp']:.3f} | "
            f"[{row['walk_diff_ci_lo_pp']:.3f}, {row['walk_diff_ci_hi_pp']:.3f}] | "
            f"{row['mode_l1_cp']:.4f} / {row['mode_l1_si']:.4f} |"
        )
    return lines


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    cohort = pd.read_csv(e2._latest("e2_cohort_*.csv"))
    both_broken = set(cohort.loc[cohort["si_broken"], "idx"].astype(int))
    assert len(cohort) == 250 and len(both_broken) == 203

    persons = pd.read_csv(ROOT02 / "data" / "02_intermediate" / "persons_canonical_v2.csv")
    zones = pd.read_csv(ROOT02 / "data" / "02_intermediate" / "zones_canonical_v2.csv")
    original_all = pd.read_csv(ROOT02 / "data" / "03_processed" / "trip_flags_v2.csv")

    rows: list[dict] = []
    for model_key, expected_exclusions in MODELS:
        cp_records = e2.load_condition("cp", model_key)
        si_records = e2.load_condition("si", model_key)
        excluded = sorted(
            (both_broken - set(cp_records)) | (both_broken - set(si_records))
        )
        assert excluded == expected_exclusions, (
            f"{model_key}: exclusions changed; observed {excluded}, "
            f"expected {expected_exclusions}"
        )

        ids = sorted(both_broken - set(excluded))
        cp_records = [cp_records[i] for i in ids]
        si_records = [si_records[i] for i in ids]
        cp_trips = e2.rr.reconstruct(cp_records, persons, zones)
        si_trips = e2.rr.reconstruct(si_records, persons, zones)
        before_trips = original_all[original_all["idx"].isin(ids)].copy()

        cp_per = _per_person_walks(cp_trips, ids)
        si_per = _per_person_walks(si_trips, ids)
        before_per = _per_person_walks(before_trips, ids)
        ci_lo, ci_hi = _paired_walk_ci(cp_per, si_per)

        cp_walk = _walk_share(cp_per)
        si_walk = _walk_share(si_per)
        row = {
            "model_key": model_key,
            "n_persons": len(ids),
            "excluded_person_ids": ",".join(map(str, excluded)),
            "walk_before_pct": _walk_share(before_per),
            "walk_cp_pct": cp_walk,
            "walk_si_pct": si_walk,
            "walk_diff_cp_minus_si_pp": cp_walk - si_walk,
            "walk_diff_ci_lo_pp": ci_lo,
            "walk_diff_ci_hi_pp": ci_hi,
            "mode_l1_cp": _mode_l1(cp_trips, before_trips),
            "mode_l1_si": _mode_l1(si_trips, before_trips),
        }
        _assert_lock(row)
        rows.append(row)
        print(
            f"[{model_key}] n={len(ids)}, exclusions={excluded or 'none'}, "
            f"walk {row['walk_before_pct']:.3f}% -> "
            f"CP {cp_walk:.3f}% / interval-aware {si_walk:.3f}%, "
            f"CP-SI {row['walk_diff_cp_minus_si_pp']:.3f} pp "
            f"[{ci_lo:.3f}, {ci_hi:.3f}]"
        )

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORT_DIR / f"e2_both_broken_metrics_{STAMP}.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    n_fam = len(rows)
    n_lower = sum(r["walk_diff_cp_minus_si_pp"] < 0 for r in rows)
    n_excl = sum(r["walk_diff_ci_hi_pp"] < 0 or r["walk_diff_ci_lo_pp"] > 0 for r in rows)
    spans = ", ".join(r["model_key"] for r in rows
                      if r["walk_diff_ci_lo_pp"] <= 0 <= r["walk_diff_ci_hi_pp"])
    n_l1 = sum(r["mode_l1_cp"] > r["mode_l1_si"] for r in rows)

    report_lines = [
        "# E2 Within-Exposure Analysis: Persons Repaired in Both Conditions",
        "",
        f"Generated by `scripts/09_e2_both_broken_analysis.py`; frozen {STAMP}.",
        "",
        "This secondary analysis restricts each backend to the persons with completed",
        "repairs under both the corrected-point and interval-aware verifier conditions.",
        "It therefore holds repair exposure fixed. The analysis makes no new model calls;",
        "it reconstructs the frozen E2 checkpoint outputs.",
        "",
        f"Method: trip-weighted mode shares; paired person-cluster bootstrap with",
        f"B={N_BOOT:,}, seed={SEED}, percentile 95% intervals. The denominator is",
        "203 both-broken persons before backend-specific paired exclusions (202 for",
        "Gemma and Granite). Mode-share L1 is computed against the same subgroup's",
        "pre-repair trip distribution.",
        "",
        "## Results",
        "",
        *_markdown_table(rows),
        "",
        f"The corrected-point condition yields a lower post-repair walk share in {n_lower}",
        f"of {n_fam} families. {n_excl} paired intervals exclude zero; the interval",
        f"includes zero for: {spans or 'none'}. In the primary Llama backend,",
        "walking is 17.5% after corrected-point repair versus 20.8% after",
        "interval-aware repair among the same 203 persons (difference -3.3",
        "percentage points, 95% CI [-5.3, -1.5]). Mode-share L1 is larger under",
        f"corrected-point repair in {n_l1} of {n_fam} families.",
        "",
        "## Interpretation boundary",
        "",
        "This is a secondary within-exposure analysis, not a preregistered endpoint.",
        "The smaller gap than in the 250-person pipeline comparison shows that",
        "condition-specific coverage contributes to the cohort-level result. The",
        "remaining paired difference is evidence that alert content also changes",
        "repair direction among equally exposed persons; it does not identify a",
        "general causal effect beyond this cohort and these prompts.",
    ]
    report_path = REPORT_DIR / f"e2_both_broken_{STAMP}.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"\nCSV: {csv_path}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
