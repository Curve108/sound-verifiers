"""Figure 3: walk-share difference between the two repair conditions, by model family.

Reads the two frozen seven-family tables and draws, for each family, the
corrected-point minus interval-aware walk share after repair with its paired
95% bootstrap interval: over the full cohort and over the persons repaired in
both conditions. No number is computed beyond the difference of the two
frozen walk-share drops; the anchors below stop the script if a table changes.

Inputs : outputs/reports/e2_robustness_metrics_20261210.csv
         outputs/reports/e2_both_broken_metrics_20261210.csv
Outputs: outputs/figures/publication/fig_c_walk_share_families.{pdf,png}
Run    : python scripts/23_walk_share_families.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "outputs" / "reports"
FIGDIR = ROOT / "outputs" / "figures" / "publication"

FAMILIES = [
    ("llama-3.3-70b-or", "Llama"), ("mistral-small-or", "Mistral"),
    ("gemma-3-27b-or", "Gemma"), ("phi-4-or", "Phi-4"),
    ("granite-8b-or", "Granite"), ("gpt-oss-120b-or", "GPT-OSS"),
    ("qwen3-235b-or", "Qwen3"),
]
C_COHORT, C_BOTH = "#2563eb", "#4b5563"


def load() -> pd.DataFrame:
    cohort = pd.read_csv(REPORTS / "e2_robustness_metrics_20261210.csv")
    cohort["key"] = cohort["source"].str.extract(r"metrics_(.+)_\d{8}\.csv")
    cohort = cohort.set_index("key")
    both = pd.read_csv(REPORTS / "e2_both_broken_metrics_20261210.csv").set_index("model_key")
    rows = []
    for key, label in FAMILIES:
        lo, hi = json.loads(cohort.loc[key, "walk_diff_ci"])
        rows.append({
            "label": label,
            "cohort": round(cohort.loc[key, "walk_drop_si_pp"] - cohort.loc[key, "walk_drop_cp_pp"], 1),
            "cohort_lo": lo, "cohort_hi": hi,
            "both": both.loc[key, "walk_diff_cp_minus_si_pp"],
            "both_lo": both.loc[key, "walk_diff_ci_lo_pp"],
            "both_hi": both.loc[key, "walk_diff_ci_hi_pp"],
        })
    res = pd.DataFrame(rows)

    assert len(res) == 7
    primary = res.iloc[0]
    assert (primary["cohort"], primary["cohort_lo"], primary["cohort_hi"]) == (-10.8, -14.2, -8.0)
    assert round(primary["both"], 1) == -3.3
    assert (res["cohort_hi"] < 0).all()
    assert (res["both"] > res["cohort"]).all()
    assert list(res.loc[res["both_hi"] >= 0, "label"]) == ["Mistral"]
    return res


def draw(res: pd.DataFrame) -> None:
    FIGDIR.mkdir(parents=True, exist_ok=True)
    rc = {"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
          "axes.spines.left": False, "pdf.fonttype": 42, "ps.fonttype": 42}
    with plt.rc_context(rc):
        fig, ax = plt.subplots(figsize=(3.3, 2.1), layout="constrained")
        y = range(len(res) - 1, -1, -1)
        for offset, col, color, marker, face, name in [
            (0.17, "cohort", C_COHORT, "o", C_COHORT, "Full cohort"),
            (-0.17, "both", C_BOTH, "s", "white", "Repaired in both"),
        ]:
            ax.errorbar(
                res[col], [v + offset for v in y],
                xerr=[res[col] - res[f"{col}_lo"], res[f"{col}_hi"] - res[col]],
                fmt=marker, color=color, markerfacecolor=face, markeredgewidth=0.9,
                markersize=4, elinewidth=1.0, capsize=1.8, capthick=0.8, label=name)
        ax.axvline(0, color="#1f2937", linewidth=0.8)
        ax.set_yticks(list(y), res["label"])
        ax.tick_params(axis="y", length=0)
        ax.set_ylim(-0.6, len(res) - 0.4)
        ax.set_xlim(-17, 1.5)
        ax.set_xticks([-16, -12, -8, -4, 0])
        ax.grid(axis="x", alpha=0.25, linewidth=0.5)
        ax.set_xlabel("Difference in walk share (points)")
        fig.legend(loc="outside upper center", ncols=2, frameon=False,
                   handletextpad=0.3, columnspacing=1.2, borderaxespad=0.0)
        for ext in ("pdf", "png"):
            fig.savefig(FIGDIR / f"fig_c_walk_share_families.{ext}", dpi=600)
    plt.close(fig)


if __name__ == "__main__":
    draw(load())
