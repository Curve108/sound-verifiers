"""E2 third arm: repair driven by the fully interval-sound audit.

Raised in peer review: the controlled experiment
feeds the deployed mixed audit (historical label SI), not the fully
interval-sound one. This script adds that arm on the SAME frozen cohort,
model, prompt templates and referee. Design: design/e2_strict_arm_design.md.

Conditions:
  fs  fully interval-sound audit (strict T3, B1, B2, L2;
      geometry rules with the equal-area disc, as in the manuscript)
  fe  fs with the geometry rules on the enclosing radius P/2
      (10_enclosing_radius_audit.py)
  sr  same-day replicate of the deployed mixed audit (SI): identical flag
      tables and prompts to the 2026-07-16 SI run, re-run because the drift
      check fired (design section 5). Run only, no prepare step.

A condition sends a cohort person to the LLM only if its audit marks them
broken; everyone else passes through unedited (e2_design.md section 4).

Usage:
  python scripts/13_e2_strict_arm.py prepare
  python scripts/13_e2_strict_arm.py credit
  python scripts/13_e2_strict_arm.py run --condition fs --model llama-3.3-70b-or --dry-run
  python scripts/13_e2_strict_arm.py run --condition fs --model llama-3.3-70b-or --limit 25
  python scripts/13_e2_strict_arm.py run --condition fs --model llama-3.3-70b-or

Outputs only under outputs/e2/ (never the source pipeline's data/03_processed). Checkpoints
batch_repaired_e2_{fs|fe}_{model}_{stamp}.jsonl resume on their own union and
never touch the frozen cp/si checkpoints. API key: env OPENROUTER_API_KEY only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
E2DIR = ROOT / "outputs" / "e2"
STAMP = "20261119"
CONDITIONS = ("fs", "fe")

# frozen: t9_strict_soundness_20260703.md; enclosing_radius_audit_20261119.md
ANCHOR_BROKEN = {"fs": 1139, "fe": 1107}
ANCHOR_SI_BROKEN = 1313
ANCHOR_COHORT = (250, 203)   # persons, broken under the deployed mixed audit


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


m04 = _load("e2_runner", ROOT / "scripts" / "04_e2_controlled_repair.py")
enc = _load("enclosing", ROOT / "scripts" / "10_enclosing_radius_audit.py")
runner, e3, t9 = m04.runner, enc.e3, enc.t9
TRIP_FLAG_COLS = m04.TRIP_FLAG_COLS


def _latest(pattern: str) -> Path:
    hits = sorted(E2DIR.glob(pattern))
    if not hits:
        raise FileNotFoundError(f"no {pattern} in {E2DIR}")
    return hits[-1]


def strict_trip_flags(enclosing: bool) -> pd.DataFrame:
    ax = yaml.safe_load(e3.AXIOM_YAML.read_text(encoding="utf-8"))
    t, _, zones = e3.prepare()
    z = zones.set_index("Code")
    radius = z["Length"] / 2.0 if enclosing else np.sqrt(z["Area"] / np.pi)
    k1, k2, k3 = e3.kinematic_flags(enc.with_radius(t, radius), ax["kinematic"], 1, 1, 1)
    tol = ax["logical_continuity"]["spatiotemporal_continuity"]["tolerance_distance"]
    sum_h, missing = t9.leg_slack(t)
    b1, b2 = t9.strict_b1_b2(t, ax["behavioral"])
    return pd.DataFrame({
        "fid": t["fid"], "k1": k1, "k2": k2, "k3": k3, "b1": b1, "b2": b2,
        "t3": t9.strict_t3(t, ax["transfer_logic"], sum_h, missing),
        "l1": enc.flag_l1(t, zones, radius, tol), "l2": t9.strict_l2(t)})


def build_tables(cond: str, shipped: pd.DataFrame, audit: pd.DataFrame
                 ) -> tuple[pd.DataFrame, pd.DataFrame]:
    strict = strict_trip_flags(enclosing=(cond == "fe"))
    if set(strict["fid"]) != set(shipped["fid"]) or len(strict) != len(shipped):
        raise AssertionError("fid mismatch between shipped trip_flags_v2 and canonical layer")
    flags = shipped.drop(columns=TRIP_FLAG_COLS).merge(strict, on="fid", validate="one_to_one")
    both = shipped[["fid"] + TRIP_FLAG_COLS].merge(strict, on="fid", suffixes=("_si", ""))
    for col in TRIP_FLAG_COLS:
        added = int((both[col] & ~both[f"{col}_si"]).sum())
        if added:
            raise AssertionError(f"{cond}: {added} {col} flag(s) absent from the deployed audit")

    counts = flags.groupby("idx")[TRIP_FLAG_COLS].sum().astype(int)
    counts.columns = [f"n_{c}" for c in counts.columns]
    person = counts.reset_index()
    by_idx = audit.set_index("idx")
    for col in ("b3_viol", "b4_viol", "l3_viol", "dc_infant_flag", "age", "n_trips"):
        person[col] = person["idx"].map(by_idx[col])
    person["total_violations"] = (
        person[[f"n_{c}" for c in TRIP_FLAG_COLS]].sum(axis=1)
        + person[["b3_viol", "b4_viol", "l3_viol"]].sum(axis=1).astype(int))
    person["is_broken"] = person["total_violations"] > 0
    got = int(person["is_broken"].sum())
    if got != ANCHOR_BROKEN[cond]:
        raise AssertionError(f"{cond}: broken persons {got} != frozen {ANCHOR_BROKEN[cond]}")
    si_broken = set(audit.loc[audit["is_broken"], "idx"])
    if not set(person.loc[person["is_broken"], "idx"]) <= si_broken:
        raise AssertionError(f"{cond}: broken set is not inside the deployed audit's")
    return flags, person


def _person_row(person: pd.DataFrame, pid: int, demo: pd.DataFrame) -> pd.Series:
    p = person.loc[pid].copy()
    p["idx"] = pid
    p["gender"], p["income"] = demo.loc[pid, ["gender", "income"]]
    return p


def prepare() -> None:
    shipped = pd.read_csv(runner.FLAGS_CSV)
    audit = pd.read_csv(runner.AUDIT_CSV)
    if int(audit["is_broken"].sum()) != ANCHOR_SI_BROKEN:
        raise AssertionError("deployed audit broken count differs from the freeze")
    cohort = pd.read_csv(_latest("e2_cohort_*.csv"))
    if (len(cohort), int(cohort["si_broken"].sum())) != ANCHOR_COHORT:
        raise AssertionError("cohort differs from the frozen 250 / 203")
    demo = m04._person_demographics(audit)
    si_person = audit.set_index("idx")

    for cond in CONDITIONS:
        flags, person = build_tables(cond, shipped, audit)
        flags.to_csv(E2DIR / f"e2_{cond}_trip_flags_{STAMP}.csv", index=False)
        person.to_csv(E2DIR / f"e2_{cond}_audit_{STAMP}.csv", index=False)
        by_idx = person.set_index("idx")
        sent = [i for i in cohort["idx"] if by_idx.loc[i, "is_broken"]]
        same = 0
        for pid in sent:
            mine = m04.build_narrative(_person_row(by_idx, pid, demo),
                                       flags[flags["idx"] == pid], runner.speed_lb)
            theirs = m04.build_narrative(_person_row(si_person, pid, demo),
                                         shipped[shipped["idx"] == pid], runner.speed_lb)
            same += mine == theirs
        n_si = ANCHOR_COHORT[1]
        print(f"[{cond}] corpus broken {ANCHOR_BROKEN[cond]} (PASS); cohort: sent {len(sent)}, "
              f"pass-through {len(cohort) - len(sent)} "
              f"({n_si - len(sent)} more than the deployed audit's {len(cohort) - n_si}); "
              f"prompts byte-identical to the deployed-audit prompt: {same} of {len(sent)}")
    print(f"[frozen] e2_{{fs,fe}}_trip_flags_{STAMP}.csv, e2_{{fs,fe}}_audit_{STAMP}.csv -> {E2DIR}")


def credit() -> None:
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY not set")
    rem = m04.remaining_credits(api_key)
    print(f"[budget] remaining credits: {'$%.2f' % rem if rem is not None else 'not reported'}"
          f" (run gate: at least $3)")


def run(cond: str, model_key: str, limit: int, dry_run: bool) -> None:
    backend, slug = m04.MODEL_MENU[model_key]
    if backend != "openrouter":
        raise RuntimeError("this arm runs on OpenRouter only (one provider per batch)")
    cohort = pd.read_csv(_latest("e2_cohort_*.csv"))
    if cond == "sr":
        flags = pd.read_csv(runner.FLAGS_CSV)
        person = pd.read_csv(runner.AUDIT_CSV).set_index("idx")
    else:
        flags = pd.read_csv(_latest(f"e2_{cond}_trip_flags_*.csv"))
        person = pd.read_csv(_latest(f"e2_{cond}_audit_*.csv")).set_index("idx")
    demo = m04._person_demographics(person.reset_index())
    todo_ids = [i for i in cohort["idx"] if person.loc[i, "is_broken"]]
    if cond == "sr" and set(todo_ids) != set(cohort.loc[cohort["si_broken"], "idx"]):
        raise AssertionError("replicate cohort differs from the July SI cohort")

    done: set[int] = set()
    for prior in E2DIR.glob(f"batch_repaired_e2_{cond}_{model_key}_*.jsonl"):
        for line in prior.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("status") == "ok":
                done.add(r["person_id"])
    todo = [i for i in todo_ids if i not in done]
    if limit:
        todo = todo[:limit]
    print(f"[run] {cond.upper()} {len(todo)} persons (of {len(todo_ids)}; {len(done)} already done)")
    if dry_run:
        pid = todo[0]
        print(m04.build_narrative(_person_row(person, pid, demo),
                                  flags[flags["idx"] == pid], runner.speed_lb))
        print("[dry-run] no model called")
        return

    from openai import OpenAI
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY not set")
    rem = m04.remaining_credits(api_key)
    print(f"[budget] remaining credits: {'$%.2f' % rem if rem is not None else 'no cap reported'}")
    if rem is not None and rem < 3.0:
        raise RuntimeError(f"remaining credit ${rem:.2f} < $3 gate (e2_design.md section 6)")
    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=api_key)

    tag = f"e2_{cond}_{model_key}_{datetime.now():%Y%m%d_%H%M%S}"
    ckpt, log_path = E2DIR / f"batch_repaired_{tag}.jsonl", E2DIR / f"batch_log_{tag}.txt"
    n_ok = n_err = 0
    with open(ckpt, "a", encoding="utf-8") as cf, open(log_path, "a", encoding="utf-8") as lf:
        lf.write(f"\n==== {datetime.now():%F %T} cond={cond} model={slug} todo={len(todo)}\n")
        for i, pid in enumerate(todo, start=1):
            p = _person_row(person, pid, demo)
            narrative = m04.build_narrative(p, flags[flags["idx"] == pid], runner.speed_lb)
            if narrative is None:
                continue
            t0 = time.perf_counter()
            res = runner.call_llm(client, slug, narrative, False)
            dt = time.perf_counter() - t0
            rec = {"person_id": int(pid), "e2_condition": cond,
                   "primary_violation": runner.primary_violation(p),
                   "total_violations": int(p["total_violations"]),
                   "original_n_trips": int(p["n_trips"]), "status": res["status"],
                   "llm_model": slug, "audit_version": f"v2-{cond}", "latency_s": round(dt, 1)}
            if res["status"] == "ok":
                d = res["data"]
                rec.update(repaired_chain=d.get("repaired_chain", ""),
                           repaired_trip_count=d.get("repaired_trip_count",
                                                     len(d.get("repaired_trips", []))),
                           repaired_trips=d.get("repaired_trips", []),
                           reasoning=d.get("reasoning", ""),
                           merges_performed=d.get("merges_performed", 0),
                           trips_deleted=d.get("trips_deleted", 0),
                           violations_resolved=d.get("violations_resolved", 0),
                           remaining_issues=d.get("remaining_issues", ""))
                n_ok += 1
            else:
                rec["error"] = res.get("error", "")
                n_err += 1
            cf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            cf.flush()
            lf.write(f"[{i}/{len(todo)}] {int(pid)} {res['status']} {dt:.1f}s\n")
            lf.flush()
            if i % m04.BUDGET_CHECK_EVERY == 0:
                rem = m04.remaining_credits(api_key)
                if rem is not None and rem < m04.BUDGET_STOP_USD:
                    print(f"[budget] HARD STOP at ${rem:.2f}")
                    lf.write(f"BUDGET STOP ${rem:.2f}\n")
                    break
                print(f"  [{i}/{len(todo)}] ok={n_ok} err={n_err}")
    print(f"[done] {cond.upper()} ok={n_ok} err={n_err} -> {ckpt}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    sub.add_parser("credit")
    rp = sub.add_parser("run")
    rp.add_argument("--condition", required=True, choices=CONDITIONS + ("sr",))
    rp.add_argument("--model", required=True, choices=sorted(m04.MODEL_MENU))
    rp.add_argument("--limit", type=int, default=0, help="pilot: only N persons")
    rp.add_argument("--dry-run", action="store_true", help="print one prompt, call nothing")
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare()
    elif args.cmd == "credit":
        credit()
    else:
        run(args.condition, args.model, args.limit, args.dry_run)


if __name__ == "__main__":
    main()
