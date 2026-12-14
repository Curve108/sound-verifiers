"""E2 analysis — freeze the CP-vs-SI controlled-repair comparison.

Design FROZEN: design/e2_design.md §8. Reuses the source pipeline's machinery verbatim
(reconstruct_and_reaudit.reconstruct/audit as the sound referee;
metrics_v2 JSD conventions: Jensen-Shannon distance base 2 on the
per-person daily trip-count PMF, bins 0..13+, 1,000-rep person-level
bootstrap, seed 42). Reference distribution = the 250-person cohort
PRE-repair (design §8; the cohort is broken-only, so the source pipeline's clean-cohort
reference is reported only as a labelled secondary row).

Pipeline semantics (design §4): CP repairs all 250 cohort persons; SI
repairs only the si_broken subset — cp_only persons pass through with
their ORIGINAL trips (repair = identity).

Usage: python 05_e2_analysis.py --model llama-3.3-70b-or
Requires 100% coverage per condition; if short, re-run the batch command
(checkpoint resume) and try again.

Outputs (all frozen):
  outputs/reports/e2_controlled_repair_<STAMP>.md
  outputs/reports/e2_controlled_repair_metrics_<STAMP>.csv
  outputs/figures/publication/fig_e2_repair_distortion.{png,pdf}
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.spatial.distance import jensenshannon

ROOT = Path(__file__).resolve().parent.parent
ROOT02 = ROOT
E2DIR = ROOT / "outputs" / "e2"
REPDIR = ROOT / "outputs" / "reports"
FIGDIR = ROOT / "outputs" / "figures" / "publication"

N_BOOT, SEED, MAXT = 1000, 42, 14                      # metrics_v2 conventions
STAMP = datetime.now().strftime("%Y%m%d")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))               # for its own imports
    spec.loader.exec_module(mod)
    sys.path.pop(0)
    return mod


rr = _load("reconstruct_and_reaudit", ROOT02 / "scripts" / "reconstruct_and_reaudit.py")
e3 = _load("e3_ablation", ROOT / "scripts" / "01_e3_ablation.py")

TRIP_COLS = ["idx", "fid", "th_seq", "dep_min", "arr_min", "window_min",
             "main_mode_code", "purpose", "dep_zone_admin", "dest_zone_admin",
             "dep_place_type", "dest_place_type", "n_legs", "legsum_tt_min",
             "any_tt_censored", "age", "dwell_min", "dist_basis",
             "dist_lower_bound_m", "dist_est_mid_m"]


# ---------------------------------------------------------------- helpers
def _latest(pattern: str) -> Path:
    hits = sorted(E2DIR.glob(pattern))
    if not hits:
        raise FileNotFoundError(f"no {pattern} in {E2DIR}")
    return hits[-1]


def load_condition(cond: str, model_key: str) -> dict[int, dict]:
    recs: dict[int, dict] = {}
    slugs = set()
    for f in sorted(E2DIR.glob(f"batch_repaired_e2_{cond}_{model_key}_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("status") == "ok":
                recs[r["person_id"]] = r               # last completed wins
                slugs.add(r.get("llm_model", ""))
    if len(slugs) > 1:
        raise AssertionError(f"{cond}: mixed model slugs in checkpoints: {slugs}")
    return recs


def pmf_counts(counts: pd.Series) -> np.ndarray:
    v = np.bincount(counts.clip(upper=MAXT).astype(int), minlength=MAXT + 1)
    return v / v.sum()


def person_counts(t: pd.DataFrame, all_ids: set) -> pd.Series:
    c = t.groupby("idx")["fid"].size()
    return c.reindex(sorted(all_ids), fill_value=0)


def jsd_tc(counts: pd.Series, ref_pmf: np.ndarray) -> float:
    return float(jensenshannon(pmf_counts(counts), ref_pmf, base=2))


def boot_ci(fn, per: pd.DataFrame, reps: int = N_BOOT):
    rng = np.random.default_rng(SEED)
    ids = per.index.to_numpy()
    vals = [fn(per.loc[rng.choice(ids, len(ids), replace=True)]) for _ in range(reps)]
    return np.percentile(vals, [2.5, 97.5])


def cp_referee(t: pd.DataFrame, zones: pd.DataFrame, ax: dict,
               persons: pd.DataFrame) -> int:
    """Total corrected-point violation events (secondary referee, E3 (0,0,0))."""
    k1, k2, k3 = e3.kinematic_flags(t, ax["kinematic"], 0, 0, 0)
    t3 = e3.flag_t3(t, ax["transfer_logic"], 0, 0)
    l1 = e3.flag_l1(t, zones, ax["logical_continuity"], 0)
    b3 = e3.flag_b3(t, ax["behavioral"], 0)
    const = e3.constant_flags(t, ax, persons)
    return int(k1.sum() + k2.sum() + k3.sum() + t3.sum() + l1.sum() + b3.sum()
               + const["b1"].sum() + const["b2"].sum() + const["b4"].sum()
               + const["l2"].sum() + const["l3"].sum())


def make_distortion_figure(r_cp, r_si, ref_walk: float, model_key: str) -> None:
    """Two-panel distortion figure. No in-figure suptitle: the manuscript
    caption carries the description, and internal experiment codes (E2)
    must not appear in submitted figures. Reusable from frozen CSV rows
    (07_publication_figures.py)."""
    FIGDIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.6))
    # this arm is the deployed mixed audit, not the fully interval-sound one
    conds = ["Corrected point", "Interval-aware\n(deployed)"]
    colors = [e3.C_MID, e3.C_SOUND]
    axes[0].bar(conds, [r_cp["walk_share_after"], r_si["walk_share_after"]], color=colors, width=0.55)
    axes[0].axhline(ref_walk, ls="--", lw=1, color=e3.C_NAIVE)
    axes[0].annotate(f"pre-repair {ref_walk:.1f}%", (0.02, ref_walk),
                     xytext=(0, 3), textcoords="offset points", fontsize=7)
    axes[0].set_ylabel("Walk share after repair (%)")
    axes[0].set_title("(a) Mode distortion", fontsize=9)
    axes[1].bar(conds, [r_cp["jsd_tc_vs_prerepair"], r_si["jsd_tc_vs_prerepair"]], color=colors, width=0.55)
    axes[1].set_ylabel("Trip-count JS distance to pre-repair")
    axes[1].set_title("(b) Distributional distortion", fontsize=9)
    for ext in ("png", "pdf"):
        fig.savefig(FIGDIR / f"fig_e2_repair_distortion_{model_key}.{ext}")
    plt.close(fig)


# ---------------------------------------------------------------- main
def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="E2 model key, e.g. llama-3.3-70b-or")
    ap.add_argument("--allow-missing", type=int, default=0,
                    help="tolerate up to N persons with unrecoverable model errors; "
                         "they are EXCLUDED from both conditions (paired) and named in the report")
    args = ap.parse_args()

    import yaml
    cohort = pd.read_csv(_latest("e2_cohort_*.csv"))
    cohort_ids = set(cohort["idx"])
    si_ids = set(cohort.loc[cohort["si_broken"], "idx"])
    cp_only_ids = cohort_ids - si_ids
    persons = pd.read_csv(ROOT02 / "data" / "02_intermediate" / "persons_canonical_v2.csv")
    zones = pd.read_csv(ROOT02 / "data" / "02_intermediate" / "zones_canonical_v2.csv")
    orig_trips_all = pd.read_csv(ROOT02 / "data" / "03_processed" / "trip_flags_v2.csv")
    orig = orig_trips_all[orig_trips_all["idx"].isin(cohort_ids)].copy()
    ax = yaml.safe_load(e3.AXIOM_YAML.read_text(encoding="utf-8"))

    # coverage gate (100% by design; resume the batch if short)
    cp_recs = load_condition("cp", args.model)
    si_recs = load_condition("si", args.model)
    miss_cp = cohort_ids - set(cp_recs)
    miss_si = si_ids - set(si_recs)
    print(f"[coverage] CP {len(cp_recs)}/{len(cohort_ids)}; SI {len(si_recs)}/{len(si_ids)} "
          f"(+{len(cp_only_ids)} pass-through)")
    excluded = sorted(miss_cp | miss_si)
    if len(excluded) > args.allow_missing:
        raise SystemExit(f"INCOMPLETE: CP missing {sorted(miss_cp)[:5]}... "
                         f"SI missing {sorted(miss_si)[:5]}... — resume the run, then re-analyse "
                         f"(or pass --allow-missing for unrecoverable model errors)")
    if excluded:
        # paired exclusion: drop from BOTH conditions and the reference,
        # so no condition inherits a phantom zero-trip person
        print(f"[coverage] EXCLUDING {len(excluded)} person(s) from both conditions: {excluded}")
        cohort = cohort[~cohort["idx"].isin(excluded)]
        cohort_ids -= set(excluded)
        si_ids -= set(excluded)
        cp_only_ids -= set(excluded)
        orig = orig[~orig["idx"].isin(excluded)]

    # populations over the SAME cohort persons; excluded persons' records
    # (a person can fail in ONE condition only) must not leak into the
    # other condition's trip-level metrics or residual audit
    cp_recs = {k: v for k, v in cp_recs.items() if k in cohort_ids}
    si_recs = {k: v for k, v in si_recs.items() if k in si_ids}
    cp_t = rr.reconstruct(list(cp_recs.values()), persons, zones)
    si_repaired_t = rr.reconstruct(list(si_recs.values()), persons, zones)
    si_pass_t = orig[orig["idx"].isin(cp_only_ids)][
        [c for c in TRIP_COLS if c in orig.columns]].copy()
    si_t = pd.concat([si_repaired_t[[c for c in TRIP_COLS if c in si_repaired_t.columns]],
                      si_pass_t], ignore_index=True)

    # reference = cohort PRE-repair
    ref_counts = person_counts(orig, cohort_ids)
    ref_pmf = pmf_counts(ref_counts)
    ref_walk = (orig["main_mode_code"] == 1).mean() * 100
    ref_ms = orig["main_mode_code"].value_counts(normalize=True)
    # labelled secondary reference: the source pipeline's clean cohort
    audit02 = pd.read_csv(ROOT02 / "data" / "03_processed" / "full_audit_results_v2.csv")
    clean_idx = set(audit02.loc[~audit02["is_broken"], "idx"])
    clean_walk = (orig_trips_all[orig_trips_all["idx"].isin(clean_idx)]["main_mode_code"] == 1).mean() * 100

    rows, verdicts = [], []
    per_cond: dict[str, dict] = {}
    for name, t in (("cp", cp_t), ("si", si_t)):
        t = t.copy()
        t["main_mode_code"] = pd.to_numeric(t["main_mode_code"], errors="coerce")
        counts = person_counts(t, cohort_ids)
        per = pd.DataFrame({"n": counts})
        wp = t.assign(w=(t["main_mode_code"] == 1)).groupby("idx")["w"].agg(["sum", "size"])
        per["w_sum"] = wp["sum"].reindex(per.index, fill_value=0)
        per["w_n"] = wp["size"].reindex(per.index, fill_value=0)
        j = jsd_tc(counts, ref_pmf)
        jci = boot_ci(lambda d: jsd_tc(d["n"], ref_pmf), per)
        ws = per["w_sum"].sum() / per["w_n"].sum() * 100
        wci = boot_ci(lambda d: d["w_sum"].sum() / max(d["w_n"].sum(), 1) * 100, per)
        ms = t["main_mode_code"].value_counts(normalize=True)
        union = ref_ms.index.union(ms.index)
        l1 = float((ms.reindex(union, fill_value=0) - ref_ms.reindex(union, fill_value=0)).abs().sum())
        after = rr.audit(t, persons, zones)               # SOUND referee (auditor v2)
        resid_sound = int(after["total_violations"].sum())
        resid_cp = cp_referee(t, zones, ax, persons)      # CP referee (secondary)
        recs = cp_recs if name == "cp" else si_recs
        deleted = sum(pd.to_numeric(pd.Series([r.get("trips_deleted", 0) for r in recs.values()]),
                                    errors="coerce").fillna(0))
        merges = sum(pd.to_numeric(pd.Series([r.get("merges_performed", 0) for r in recs.values()]),
                                   errors="coerce").fillna(0))
        per_cond[name] = dict(per=per, counts=counts, after=after)
        rows.append(dict(
            condition=name, persons_sent=len(recs), pass_through=len(cohort_ids) - len(recs),
            trips_before=round(float(ref_counts.mean()), 2),
            trips_after=round(float(counts.mean()), 2),
            self_reported_deleted=int(deleted), self_reported_merges=int(merges),
            walk_share_before=round(float(ref_walk), 1), walk_share_after=round(float(ws), 1),
            walk_ci=f"[{wci[0]:.1f},{wci[1]:.1f}]",
            jsd_tc_vs_prerepair=round(j, 4), jsd_ci=f"[{jci[0]:.4f},{jci[1]:.4f}]",
            modeshare_L1=round(l1, 4),
            residual_sound_events=resid_sound, residual_cp_events=resid_cp))

    # paired difference CIs (same 250 ids resampled once per rep)
    cp_per, si_per = per_cond["cp"]["per"], per_cond["si"]["per"]
    both = cp_per.join(si_per, lsuffix="_cp", rsuffix="_si")
    d_jsd = boot_ci(lambda d: jsd_tc(d["n_cp"], ref_pmf) - jsd_tc(d["n_si"], ref_pmf), both)
    d_walk = boot_ci(lambda d: (d["w_sum_cp"].sum() / max(d["w_n_cp"].sum(), 1)
                                - d["w_sum_si"].sum() / max(d["w_n_si"].sum(), 1)) * 100, both)

    # H1 both-broken subgroup (design §1: cohort-wide AND within both-broken)
    bb = sorted(si_ids)
    bb_before = float(ref_counts.loc[bb].mean())
    bb_cp_after = float(per_cond["cp"]["counts"].loc[bb].mean())
    bb_si_after = float(per_cond["si"]["counts"].loc[bb].mean())

    # H4 subgroup: cp_only persons under CP — mode-sensitive "touched":
    # trip count changed, narrated deletion/merge, OR mode multiset changed
    # (a walk->bus rewrite leaves the count intact but is the phantom harm).
    def _num(r, key):
        return float(pd.to_numeric(pd.Series([r.get(key, 0)]), errors="coerce").fillna(0)[0])

    orig_modes = orig.groupby("idx")["main_mode_code"].apply(lambda s: sorted(s.astype(int)))
    cp_modes = cp_t.groupby("idx")["main_mode_code"].apply(
        lambda s: sorted(pd.to_numeric(s, errors="coerce").fillna(97).astype(int)))
    cpo = [cp_recs[i] for i in cp_only_ids]
    cpo_before = ref_counts.loc[sorted(cp_only_ids)]
    cpo_after = per_cond["cp"]["counts"].loc[sorted(cp_only_ids)]
    cpo_touched = sum(
        1 for r in cpo
        if r.get("repaired_trip_count", r["original_n_trips"]) != r["original_n_trips"]
        or _num(r, "trips_deleted") > 0 or _num(r, "merges_performed") > 0
        or orig_modes.get(r["person_id"]) != cp_modes.get(r["person_id"]))
    cpo_walk_before = (orig[orig["idx"].isin(cp_only_ids)]["main_mode_code"] == 1).mean() * 100
    cpo_cp_trips = cp_t[cp_t["idx"].isin(cp_only_ids)]
    cpo_walk_after = (pd.to_numeric(cpo_cp_trips["main_mode_code"], errors="coerce") == 1).mean() * 100

    r_cp, r_si = rows[0], rows[1]
    h2a_ok = d_walk[1] < 0                                # CP-SI walk diff CI fully below 0
    verdicts += [
        f"H1 (aggressiveness): cohort trips/person after CP {r_cp['trips_after']:.2f} vs "
        f"SI {r_si['trips_after']:.2f} (before {r_cp['trips_before']:.2f}); both-broken "
        f"subgroup (n={len(bb)}): before {bb_before:.2f}, CP {bb_cp_after:.2f}, "
        f"SI {bb_si_after:.2f} -> "
        f"{'SUPPORTED' if r_cp['trips_after'] < r_si['trips_after'] and bb_cp_after <= bb_si_after else 'MIXED'}",
        f"H2a (mode distortion): walk-share drop CP "
        f"{ref_walk - float(r_cp['walk_share_after']):.1f}pp vs SI "
        f"{ref_walk - float(r_si['walk_share_after']):.1f}pp; paired diff CI "
        f"[{d_walk[0]:.1f},{d_walk[1]:.1f}]pp (excludes 0: {h2a_ok}); mode-share L1 "
        f"{r_cp['modeshare_L1']:.4f} vs {r_si['modeshare_L1']:.4f} -> "
        f"{'SUPPORTED' if h2a_ok else 'NOT SUPPORTED'}",
        f"H2b (trip-count distortion): JSD CP {r_cp['jsd_tc_vs_prerepair']:.4f} vs SI "
        f"{r_si['jsd_tc_vs_prerepair']:.4f}, paired diff CI [{d_jsd[0]:.4f},{d_jsd[1]:.4f}] "
        f"-> {'SUPPORTED' if d_jsd[0] > 0 else 'INDISTINGUISHABLE (CI spans 0)'}",
        f"H3 (no soundness tax): residual provable events SI "
        f"{r_si['residual_sound_events']} vs CP {r_cp['residual_sound_events']} -> "
        f"{'SUPPORTED' if r_si['residual_sound_events'] <= r_cp['residual_sound_events'] else 'NOT SUPPORTED'}",
        f"H4 (phantom-repair): {cpo_touched}/{len(cpo)} cp_only persons materially "
        f"modified under CP (trip count, deletion/merge, or mode multiset); trips "
        f"{cpo_before.mean():.2f} -> {cpo_after.mean():.2f}/person; walk share among "
        f"cp_only trips {cpo_walk_before:.1f}% -> {cpo_walk_after:.1f}% under CP; "
        f"under SI all {len(cp_only_ids)} pass through untouched by construction",
    ]

    REPDIR.mkdir(parents=True, exist_ok=True)
    FIGDIR.mkdir(parents=True, exist_ok=True)
    # per-model output names, so one model's analysis cannot overwrite another's
    r_cp.update(walk_diff_ci_lo=round(float(d_walk[0]), 1),
                walk_diff_ci_hi=round(float(d_walk[1]), 1),
                jsd_diff_ci_lo=round(float(d_jsd[0]), 4),
                jsd_diff_ci_hi=round(float(d_jsd[1]), 4),
                cpo_touched=int(cpo_touched), cpo_n=len(cpo),
                cpo_walk_before=round(float(cpo_walk_before), 1),
                cpo_walk_after=round(float(cpo_walk_after), 1),
                bb_trips_before=round(bb_before, 2),
                bb_trips_cp=round(bb_cp_after, 2), bb_trips_si=round(bb_si_after, 2))
    out = pd.DataFrame(rows)
    csv_path = REPDIR / f"e2_controlled_repair_metrics_{args.model}_{STAMP}.csv"
    out.to_csv(csv_path, index=False)

    make_distortion_figure(r_cp, r_si, ref_walk, args.model)

    slug = next(iter(cp_recs.values()))["llm_model"]
    md = [
        "# E2 Controlled Repair Report — corrected-point vs sound-interval verifier",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/05_e2_analysis.py",
        f"# Design: design/e2_design.md (FROZEN 2026-07-16); model {slug} via OpenRouter,",
        "# temperature 0.1, max_tokens 4000; bootstrap: 1,000 person-level resamples,",
        f"# seed {SEED}, percentile CIs; JSD base 2, trip-count PMF bins 0..{MAXT - 1}+.",
        "",
        f"Cohort: N={len(cohort)} ({len(si_ids)} both-broken / {len(cp_only_ids)} cp_only),"
        " seed 42 stratified sample of",
        "the 1,615 CP-broken persons (e2_cohort_*.csv). Reference distribution =",
        f"cohort pre-repair ({int(ref_counts.sum())} trips, walk share {ref_walk:.1f}%).",
        (f"EXCLUDED from both conditions (paired; unrecoverable model errors): "
         f"{excluded}." if excluded else "Exclusions: none."),
        f"Secondary context: the source pipeline's clean-cohort walk share {clean_walk:.1f}% (labelled,",
        "not the reference). Pipeline semantics: a condition repairs a person only",
        "if its verifier flags them; SI passes the 47 cp_only persons through",
        "untouched. All cohort-level rows cover the same 250 persons.",
        "",
        "## Comparison table",
        out.to_string(index=False),
        "",
        "## Hypothesis verdicts (design §1)",
        *[f"- {v}" for v in verdicts],
        "",
        "## Conventions",
        "- Sound referee: auditor v2 flag logic on reconstructed chains",
        "  (reconstruct_and_reaudit mapping: prose->codes, single-leg, P1b",
        "  provable-bound distances). CP referee: E3 (0,0,0) events, secondary.",
        "- Self-reported deletion/merge counts come from the model's own JSON and",
        "  are secondary to the computed trip-count deltas.",
        "- Denominators: walk shares are trip-weighted over the whole cohort's",
        "  trips; JSD is over per-person daily trip counts (250 persons).",
        "",
        "## Outputs",
        f"- {csv_path.name} (source of truth for E2 numbers)",
        f"- fig_e2_repair_distortion_{args.model}.png/.pdf (outputs/figures/publication/)",
        "- Batch checkpoints: outputs/e2/batch_repaired_e2_{cp,si}_*.jsonl",
    ]
    rep = REPDIR / f"e2_controlled_repair_{args.model}_{STAMP}.md"
    rep.write_text("\n".join(md), encoding="utf-8")
    print(out.to_string(index=False))
    print()
    print("\n".join(verdicts))
    print(f"\nReport: {rep}")


if __name__ == "__main__":
    main()
