"""E3 — ablation of uncertainty sources in the sound verifier (T3, CPU only).

Decomposes the corrected-point -> sound false-flag collapse (source-pipeline
p1b_distance_report_20260703.md: 27.7% -> 2.5% walk flags via clock window)
into three independently toggled interval-widening sources, full 2^3
factorial:

  G  geometry interval   K-family distance = provable lower bound
                         (edge-corrected crow-fly; intra-zonal -> 0)
                         instead of the point estimate dist_est_mid_m;
                         L1 displacement = edge-corrected lower bound
                         instead of raw centroid distance.
  C  clock banding       K time base = window + 5 min instead of
                         clip(window, 2.5 min) [p1b preview convention];
                         B3 daily bound = sum(max(window-5, 0)) instead
                         of sum(window); T3 limit += 10 min slack.
  R  reported times /    K time = max(time base, legsum_tt_min) instead
     censoring           of clock only; T3 waives any_tt_censored trips.

(G,C,R)=(1,1,1) reproduces auditor v2 exactly; (0,0,0) is the corrected-
point naive verifier (p1b K1-preview conventions). Anchors from the two
frozen 02 reports are hard-asserted before anything is written.

Axioms with no interval semantics (B1 B2 B4 L2 L3 DC) are computed once
with auditor-v2 logic and held constant; broken-person variation across
configs comes only from K1 K2 K3 B3 T3 L1. The zone-perimeter Length
defect and the K3 mode-set fix are v1 defects (the companion study's diagnosis), not
uncertainty sources — they are not factors here.

Reads source-pipeline canonical v2 tables in place (never copied).
Outputs (this-repository):
  outputs/reports/e3_ablation_metrics_<STAMP>.csv
  outputs/reports/e3_ablation_<STAMP>.md
  outputs/figures/publication/fig_e3_source_ablation.{png,pdf}
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROOT02 = ROOT
INTER = ROOT02 / "data" / "02_intermediate"
AXIOM_YAML = INTER / "axioms_literature.yaml"

STAMP = datetime.now().strftime("%Y%m%d")
OUT_CSV = ROOT / "outputs" / "reports" / f"e3_ablation_metrics_{STAMP}.csv"
REPORT = ROOT / "outputs" / "reports" / f"e3_ablation_{STAMP}.md"
FIGDIR = ROOT / "outputs" / "figures" / "publication"

CLOCK_SLACK_MIN = 5.0          # auditor v2
T3_ROUNDING_SLACK_MIN = 10.0   # auditor v2
NAIVE_TIME_FLOOR_MIN = 2.5     # p1b K1-preview convention (guards 0-min windows)
ELDERLY_AGE_MIN = 65
K3_MODES = {2, 10, 13, 11}
WALK_MODE = 1

# frozen anchors: source-pipeline audit_v2_freeze_20260703.md + p1b_distance_report_20260703.md
ANCHOR_SOUND = {"n_k1": 55, "n_k2": 12, "n_k3": 0, "b3_persons": 127,
                "n_t3": 19, "n_l1": 0, "broken_persons": 1313,
                "total_events": 2072}
ANCHOR_NAIVE_WALK_PCT = 27.7   # p1b preview, circuity mid via clock window
ANCHOR_LB_WALK_PCT = 2.5       # p1b preview, provable lower bound via clock window
ANCHOR_WALK_N = 3358

CONFIGS = [  # (G, C, R, label) — staircase order for the figure
    (0, 0, 0, "Naive point"),
    (0, 1, 0, "+C clock banding"),
    (0, 0, 1, "+R reported times"),
    (0, 1, 1, "C+R"),
    (1, 0, 0, "+G geometry"),
    (1, 1, 0, "G+C"),
    (1, 0, 1, "G+R"),
    (1, 1, 1, "Sound (G+C+R)"),
]

C_NAIVE, C_MID, C_SOUND = "#9ca3af", "#6b7280", "#2563eb"  # 02 figure palette
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
                     "figure.dpi": 300, "savefig.bbox": "tight",
                     "pdf.fonttype": 42, "ps.fonttype": 42})


# ------------------------------------------------------------------
# Data assembly (mirrors auditor_v2.prepare)
# ------------------------------------------------------------------
def prepare() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    trips = pd.read_csv(INTER / "trips_canonical_v2.csv")
    dist = pd.read_csv(INTER / "trips_distance_v2.csv")
    persons = pd.read_csv(INTER / "persons_canonical_v2.csv")
    zones = pd.read_csv(INTER / "zones_canonical_v2.csv")
    t = trips.merge(dist, on="fid", how="left", validate="one_to_one")
    t = t.sort_values(["idx", "th_seq"]).reset_index(drop=True)
    t["age"] = t["idx"].map(persons.set_index("idx")["SQ3_1"])
    nxt = t.groupby("idx", sort=False)["dep_min"].shift(-1)
    t["dwell_min"] = nxt - t["arr_min"]
    return t, persons, zones


# ------------------------------------------------------------------
# Config-dependent axioms
# ------------------------------------------------------------------
def speed_estimate(t: pd.DataFrame, g: int, c: int, r: int) -> pd.Series:
    """m/s under the config; NaN where the config cannot evaluate."""
    dist = t["dist_lower_bound_m"] if g else t["dist_est_mid_m"]
    base = (t["window_min"] + CLOCK_SLACK_MIN) if c \
        else t["window_min"].clip(lower=NAIVE_TIME_FLOOR_MIN)
    tup = np.maximum(base, t["legsum_tt_min"].fillna(0.0)) if r else base
    ok = (t["dist_basis"] != "external") & (tup > 0)
    return (dist / (tup * 60.0)).where(ok)


def kinematic_flags(t: pd.DataFrame, K: dict, g: int, c: int, r: int
                    ) -> tuple[pd.Series, pd.Series, pd.Series]:
    sp = speed_estimate(t, g, c, r)
    walk = (t["main_mode_code"] == WALK_MODE) & (t["n_legs"] == 1)
    k1 = (walk & (sp > K["walk_speed_max"]["value"])).fillna(False)
    elderly = t["age"] >= ELDERLY_AGE_MIN
    k2 = (walk & elderly & (sp > K["walk_speed_elderly_max"]["value"]) & ~k1).fillna(False)
    auto = t["main_mode_code"].isin(K3_MODES) & (t["n_legs"] == 1)
    k3 = (auto & (sp > K["auto_speed_max"]["value"])).fillna(False)
    return k1, k2, k3


def flag_b3(t: pd.DataFrame, B: dict, c: int) -> pd.Series:
    per_trip = (t["window_min"] - CLOCK_SLACK_MIN).clip(lower=0) if c else t["window_min"]
    return per_trip.groupby(t["idx"]).sum() > B["max_daily_travel_time"]["value"]


def flag_t3(t: pd.DataFrame, T: dict, c: int, r: int) -> pd.Series:
    multi = t["n_legs"] >= 2
    if r:
        multi &= ~t["any_tt_censored"].fillna(False)
    residual = t["window_min"] - t["legsum_tt_min"]
    limit = (T["max_transfer_any"]["value"] * (t["n_legs"] - 1)
             + (T3_ROUNDING_SLACK_MIN if c else 0.0))
    return (multi & (residual > limit)).fillna(False)


def flag_l1(t: pd.DataFrame, zones: pd.DataFrame, LC: dict, g: int) -> pd.Series:
    z = zones.set_index("Code")
    grp = t.groupby("idx", sort=False)
    prev_dest = grp["dest_zone_admin"].shift(1)
    first = grp.cumcount() == 0
    mismatch = (~first) & prev_dest.notna() & t["dep_zone_admin"].notna() \
               & (t["dep_zone_admin"] != prev_dest)
    xo = prev_dest.map(z["X"]); yo = prev_dest.map(z["Y"])
    xd = t["dep_zone_admin"].map(z["X"]); yd = t["dep_zone_admin"].map(z["Y"])
    euclid = np.sqrt((xd - xo) ** 2 + (yd - yo) ** 2)
    if g:
        r1 = np.sqrt(prev_dest.map(z["Area"]) / np.pi)
        r2 = np.sqrt(t["dep_zone_admin"].map(z["Area"]) / np.pi)
        disp = (euclid - r1 - r2).clip(lower=0)
    else:
        disp = euclid
    tol = LC["spatiotemporal_continuity"]["tolerance_distance"]
    return (mismatch & (disp > tol)).fillna(False)


# ------------------------------------------------------------------
# Config-invariant axioms (auditor v2 logic, computed once)
# ------------------------------------------------------------------
def constant_flags(t: pd.DataFrame, ax: dict, persons: pd.DataFrame) -> Dict[str, pd.Series]:
    B, DC = ax["behavioral"], ax["demographic_coupling"]["infant_guardian_rule"]
    dwell = t["dwell_min"].fillna(9999)
    not_home = t["dest_place_type"] != 1
    is_work = t["dest_place_type"] == 2
    b1 = (is_work & not_home & (dwell < B["min_duration_work"]["value"]) & (dwell >= 0)).fillna(False)
    b2 = ((~is_work) & not_home & (dwell < B["min_duration_general"]["value"]) & (dwell >= 0)).fillna(False)
    b4 = t.groupby("idx")["fid"].size() > B["max_daily_trips"]["value"]

    grp = t.groupby("idx", sort=False)
    prev_arr = grp["arr_min"].shift(1)
    first = grp.cumcount() == 0
    l2 = ((~first) & (t["dep_min"] < prev_arr)).fillna(False)

    s = t.sort_values(["idx", "th_seq"])
    first_t = s.groupby("idx").first()
    last_t = s.groupby("idx").last()
    has_external = (s["dist_basis"] == "external").groupby(s["idx"]).any()
    l3 = (first_t["dep_zone_admin"] != last_t["dest_zone_admin"]) & ~has_external

    keys = ["dep_zone_admin", "dest_zone_admin", "dep_min", "arr_min", "main_mode_code"]
    guardians = t.loc[t["age"] >= DC["age_threshold_guardian"], keys].drop_duplicates()
    guardians["guardian_present"] = True
    kids = t[t["age"] <= DC["age_threshold_child"]].merge(guardians, on=keys, how="left")
    kids["guardian_present"] = kids["guardian_present"].notna() & kids["guardian_present"].eq(True)
    dc = kids.groupby("idx")["guardian_present"].apply(lambda x: (~x).any())
    return {"b1": b1, "b2": b2, "b4": b4, "l2": l2, "l3": l3, "dc": dc}


# ------------------------------------------------------------------
# Factorial run
# ------------------------------------------------------------------
def run_config(t: pd.DataFrame, zones: pd.DataFrame, ax: dict,
               const: Dict[str, pd.Series], g: int, c: int, r: int, label: str) -> dict:
    k1, k2, k3 = kinematic_flags(t, ax["kinematic"], g, c, r)
    t3 = flag_t3(t, ax["transfer_logic"], c, r)
    l1 = flag_l1(t, zones, ax["logical_continuity"], g)
    b3 = flag_b3(t, ax["behavioral"], c)

    trip_flags = pd.DataFrame({"k1": k1, "k2": k2, "k3": k3, "b1": const["b1"],
                               "b2": const["b2"], "t3": t3, "l1": l1, "l2": const["l2"]})
    p = trip_flags.groupby(t["idx"]).sum().astype(int)
    person_bool = pd.DataFrame({
        "b3": b3.reindex(p.index, fill_value=False),
        "b4": const["b4"].reindex(p.index, fill_value=False),
        "l3": const["l3"].reindex(p.index, fill_value=False),
    })
    total = p.sum(axis=1) + person_bool.sum(axis=1).astype(int)
    broken = total > 0

    walk_denom = (t["main_mode_code"] == WALK_MODE) & (t["n_legs"] == 1) \
                 & (t["dist_basis"] != "external")
    return {
        "label": label, "G": g, "C": c, "R": r,
        "n_k1": int(k1.sum()), "n_k2": int(k2.sum()), "n_k3": int(k3.sum()),
        "b3_persons": int(person_bool["b3"].sum()), "n_t3": int(t3.sum()),
        "n_l1": int(l1.sum()),
        "walk_flag_pct": round(100.0 * k1[walk_denom].mean(), 1),
        "interval_events": int(k1.sum() + k2.sum() + k3.sum() + t3.sum() + l1.sum()
                               + person_bool["b3"].sum()),
        "total_events": int(total.sum()),
        "broken_persons": int(broken.sum()),
        "broken_pct": round(100.0 * broken.mean(), 1),
        "n_persons": int(len(p)),
    }


def verify_anchors(res: pd.DataFrame, walk_n: int) -> List[str]:
    """Hard parity gates against the frozen 02 reports; raises on failure."""
    checks: List[str] = []
    sound = res[res["label"] == "Sound (G+C+R)"].iloc[0]
    for key, want in ANCHOR_SOUND.items():
        got = int(sound[key])
        status = "PASS" if got == want else "FAIL"
        checks.append(f"- {status}: sound {key} = {got} (audit_v2_freeze_20260703.md: {want})")
        if got != want:
            raise AssertionError(f"anchor mismatch: sound {key}={got}, frozen={want}")
    naive = res[res["label"] == "Naive point"].iloc[0]
    pairs = [(float(naive["walk_flag_pct"]), ANCHOR_NAIVE_WALK_PCT, "naive walk-flag %"),
             (float(res[res["label"] == "+G geometry"].iloc[0]["walk_flag_pct"]),
              ANCHOR_LB_WALK_PCT, "+G (lower bound, clock window) walk-flag %")]
    for got, want, name in pairs:
        status = "PASS" if abs(got - want) < 0.05 else "FAIL"
        checks.append(f"- {status}: {name} = {got} (p1b_distance_report_20260703.md: {want})")
        if status == "FAIL":
            raise AssertionError(f"anchor mismatch: {name}={got}, frozen={want}")
    status = "PASS" if walk_n == ANCHOR_WALK_N else "FAIL"
    checks.append(f"- {status}: single-leg internal walk denominator = {walk_n} "
                  f"(p1b_distance_report_20260703.md: {ANCHOR_WALK_N})")
    if walk_n != ANCHOR_WALK_N:
        raise AssertionError("walk denominator mismatch")
    return checks


# ------------------------------------------------------------------
# Figure
# ------------------------------------------------------------------
def make_figure(res: pd.DataFrame) -> None:
    FIGDIR.mkdir(parents=True, exist_ok=True)
    colors = [C_NAIVE if row["label"] == "Naive point"
              else C_SOUND if row["label"] == "Sound (G+C+R)" else C_MID
              for _, row in res.iterrows()]
    y = np.arange(len(res))[::-1]  # naive on top, sound at bottom
    # Display labels only; the frozen CSV keeps its keys. The (0,0,0) corner is
    # the corrected point verifier of the text, and the
    # (1,1,1) row of the whole-audit panel is the deployed audit, not the
    # fully interval-sound one.
    shown = res["label"].replace({"Naive point": "Corrected point",
                                  "Sound (G+C+R)": "Interval (G+C+R)"})
    # Drawn at the AAAI column width with 9 pt text: the kit requires text
    # inside figures to be at least nine-point at final size.
    panels = [("walk_flag_pct", "Walk-speed\nflag rate (%)"),
              ("broken_pct", "Broken-person\nrate (%)")]
    with plt.rc_context({"savefig.bbox": "standard"}):
        fig, axes = plt.subplots(1, 2, figsize=(3.3, 1.8), sharey=True,
                                 layout="constrained")
        for a, (col, xlabel) in zip(axes, panels):
            a.barh(y, res[col], height=0.7, color=colors)
            for yi, v in zip(y, res[col]):
                a.annotate(f"{v:.1f}", (v, yi), xytext=(2, 0), textcoords="offset points",
                           va="center", fontsize=9)
            a.set_yticks(y, shown)
            a.tick_params(axis="y", length=0)
            a.set_xlabel(xlabel)
            a.set_xlim(0, res[col].max() * 1.55)
            a.xaxis.set_major_locator(MaxNLocator(3))
            a.grid(axis="y", visible=False)
        for ext in ("png", "pdf"):
            fig.savefig(FIGDIR / f"fig_e3_source_ablation.{ext}")
    plt.close(fig)


# ------------------------------------------------------------------
# Report
# ------------------------------------------------------------------
def marginals(res: pd.DataFrame) -> List[str]:
    r = res.set_index(("label"))
    naive, sound = r.loc["Naive point"], r.loc["Sound (G+C+R)"]
    added = {"G": "+G geometry", "C": "+C clock banding", "R": "+R reported times"}
    removed = {"G": "C+R", "C": "G+R", "R": "G+C"}
    lines = ["| Source | added first: walk-flag pp | added first: broken pp "
             "| removed last: walk-flag pp | removed last: broken pp |",
             "|---|---|---|---|---|"]
    for s in ("G", "C", "R"):
        af_w = naive["walk_flag_pct"] - r.loc[added[s], "walk_flag_pct"]
        af_b = naive["broken_pct"] - r.loc[added[s], "broken_pct"]
        rl_w = r.loc[removed[s], "walk_flag_pct"] - sound["walk_flag_pct"]
        rl_b = r.loc[removed[s], "broken_pct"] - sound["broken_pct"]
        lines.append(f"| {s} | -{af_w:.1f} | -{af_b:.1f} | -{rl_w:.1f} | -{rl_b:.1f} |")
    return lines


def write_report(res: pd.DataFrame, checks: List[str]) -> None:
    cols = ["label", "G", "C", "R", "n_k1", "n_k2", "n_k3", "b3_persons", "n_t3",
            "n_l1", "walk_flag_pct", "interval_events", "total_events",
            "broken_persons", "broken_pct"]
    table = res[cols].to_markdown(index=False)
    lines = [
        "# E3 Ablation Report — Per-Source False-Flag Contributions",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/01_e3_ablation.py",
        "# Data: data/02_intermediate/*_canonical_v2.csv + trips_distance_v2.csv (read in place)",
        "# Anchors: source-pipeline audit_v2_freeze_20260703.md + p1b_distance_report_20260703.md",
        "",
        "## Factor definitions (2^3 factorial)",
        "- G geometry interval: K distance = provable lower bound (edge-corrected",
        "  crow-fly, intra-zonal -> 0) vs point estimate dist_est_mid_m (circuity",
        "  1.2); L1 displacement = edge-corrected lower bound vs raw centroid distance.",
        "- C clock banding: K time base = window + 5 min vs clip(window, 2.5 min)",
        "  [p1b preview convention]; B3 = sum(max(window-5, 0)) vs sum(window);",
        "  T3 limit +10 min rounding slack vs none.",
        "- R reported times / censoring: K time = max(time base, legsum_tt_min) vs",
        "  clock only; T3 waives trips with a right-censored leg (any_tt_censored).",
        "- (1,1,1) == auditor v2 verbatim; (0,0,0) == corrected-point naive verifier.",
        "",
        "## Anchor parity vs frozen 02 reports (hard gate; run aborts on FAIL)",
        *checks,
        "",
        "## Factorial results",
        table,
        "",
        "## Marginal contributions (percentage points removed from the naive rates)",
        "added first = naive -> naive+source alone; removed last = sound-minus-source -> sound.",
        *marginals(res),
        "",
        "## Conventions and scope",
        "- Config-invariant axioms (auditor v2 logic, identical in all 8 configs):",
        "  B1 265, B2 1463, B4 0, L2 0, L3 131 events/persons; DC 44 persons",
        "  (excluded from totals, as in the freeze). Broken-person variation across",
        "  configs is therefore attributable to K1 K2 K3 B3 T3 L1 only.",
        "- External-basis trips carry NaN distance in the v2 layer, so no config",
        "  can flag them (the stay-silent waiver is structural, not a factor).",
        "- The naive time floor (2.5 min) replicates the frozen p1b K1 preview so",
        "  the (0,0,0) corner is anchor-checkable; without a floor, 0-min windows",
        "  are unverifiable and drop out (convention used by E4, see its report).",
        "- v1's zone-perimeter Length defect and K3 mode-set error are input",
        "  defects diagnosed in the companion study, not measurement-",
        "  uncertainty sources; they are outside this ablation by design.",
        "",
        "## Outputs",
        f"- outputs/reports/{OUT_CSV.name} (source of truth for E3 numbers)",
        f"- outputs/reports/{REPORT.name}",
        "- outputs/figures/publication/fig_e3_source_ablation.png/.pdf",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ax = yaml.safe_load(AXIOM_YAML.read_text(encoding="utf-8"))
    t, persons, zones = prepare()
    const = constant_flags(t, ax, persons)

    rows = [run_config(t, zones, ax, const, g, c, r, label)
            for g, c, r, label in CONFIGS]
    res = pd.DataFrame(rows)

    walk_n = int(((t["main_mode_code"] == WALK_MODE) & (t["n_legs"] == 1)
                  & (t["dist_basis"] != "external")).sum())
    checks = verify_anchors(res, walk_n)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT_CSV, index=False)
    make_figure(res)
    write_report(res, checks)

    print(res[["label", "n_k1", "walk_flag_pct", "broken_pct"]].to_string(index=False))
    print(f"\nAnchors: all PASS ({len(checks)} checks)")
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
