"""Freeze the E2 third-arm comparison (fully interval-sound repair arms).

Design FROZEN: design/e2_strict_arm_design.md (sections 5 and 6). CP and SI ran
on 2026-07-16; arms fs and fe, and the SI replicate sr, on 2026-11-19.

  1. Drift check. For cohort persons whose arm prompt is byte-identical to
     the July SI prompt, compare the July SI output with the new output.
     Same prompt, same model slug: a difference is run-to-run or provider
     drift, not the verifier. The same persons are then compared against the
     same-day replicate sr, where no drift can enter.
  2. Arm table on the same 250 persons (CP, SI, sr, fs, fe) with the metrics
     and bootstrap conventions of 05_e2_analysis.py (1,000 person-level
     resamples, seed 42, percentile CIs), beside the no-repair row. The
     like-for-like contrast for fs and fe is sr (same day), per design
     section 5.

One column is NOT in the design's endpoint list and is labelled so in the
report: residual events under the fully interval-sound referee, added after
the first results showed that the auditor-v2 referee counts point-rule dwell
events the fully sound arms never send to repair.

The CP and SI columns are recomputed from the frozen checkpoints and
hard-asserted against e2_controlled_repair_metrics_llama-3.3-70b-or_20260716.csv
before anything is written. No model is called.

Usage:
  python scripts/14_e2_strict_arm_analysis.py

Outputs:
  outputs/reports/e2_strict_arm_metrics_20261119.csv
  outputs/reports/e2_strict_arm_drift_20261119.csv
  outputs/reports/e2_strict_arm_20261119.md
"""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROOT02 = ROOT
REPORT_DIR = ROOT / "outputs" / "reports"
STAMP = "20261119"
MODEL = "llama-3.3-70b-or"
FROZEN_CSV = REPORT_DIR / "e2_controlled_repair_metrics_llama-3.3-70b-or_20260716.csv"
ORDER = ("cp", "si", "sr", "fs", "fe")
ARM_LABEL = {"cp": "corrected point (July)", "si": "deployed mixed audit (July)",
             "sr": "deployed mixed audit (Nov replicate)",
             "fs": "fully interval-sound (Nov)",
             "fe": "fully sound + enclosing radius (Nov)"}
ANCHOR_NO_REPAIR_EVENTS = 332   # e2_norepair_baseline_20261119.md


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


e2 = _load("e2_analysis", ROOT / "scripts" / "05_e2_analysis.py")
m13 = _load("e2_strict_arm", ROOT / "scripts" / "13_e2_strict_arm.py")
runner, m04, e3, t9 = m13.runner, m13.m04, m13.e3, m13.t9


def per_person(t: pd.DataFrame, ids: list) -> pd.DataFrame:
    mode = pd.to_numeric(t["main_mode_code"], errors="coerce")
    g = t.assign(w=(mode == 1)).groupby("idx")["w"].agg(["sum", "size"])
    per = pd.DataFrame(index=sorted(ids))
    per["n"] = g["size"].reindex(per.index, fill_value=0)
    per["w_sum"] = g["sum"].reindex(per.index, fill_value=0)
    return per


def walk_share(d: pd.DataFrame, sfx: str = "") -> float:
    return d[f"w_sum{sfx}"].sum() / max(d[f"n{sfx}"].sum(), 1) * 100


def mode_multiset(t: pd.DataFrame) -> pd.Series:
    return t.groupby("idx")["main_mode_code"].apply(
        lambda s: tuple(sorted(pd.to_numeric(s, errors="coerce").fillna(97).astype(int))))


def fully_sound_events(t: pd.DataFrame, zones: pd.DataFrame, ax: dict,
                       persons: pd.DataFrame) -> int:
    """Events under the fully interval-sound audit (equal-area disc)."""
    t = t.sort_values(["idx", "th_seq"]).reset_index(drop=True)
    k1, k2, k3 = e3.kinematic_flags(t, ax["kinematic"], 1, 1, 1)
    l1 = e3.flag_l1(t, zones, ax["logical_continuity"], 1)
    b3 = e3.flag_b3(t, ax["behavioral"], 1)
    const = e3.constant_flags(t, ax, persons)
    sum_h, missing = t9.leg_slack(t)
    t3 = t9.strict_t3(t, ax["transfer_logic"], sum_h, missing)
    b1, b2 = t9.strict_b1_b2(t, ax["behavioral"])
    return int(k1.sum() + k2.sum() + k3.sum() + l1.sum() + t3.sum() + b1.sum() + b2.sum()
               + t9.strict_l2(t).sum() + b3.sum() + const["b4"].sum() + const["l3"].sum())


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cohort = pd.read_csv(e2._latest("e2_cohort_*.csv"))
    ids = sorted(cohort["idx"])
    si_ids = set(cohort.loc[cohort["si_broken"], "idx"])
    persons = pd.read_csv(ROOT02 / "data" / "02_intermediate" / "persons_canonical_v2.csv")
    zones = pd.read_csv(ROOT02 / "data" / "02_intermediate" / "zones_canonical_v2.csv")
    shipped = pd.read_csv(runner.FLAGS_CSV)
    audit = pd.read_csv(runner.AUDIT_CSV)
    ax = yaml.safe_load(e2.e3.AXIOM_YAML.read_text(encoding="utf-8"))
    cols = [c for c in e2.TRIP_COLS if c in shipped.columns]
    orig = shipped.loc[shipped["idx"].isin(ids), cols].copy()
    demo = m04._person_demographics(audit)
    si_person = audit.set_index("idx")

    sent = {"cp": set(ids), "si": si_ids, "sr": si_ids}
    same_prompt = {}
    fs_cohort_events = None
    for cond in m13.CONDITIONS:
        flags = pd.read_csv(m13._latest(f"e2_{cond}_trip_flags_*.csv"))
        person = pd.read_csv(m13._latest(f"e2_{cond}_audit_*.csv")).set_index("idx")
        sent[cond] = {i for i in ids if person.loc[i, "is_broken"]}
        if cond == "fs":
            fs_cohort_events = int(person.loc[ids, "total_violations"].sum())
        same_prompt[cond] = sorted(
            i for i in sent[cond]
            if m04.build_narrative(m13._person_row(person, i, demo),
                                   flags[flags["idx"] == i], runner.speed_lb)
            == m04.build_narrative(m13._person_row(si_person, i, demo),
                                   shipped[shipped["idx"] == i], runner.speed_lb))

    no_repair_sound = fully_sound_events(orig, zones, ax, persons)
    if no_repair_sound != fs_cohort_events:
        raise AssertionError(f"fully sound referee on original trips {no_repair_sound} "
                             f"!= fs audit table {fs_cohort_events}")

    repaired, trips = {}, {}
    for cond in ORDER:
        recs = {k: v for k, v in e2.load_condition(cond, MODEL).items() if k in sent[cond]}
        missing = sent[cond] - set(recs)
        if missing:
            raise SystemExit(f"INCOMPLETE {cond}: {len(missing)} person(s) without a completed "
                             f"repair, e.g. {sorted(missing)[:5]}; resume the run first")
        fixed = e2.rr.reconstruct(list(recs.values()), persons, zones)
        repaired[cond] = fixed
        trips[cond] = pd.concat(
            [fixed[[c for c in e2.TRIP_COLS if c in fixed.columns]],
             orig[~orig["idx"].isin(sent[cond])]], ignore_index=True)

    ref_counts = e2.person_counts(orig, set(ids))
    ref_pmf = e2.pmf_counts(ref_counts)
    ref_ms = orig["main_mode_code"].value_counts(normalize=True)
    ref_walk = (orig["main_mode_code"] == 1).mean() * 100

    rows, per = [], {}
    for cond in ORDER:
        t = trips[cond].copy()
        t["main_mode_code"] = pd.to_numeric(t["main_mode_code"], errors="coerce")
        p = per_person(t, ids)
        per[cond] = p
        ms = t["main_mode_code"].value_counts(normalize=True)
        union = ref_ms.index.union(ms.index)
        wci = e2.boot_ci(walk_share, p)
        jci = e2.boot_ci(lambda d: e2.jsd_tc(d["n"], ref_pmf), p)
        after = e2.rr.audit(t, persons, zones)
        rows.append({
            "condition": cond, "label": ARM_LABEL[cond],
            "persons_sent": len(sent[cond]), "pass_through": len(ids) - len(sent[cond]),
            "trips_after": round(float(p["n"].mean()), 2),
            "walk_share_after": round(float(walk_share(p)), 1),
            "walk_ci": f"[{wci[0]:.1f},{wci[1]:.1f}]",
            "modeshare_L1": round(float((ms.reindex(union, fill_value=0)
                                         - ref_ms.reindex(union, fill_value=0)).abs().sum()), 4),
            "jsd_tc_vs_prerepair": round(e2.jsd_tc(p["n"], ref_pmf), 4),
            "jsd_ci": f"[{jci[0]:.4f},{jci[1]:.4f}]",
            "residual_auditor_v2_events": int(after["total_violations"].sum()),
            "residual_cp_events": e2.cp_referee(t, zones, ax, persons),
            "residual_fully_sound_events": fully_sound_events(t, zones, ax, persons),
        })
    res = pd.DataFrame(rows).set_index("condition")

    frozen = pd.read_csv(FROZEN_CSV).set_index("condition")
    for cond in ("cp", "si"):
        for mine, theirs in (("walk_share_after", "walk_share_after"),
                             ("modeshare_L1", "modeshare_L1"),
                             ("jsd_tc_vs_prerepair", "jsd_tc_vs_prerepair"),
                             ("trips_after", "trips_after"),
                             ("residual_auditor_v2_events", "residual_sound_events"),
                             ("residual_cp_events", "residual_cp_events")):
            if abs(float(res.loc[cond, mine]) - float(frozen.loc[cond, theirs])) > 1e-9:
                raise AssertionError(f"{cond} {mine}={res.loc[cond, mine]} != frozen "
                                     f"{frozen.loc[cond, theirs]}")

    def paired(a: str, b: str) -> str:
        both = per[a].join(per[b], lsuffix="_a", rsuffix="_b")
        ci = e2.boot_ci(lambda d: walk_share(d, "_a") - walk_share(d, "_b"), both)
        return f"{walk_share(per[a]) - walk_share(per[b]):+.1f} [{ci[0]:.1f},{ci[1]:.1f}]"

    for cond in ORDER[1:]:
        res.loc[cond, "walk_diff_vs_cp_pp"] = paired(cond, "cp")
    for cond in ORDER[2:]:
        res.loc[cond, "walk_diff_vs_si_july_pp"] = paired(cond, "si")
    for cond in m13.CONDITIONS:
        res.loc[cond, "walk_diff_vs_sr_nov_pp"] = paired(cond, "sr")

    def subset_diff(new: pd.DataFrame, old: pd.DataFrame, who: list) -> dict:
        a = per_person(new[new["idx"].isin(who)], who)
        b = per_person(old[old["idx"].isin(who)], who)
        both = a.join(b, lsuffix="_a", rsuffix="_b")
        ci = e2.boot_ci(lambda d: walk_share(d, "_a") - walk_share(d, "_b"), both)
        return {"new": walk_share(a), "old": walk_share(b), "ci": ci,
                "trips_new": a["n"].mean(), "trips_old": b["n"].mean()}

    drift_rows = []
    modes = {c: mode_multiset(repaired[c]) for c in ORDER}
    for cond in m13.CONDITIONS:
        who = same_prompt[cond]
        for ref, ref_label in (("si", "July SI"), ("sr", "November replicate")):
            d = subset_diff(repaired[cond], repaired[ref], who)
            drift_rows.append({
                "arm": cond, "compared_with": ref_label, "identical_prompt_persons": len(who),
                "walk_share_reference": round(float(d["old"]), 1),
                "walk_share_arm": round(float(d["new"]), 1),
                "walk_diff_pp": round(float(d["new"] - d["old"]), 1),
                "walk_diff_ci": f"[{d['ci'][0]:.1f},{d['ci'][1]:.1f}]",
                "trips_per_person_reference": round(float(d["trips_old"]), 2),
                "trips_per_person_arm": round(float(d["trips_new"]), 2),
                "same_mode_multiset_persons": int(sum(modes[cond].get(i) == modes[ref].get(i)
                                                      for i in who)),
                "walk_ci_excludes_zero": bool(d["ci"][0] > 0 or d["ci"][1] < 0),
            })
    d = subset_diff(repaired["sr"], repaired["si"], sorted(si_ids))
    drift_rows.append({
        "arm": "sr", "compared_with": "July SI", "identical_prompt_persons": len(si_ids),
        "walk_share_reference": round(float(d["old"]), 1),
        "walk_share_arm": round(float(d["new"]), 1),
        "walk_diff_pp": round(float(d["new"] - d["old"]), 1),
        "walk_diff_ci": f"[{d['ci'][0]:.1f},{d['ci'][1]:.1f}]",
        "trips_per_person_reference": round(float(d["trips_old"]), 2),
        "trips_per_person_arm": round(float(d["trips_new"]), 2),
        "same_mode_multiset_persons": int(sum(modes["sr"].get(i) == modes["si"].get(i)
                                              for i in si_ids)),
        "walk_ci_excludes_zero": bool(d["ci"][0] > 0 or d["ci"][1] < 0),
    })
    drift = pd.DataFrame(drift_rows)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORT_DIR / f"e2_strict_arm_metrics_{STAMP}.csv"
    drift_path = REPORT_DIR / f"e2_strict_arm_drift_{STAMP}.csv"
    res.reset_index().to_csv(csv_path, index=False)
    drift.to_csv(drift_path, index=False)

    july = drift[drift["compared_with"] == "July SI"]
    same_day = drift[drift["compared_with"] == "November replicate"]
    lines = [
        "# E2 Third-Arm Report: Repair Driven by the Fully Interval-Sound Audit",
        f"# Generated {datetime.now():%Y-%m-%d %H:%M} by scripts/14_e2_strict_arm_analysis.py",
        "# Design: design/e2_strict_arm_design.md (frozen 2026-11-19 before the pilot).",
        "# Model meta-llama/llama-3.3-70b-instruct via OpenRouter, temperature 0.1,",
        "# max_tokens 4000. CP and SI checkpoints: 2026-07-16. fs, fe and the SI",
        "# replicate sr: 2026-11-19. Bootstrap: 1,000 person-level resamples, seed 42,",
        "# percentile CIs. CP and SI columns hard-asserted against the frozen 2026-07-16",
        "# metrics CSV.",
        "",
        "## 1. Drift check (read this before the arm comparison)",
        "Rows with identical prompts: any difference between the two outputs is",
        "run-to-run or provider drift, not the verifier. Row sr compares the whole",
        "replicate with the July SI run (all 203 prompts identical).",
        drift.to_markdown(index=False),
        "",
        f"- Against July, {int(july['walk_ci_excludes_zero'].sum())} of {len(july)} paired "
        "walk-share CIs exclude zero"
        + (" (design section 5 rule: drift flagged; the like-for-like reference for fs"
           " and fe is the same-day replicate sr, not the July SI run)."
           if july["walk_ci_excludes_zero"].any() else " (no drift flagged)."),
        f"- Against the same-day replicate, {int(same_day['walk_ci_excludes_zero'].sum())} of "
        f"{len(same_day)} paired walk-share CIs exclude zero on the identical-prompt persons.",
        "",
        "## 2. Arm comparison (same 250 persons in every row)",
        f"Reference: cohort before repair, walk share {ref_walk:.1f}%, "
        f"{ref_counts.mean():.2f} trips per person, {ANCHOR_NO_REPAIR_EVENTS} auditor-v2 events,",
        f"{no_repair_sound} events under the fully interval-sound referee.",
        res.reset_index().drop(columns=["condition"]).to_markdown(index=False),
        "",
        "## Conventions",
        "- A condition repairs a person only if its audit marks them broken; the rest",
        "  pass through unedited and count in every cohort-level metric.",
        "- walk_diff columns are paired differences in walk share after repair (row",
        "  minus the named column), percentage points, with bootstrap CIs.",
        "- residual_auditor_v2_events includes the point-valued dwell rules; never call",
        "  them provable violations. The fully sound arms do not send persons whose only",
        "  events are those point-rule events, so those events stay in this column.",
        "- residual_fully_sound_events is NOT in the design's endpoint list; it was added",
        "  after the first results for the reason above and must be labelled post hoc.",
        "- fe raises no kinematic flag in this corpus; it differs from fs only where a",
        "  person's flags were kinematic.",
        "- One backend only. The five-family robustness table remains CP versus SI.",
        "",
        "## Outputs",
        f"- outputs/reports/{csv_path.name} (source of truth, arm comparison)",
        f"- outputs/reports/{drift_path.name} (source of truth, drift check)",
        f"- outputs/reports/e2_strict_arm_{STAMP}.md",
        "- Checkpoints: outputs/e2/batch_repaired_e2_{fs,fe,sr}_llama-3.3-70b-or_20261119_*.jsonl",
    ]
    (REPORT_DIR / f"e2_strict_arm_{STAMP}.md").write_text("\n".join(lines), encoding="utf-8")
    print(drift.to_string(index=False))
    print(res.reset_index().to_string(index=False))


if __name__ == "__main__":
    main()
