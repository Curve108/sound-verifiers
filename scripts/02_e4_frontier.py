"""E4 — certification-coverage frontier for the K1 walk-speed check (T4, CPU only).

Sweeps the three continuous knobs that set the width of the K1 evaluation
interval and places every configuration on a (flags issued,
certified-share lower bound) plane, positioning the sound verifier as one
point on a frontier rather than a binary design choice:

  kappa  circuity factor on the centroid crow-fly distance, [1.0, 1.4]
         (1.0 = crow-fly lower bound; 1.2 = the point-distance factor)
  e      edge-correction share, [0, 1]: distance = max(0, kappa*euclid
         - e*(r_o + r_d)); intra-zonal distance = (1-e) * 0.5*sqrt(Area/pi)
         (e=1 concedes that both endpoints may sit on facing zone edges)
  s      clock slack in minutes, [0, 5] (the survey records times on a
         5-minute grid)

Time upper bound = max(window + s, legsum_tt_min) throughout (the reported-
time source R stays ON, matching auditor v2; E3 ablates it separately).
Zero-length windows with no reported time are unverifiable and skipped —
this differs from the p1b preview's 2.5-min floor, so the (1.2, 0, 0)
corner here is NOT the frozen 27.7% figure; E3's naive config replicates
that convention exactly.

The sound endpoint (kappa=1.0, e=1, s=5), auditor v2's K1 verbatim, is
hard-asserted at 55 flags. Each of those flags is certified by the sufficient
sound test. Empirical headline: every swept flag set CONTAINS this set
(missed_sound == 0 for all 75 configs), so the certified-share lower bound
follows the envelope 55/n. Nesting alone does not establish completeness;
flags outside the 55 may or may not be certain violations. The figure draws
the overlap envelope and shows all points on it.

Reads source-pipeline canonical v2 tables in place (never copied).
Outputs (this-repository):
  outputs/reports/e4_frontier_metrics_<STAMP>.csv
  outputs/reports/e4_frontier_<STAMP>.md
  outputs/figures/publication/fig_e4_soundness_frontier.{png,pdf}
"""
from __future__ import annotations

import sys
from datetime import datetime
from itertools import product
from pathlib import Path
from typing import List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
INTER = ROOT / "data" / "02_intermediate"

STAMP = datetime.now().strftime("%Y%m%d")
OUT_CSV = ROOT / "outputs" / "reports" / f"e4_frontier_metrics_{STAMP}.csv"
REPORT = ROOT / "outputs" / "reports" / f"e4_frontier_{STAMP}.md"
FIGDIR = ROOT / "outputs" / "figures" / "publication"

WALK_SPEED_MAX = 1.8   # m/s, K1 (axioms_literature.yaml)
KAPPAS = [1.0, 1.1, 1.2, 1.3, 1.4]
EDGES = [0.0, 0.25, 0.5, 0.75, 1.0]
SLACKS = [0.0, 2.5, 5.0]
SOUND = (1.0, 1.0, 5.0)                 # (kappa, e, s) == auditor v2 K1
ANCHOR_SOUND_FLAGS = 55                 # audit_v2_freeze_20260703.md n_k1
ANCHOR_WALK_N = 3358                    # p1b_distance_report_20260703.md

# sequential single-hue ramp for e (light -> dark = wider geometry interval);
# lightness-monotone per dataviz validator guidance, dark marker edges as
# secondary encoding for the light steps
E_RAMP = {0.0: "#bfdbfe", 0.25: "#93c5fd", 0.5: "#60a5fa", 0.75: "#2563eb", 1.0: "#1e3a8a"}
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
                     "figure.dpi": 300, "savefig.bbox": "tight",
                     "pdf.fonttype": 42, "ps.fonttype": 42})


# ------------------------------------------------------------------
# Data
# ------------------------------------------------------------------
def prepare() -> pd.DataFrame:
    """Single-leg internal walk trips with per-trip geometry primitives."""
    trips = pd.read_csv(INTER / "trips_canonical_v2.csv")
    dist = pd.read_csv(INTER / "trips_distance_v2.csv")
    zones = pd.read_csv(INTER / "zones_canonical_v2.csv").set_index("Code")
    t = trips.merge(dist, on="fid", how="left", validate="one_to_one")
    w = t[(t["main_mode_code"] == 1) & (t["n_legs"] == 1)
          & (t["dist_basis"] != "external")].copy()

    for side, col in (("o", "dep_zone_admin"), ("d", "dest_zone_admin")):
        w[f"x_{side}"] = w[col].map(zones["X"])
        w[f"y_{side}"] = w[col].map(zones["Y"])
        w[f"r_{side}"] = np.sqrt(w[col].map(zones["Area"]) / np.pi)
    w["euclid"] = np.sqrt((w["x_d"] - w["x_o"]) ** 2 + (w["y_d"] - w["y_o"]) ** 2)
    w["is_intra"] = w["dist_basis"] == "intrazonal"

    # geometry primitives must reproduce the frozen distance layer
    assert np.allclose(w["euclid"], w["dist_centroid_m"], atol=1e-6), "euclid != layer"
    lb = np.where(w["is_intra"], 0.0,
                  np.clip(w["euclid"] - w["r_o"] - w["r_d"], 0.0, None))
    assert np.allclose(lb, w["dist_lower_bound_m"], atol=1e-6), "lb != layer"
    mid = np.where(w["is_intra"], 0.5 * w["r_o"], 1.2 * w["euclid"])
    assert np.allclose(mid, w["dist_est_mid_m"], atol=1e-6), "mid != layer"
    return w


def flag_set(w: pd.DataFrame, kappa: float, e: float, s: float) -> pd.Series:
    d = np.where(w["is_intra"], (1.0 - e) * 0.5 * w["r_o"],
                 np.clip(kappa * w["euclid"] - e * (w["r_o"] + w["r_d"]), 0.0, None))
    t_up = np.maximum(w["window_min"] + s, w["legsum_tt_min"].fillna(0.0))
    ok = t_up > 0
    sp = pd.Series(d, index=w.index) / (t_up * 60.0)
    return (sp > WALK_SPEED_MAX).where(ok, False).astype(bool)


# ------------------------------------------------------------------
# Figure
# ------------------------------------------------------------------
def make_figure(res: pd.DataFrame, walk_n: int) -> None:
    FIGDIR.mkdir(parents=True, exist_ok=True)
    # Drawn at the AAAI column width with 9 pt text: the kit requires text
    # inside figures to be at least nine-point at final size.
    with plt.rc_context({"savefig.bbox": "standard"}):
        fig, ax = plt.subplots(figsize=(3.3, 2.1), layout="constrained")

        xs = np.linspace(res["flag_rate_pct"].min(), res["flag_rate_pct"].max(), 300)
        envelope = 100.0 * ANCHOR_SOUND_FLAGS / (walk_n * xs / 100.0)
        ax.plot(xs, envelope, color="#9ca3af", lw=1.2, ls="--", zorder=1,
                label="Envelope 55/n")
        for e_val in EDGES:
            sub = res[res["e"] == e_val]
            ax.scatter(sub["flag_rate_pct"], sub["certified_share_floor_pct"], s=18,
                       color=E_RAMP[e_val], edgecolors="#1f2937", linewidths=0.5,
                       zorder=2, label=f"$e$ = {e_val:g}")

        snd = res[(res["kappa"] == SOUND[0]) & (res["e"] == SOUND[1])
                  & (res["s"] == SOUND[2])].iloc[0]
        ax.annotate("Sound corner", (snd["flag_rate_pct"], snd["certified_share_floor_pct"]),
                    xytext=(10, -4), textcoords="offset points", va="center",
                    fontsize=9, fontweight="bold",
                    arrowprops={"arrowstyle": "-", "color": "#1f2937", "lw": 0.8})
        pt = res[(res["kappa"] == 1.2) & (res["e"] == 0.0) & (res["s"] == 0.0)].iloc[0]
        ax.annotate("Narrow reference\n($\\kappa$=1.2, $e$=0, $s$=0)",
                    (pt["flag_rate_pct"], pt["certified_share_floor_pct"]),
                    xytext=(4, 12), textcoords="offset points", ha="right", fontsize=9,
                    arrowprops={"arrowstyle": "-", "color": "#1f2937", "lw": 0.8})

        ax.set_xlabel("Walk-speed flag rate (%)")
        ax.set_ylabel("Sound-corner\noverlap (%)")
        ax.set_ylim(-3, 104)
        ax.legend(frameon=False, fontsize=9, title="Edge correction", title_fontsize=9,
                  ncols=2, loc="upper right", bbox_to_anchor=(1.0, 0.86),
                  columnspacing=0.8, handletextpad=0.3, borderaxespad=0.0)
        for ext in ("png", "pdf"):
            fig.savefig(FIGDIR / f"fig_e4_soundness_frontier.{ext}")
    plt.close(fig)


# ------------------------------------------------------------------
# Report
# ------------------------------------------------------------------
def write_report(res: pd.DataFrame, walk_n: int, missed_max: int) -> None:
    snd = res[(res["kappa"] == SOUND[0]) & (res["e"] == SOUND[1]) & (res["s"] == SOUND[2])].iloc[0]
    pt = res[(res["kappa"] == 1.2) & (res["e"] == 0.0) & (res["s"] == 0.0)].iloc[0]
    agg = res.loc[res["n_flags"].idxmax()]
    by_e = res.groupby("e").agg(configs=("n_flags", "size"), flags_min=("n_flags", "min"),
                                flags_max=("n_flags", "max"),
                                certified_floor_min_pct=("certified_share_floor_pct", "min"),
                                certified_floor_max_pct=("certified_share_floor_pct", "max")).reset_index()
    lines = [
        "# E4 Frontier Report — Certification vs Coverage of the K1 Verifier",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/02_e4_frontier.py",
        "# Data: data/02_intermediate/*_canonical_v2.csv + trips_distance_v2.csv (read in place)",
        "# Anchors: source-pipeline audit_v2_freeze_20260703.md (K1=55) + p1b_distance_report_20260703.md (n=3358)",
        "",
        "## Sweep definition",
        f"- Grid: kappa (circuity) in {KAPPAS} x e (edge-correction share) in {EDGES}",
        f"  x s (clock slack, min) in {SLACKS} = {len(res)} verifier configurations.",
        "- Distance: inter-zonal max(0, kappa*euclid - e*(r_o+r_d));",
        "  intra-zonal (1-e)*0.5*sqrt(Area/pi). External trips structurally waived (NaN).",
        "- Time upper bound: max(window + s, legsum_tt_min); R stays ON throughout",
        "  (auditor v2 parity) — E3 ablates R separately. Zero-length windows with no",
        "  reported time are unverifiable and skipped (no 2.5-min floor; hence the",
        "  (1.2, 0, 0) corner differs from p1b's 27.7% preview convention — see the",
        "  E3 report for the exact-parity naive corner).",
        "- CERTIFIED-SHARE FLOOR = flags also issued by the sufficient sound endpoint",
        "  (1.0, 1, 5), auditor v2 K1. This overlap is a lower bound because",
        "  soundness alone does not establish completeness.",
        "",
        "## Anchor parity (hard gate; run aborts on FAIL)",
        f"- PASS: sound endpoint flags = {int(snd['n_flags'])} (audit_v2_freeze_20260703.md: {ANCHOR_SOUND_FLAGS})",
        f"- PASS: walk denominator = {walk_n} (p1b_distance_report_20260703.md: {ANCHOR_WALK_N})",
        "- PASS: recomputed geometry primitives match trips_distance_v2.csv",
        "  (euclid == dist_centroid_m; d(1.0,1) == dist_lower_bound_m; d(1.2,0) == dist_est_mid_m).",
        f"- Monotonicity: max |F_sound \\ F| over all configs = {missed_max}",
        "  (sound flags missed by a wider-flagging config; >0 only via the s=0 skip rule).",
        "",
        "## Key points on the plane",
        f"- Sound verifier (1.0, 1, 5): {int(snd['n_flags'])} flags "
        f"({snd['flag_rate_pct']:.1f}%), certified-share floor {snd['certified_share_floor_pct']:.1f}%.",
        f"- Narrow reference corner (1.2, 0, 0): {int(pt['n_flags'])} flags "
        f"({pt['flag_rate_pct']:.1f}%), certified-share floor {pt['certified_share_floor_pct']:.1f}% —",
        f"  {int(pt['n_flags'] - pt['certified_n_floor'])} flags lie outside this",
        "  sufficient test; nesting alone does not classify them as unprovable.",
        f"- Most aggressive corner ({agg['kappa']:g}, {agg['e']:g}, {agg['s']:g}): "
        f"{int(agg['n_flags'])} flags ({agg['flag_rate_pct']:.1f}%), certified-share floor "
        f"{agg['certified_share_floor_pct']:.1f}%.",
        "",
        "## Flag range by edge-correction level (15 configs each: 5 kappa x 3 s)",
        by_e.to_markdown(index=False),
        "",
        "## Reading",
        "- NESTING (the headline): every swept flag set contains the sound set",
        "  (missed_sound = 0 in all 75 configs), so the certified-share floor is",
        "  55/n exactly and every point sits on the overlap envelope. Narrowing the",
        "  intervals adds flags outside the sufficient test; nesting does not determine",
        "  whether each added flag is certain or merely possible. Containment is an",
        "  empirical result, not a tautology:",
        "  the s=0 skip rule (zero-length windows) could have broken containment and",
        "  did not.",
        "- Geometry dominates the trade: the most conservative no-edge-correction",
        "  config (kappa=1.0, e=0, s=5) still issues "
        f"{int(res.loc[(res['kappa'] == 1.0) & (res['e'] == 0.0) & (res['s'] == 5.0), 'n_flags'].iloc[0])} flags — more than the",
        "  least conservative fully-edge-corrected one (kappa=1.4, e=1, s=0, "
        f"{int(res.loc[(res['kappa'] == 1.4) & (res['e'] == 1.0) & (res['s'] == 0.0), 'n_flags'].iloc[0])} flags).",
        "  Circuity and clock slack cannot substitute for conceding endpoint",
        "  geometry, consistent with E3's per-source attribution.",
        "- Coverage price of certification: moving from the narrow reference corner to the",
        f"  sound endpoint withdraws {int(pt['n_flags']) - int(snd['n_flags'])} flags",
        f"  ({pt['flag_rate_pct']:.1f}% -> {snd['flag_rate_pct']:.1f}% of walks); these",
        "  lie outside the sufficient sound-corner test.",
        "",
        "## Outputs",
        f"- outputs/reports/{OUT_CSV.name} (source of truth for E4 numbers)",
        f"- outputs/reports/{REPORT.name}",
        "- outputs/figures/publication/fig_e4_soundness_frontier.png/.pdf",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    w = prepare()
    walk_n = len(w)
    assert walk_n == ANCHOR_WALK_N, f"walk denominator {walk_n} != frozen {ANCHOR_WALK_N}"

    f_sound = flag_set(w, *SOUND)
    assert int(f_sound.sum()) == ANCHOR_SOUND_FLAGS, \
        f"sound flags {int(f_sound.sum())} != frozen {ANCHOR_SOUND_FLAGS}"

    rows = []
    for kappa, e, s in product(KAPPAS, EDGES, SLACKS):
        f = flag_set(w, kappa, e, s)
        n = int(f.sum())
        certified_floor = int((f & f_sound).sum())
        rows.append({"kappa": kappa, "e": e, "s": s, "n_flags": n,
                     "flag_rate_pct": round(100.0 * n / walk_n, 2),
                     "certified_n_floor": certified_floor,
                     "certified_share_floor_pct": round(100.0 * certified_floor / n, 1) if n else np.nan,
                     "missed_sound": int((f_sound & ~f).sum())})
    res = pd.DataFrame(rows)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT_CSV, index=False)
    make_figure(res, walk_n)
    write_report(res, walk_n, int(res["missed_sound"].max()))

    print(f"{len(res)} configs | sound: {int(f_sound.sum())} flags | "
          f"max missed-sound: {int(res['missed_sound'].max())} (0 = all flag sets nest)")
    print(res.groupby("e")["n_flags"].agg(["min", "max"]).to_string())
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
