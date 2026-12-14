"""Publication-figure regenerator — redraws the three manuscript figures
from the FROZEN metrics CSVs (numbers are read, never recomputed), using
each experiment script's own figure function. Created 2026-07-17 when
internal experiment codes (E2/E3/E4) were stripped from in-figure titles;
this is the one command that refreshes figure cosmetics without touching
any frozen report or CSV.

Usage: python 07_publication_figures.py
Rewrites in outputs/figures/publication/:
  fig_e3_source_ablation.{png,pdf}
  fig_e4_soundness_frontier.{png,pdf}
  fig_e2_repair_distortion_llama-3.3-70b-or.{png,pdf}
Copies for Overleaf live beside manuscript/main.tex — re-copy after running.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REPDIR = ROOT / "outputs" / "reports"

E3_CSV = REPDIR / "e3_ablation_metrics_20260703.csv"
E4_CSV = REPDIR / "e4_frontier_metrics_20260722.csv"
E2_CSV = REPDIR / "e2_controlled_repair_metrics_llama-3.3-70b-or_20260716.csv"
E4_WALK_N = 3358          # frozen K1 denominator (p1b_distance_report_20260703.md)
E2_MODEL = "llama-3.3-70b-or"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(mod)
    sys.path.pop(0)
    return mod


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    e3 = _load("e3_ablation", ROOT / "scripts" / "01_e3_ablation.py")
    e4 = _load("e4_frontier", ROOT / "scripts" / "02_e4_frontier.py")
    e2 = _load("e2_analysis", ROOT / "scripts" / "05_e2_analysis.py")

    e3.make_figure(pd.read_csv(E3_CSV))
    print("[ok] fig_e3_source_ablation")

    e4.make_figure(pd.read_csv(E4_CSV), E4_WALK_N)
    print("[ok] fig_e4_soundness_frontier")

    df = pd.read_csv(E2_CSV)
    r_cp = df[df["condition"] == "cp"].iloc[0]
    r_si = df[df["condition"] == "si"].iloc[0]
    e2.make_distortion_figure(r_cp, r_si, float(r_cp["walk_share_before"]), E2_MODEL)
    print(f"[ok] fig_e2_repair_distortion_{E2_MODEL}")
    print("Re-copy the three PDFs beside manuscript/main.tex for Overleaf.")


if __name__ == "__main__":
    main()
