"""E2 robustness — direction-of-effect agreement across model families.

Reads the frozen per-model metrics CSVs written by 05_e2_analysis.py
and freezes a consolidated comparison. Verdicts are computed from the CSV
columns, never hand-typed. Headline numbers remain the primary model's
(design/e2_design.md); this table claims direction agreement only.

Usage: python 06_e2_robustness_table.py
Outputs: outputs/reports/e2_robustness_<STAMP>.md + _metrics_<STAMP>.csv
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REPDIR = ROOT / "outputs" / "reports"
STAMP = datetime.now().strftime("%Y%m%d")

MODELS = [  # (key, display, role); glm-4.7-flash was dropped at its
    # 25-person pilot (19 of 25 usable) and never analysed
    ("llama-3.3-70b-or", "Llama-3.3-70B", "primary"),
    ("mistral-small-or", "Mistral-Small-3.2-24B", "robustness"),
    ("gemma-3-27b-or", "Gemma-3-27B", "robustness"),
    ("phi-4-or", "Phi-4-14B", "robustness"),
    ("granite-8b-or", "Granite-4.1-8B", "robustness"),
    # added 2026-12-10
    ("gpt-oss-120b-or", "GPT-OSS-120B", "robustness"),
    ("qwen3-235b-or", "Qwen3-235B", "robustness"),
]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    rows = []
    for key, name, role in MODELS:
        hits = sorted(REPDIR.glob(f"e2_controlled_repair_metrics_{key}_*.csv"))
        if not hits:
            raise SystemExit(f"missing metrics CSV for {key} — run 05_e2_analysis.py first")
        df = pd.read_csv(hits[-1])
        cp = df[df["condition"] == "cp"].iloc[0]
        si = df[df["condition"] == "si"].iloc[0]
        rows.append(dict(
            model=name, role=role,
            walk_drop_cp_pp=round(cp["walk_share_before"] - cp["walk_share_after"], 1),
            walk_drop_si_pp=round(si["walk_share_before"] - si["walk_share_after"], 1),
            walk_diff_ci=f"[{cp['walk_diff_ci_lo']:.1f},{cp['walk_diff_ci_hi']:.1f}]",
            h2a_mode=("SUPPORTED" if cp["walk_diff_ci_hi"] < 0 else "NOT SUPPORTED"),
            L1_cp=cp["modeshare_L1"], L1_si=si["modeshare_L1"],
            L1_ratio=round(cp["modeshare_L1"] / si["modeshare_L1"], 1),
            jsd_diff_ci=f"[{cp['jsd_diff_ci_lo']:.4f},{cp['jsd_diff_ci_hi']:.4f}]",
            h2b_jsd=("SUPPORTED" if cp["jsd_diff_ci_lo"] > 0 else "INDISTINGUISHABLE"),
            resid_cp=int(cp["residual_sound_events"]), resid_si=int(si["residual_sound_events"]),
            resid_delta=int(si["residual_sound_events"] - cp["residual_sound_events"]),
            h3_no_tax=("SUPPORTED" if si["residual_sound_events"] <= cp["residual_sound_events"]
                       else "NOT SUPPORTED"),
            cpo_touched=f"{int(cp['cpo_touched'])}/{int(cp['cpo_n'])}",
            cpo_walk=f"{cp['cpo_walk_before']:.1f}->{cp['cpo_walk_after']:.1f}",
            source=hits[-1].name,
        ))
    out = pd.DataFrame(rows)
    verdict_cols = ["h2a_mode", "h2b_jsd", "h3_no_tax"]
    unanimous = all(out[c].nunique() == 1 for c in verdict_cols)

    n = len(out)
    h2a_n = int((out["h2a_mode"] == "SUPPORTED").sum())
    h2b_n = int((out["h2b_jsd"] == "SUPPORTED").sum())
    pos = out[out["resid_delta"] > 0]
    pos_txt = ", ".join(f"{m} ({d:+d})" for m, d in zip(pos["model"], pos["resid_delta"])) or "none"
    primary = out[out["role"] == "primary"].iloc[0]

    csv_path = REPDIR / f"e2_robustness_metrics_{STAMP}.csv"
    out.to_csv(csv_path, index=False)
    md = [
        f"# E2 Robustness — direction-of-effect across {n} model families",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/06_e2_robustness_table.py",
        "# Inputs: the frozen per-model metrics CSVs (source column).",
        "# Same cohort, same conditions, same prompts for every model. Paired",
        "# exclusions (unrecoverable malformed output, one person each):",
        "# gemma 201135, granite 44946. z-ai/glm-4.7-flash was dropped at its",
        "# 25-person pilot (19 of 25 usable) and never analysed. GPT-OSS-120B and",
        "# Qwen3-235B joined on 2026-12-10 under the same rules.",
        "",
        out.to_string(index=False),
        "",
        f"Verdicts unanimous across families on H2a/H2b/H3: {unanimous}",
        "Reading: the corrected-point verifier produces the larger walk-share",
        f"drop (paired CI excludes 0 in {h2a_n} of {n} families) and",
        f"{out['L1_ratio'].min():.1f}x-{out['L1_ratio'].max():.1f}x the mode-share L1 distortion;",
        f"trip-count JSD separates the conditions in {h2b_n} of {n} families.",
        "H3 is heterogeneous: residual-event deltas (SI minus CP, resid_delta",
        f"column) range {out['resid_delta'].min():+d} to {out['resid_delta'].max():+d}, positive at {pos_txt}.",
        "No equivalence margin or uncertainty test was defined for residual",
        "events, and model size is confounded with family, so the range is",
        "descriptive: it supports no mechanism claim and no claim that the",
        "interval-aware verifier is free of cost in every family. The primary",
        f"model's counts are {int(primary['resid_si'])} (SI) and {int(primary['resid_cp'])} (CP). Headline numbers",
        "stay the primary model's.",
        "",
        "## Outputs",
        f"- {csv_path.name} (source of truth for the robustness table)",
    ]
    rep = REPDIR / f"e2_robustness_{STAMP}.md"
    rep.write_text("\n".join(md), encoding="utf-8")
    print(out.to_string(index=False))
    print(f"\nUNANIMOUS: {unanimous}\nReport: {rep}")


if __name__ == "__main__":
    main()
