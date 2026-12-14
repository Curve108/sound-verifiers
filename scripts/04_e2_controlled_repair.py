"""E2 — controlled repair: corrected-point (CP) vs sound-interval (SI)
verifier feeding the same LLM on the same persons (T5; claim C4).

Design FROZEN in design/e2_design.md — read it before editing anything here.
Conditions: CP = E3 (G,C,R)=(0,0,0) flags (corrected-point naive verifier);
SI = auditor v2 as shipped (the source pipeline's full_audit_results_v2 + trip_flags_v2).
Prompt templates are imported from the source pipeline's runner and are byte-identical
across conditions; only flag membership and the quoted speed differ.

Usage (python = ..\\..\\..\\.venv312_fixed\\Scripts\\python.exe):
  python 04_e2_controlled_repair.py prepare
  python 04_e2_controlled_repair.py run --condition cp --model qwen3-32b-or --limit 25
  python 04_e2_controlled_repair.py run --condition cp --model qwen3-32b-or
  python 04_e2_controlled_repair.py run --condition si --model qwen3-32b-or

Hard rules (design §6): outputs ONLY under this-repository/outputs/e2/
(never the source pipeline's data/03_processed — checkpoint resume-union collision);
one provider per batch; conditions sequential, same model both.
API key: env OPENROUTER_API_KEY only.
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
ROOT02 = ROOT
E2DIR = ROOT / "outputs" / "e2"

SEED = 42
N_COHORT = 250
CP_ONLY_MIN_CELL = 40          # design §3 supplement decision rule (warn only)
BUDGET_WARN_USD, BUDGET_STOP_USD, BUDGET_CHECK_EVERY = 5.00, 1.00, 25
PROGRESS_INTERVAL = 25

MODEL_MENU = {
    # primary backend
    "llama-3.3-70b-or": ("openrouter", "meta-llama/llama-3.3-70b-instruct"),
    # replication backends, July 2026
    "mistral-small-or": ("openrouter", "mistralai/mistral-small-3.2-24b-instruct"),
    "gemma-3-27b-or":   ("openrouter", "google/gemma-3-27b-it"),
    "phi-4-or":         ("openrouter", "microsoft/phi-4"),
    "granite-8b-or":    ("openrouter", "ibm-granite/granite-4.1-8b"),
    "glm-flash-or":     ("openrouter", "z-ai/glm-4.7-flash"),   # dropped at its pilot
    # replication backends added December 2026
    "gpt-oss-120b-or":  ("openrouter", "openai/gpt-oss-120b"),
    "qwen3-235b-or":    ("openrouter", "qwen/qwen3-235b-a22b-2507"),
    "qwen3-32b-or": ("openrouter", "qwen/qwen3-32b"),   # not used in the paper
    "qwen3-32b":    ("ollama",     "qwen3:32b"),
    "qwen2.5-7b":   ("ollama",     "qwen2.5:7b"),
    "qwen3.5-9b":   ("ollama",     "qwen3.5:9b"),
}

# Frozen anchors — prepare() hard-asserts these before writing anything.
# CP corner: outputs/reports/e3_ablation_metrics_20260703.csv "Naive point".
ANCHOR_CP = {"n_k1": 929, "n_k2": 85, "n_k3": 0, "b3_persons": 150,
             "n_t3": 29, "n_l1": 0, "total_events": 3052,
             "broken_persons": 1615}
ANCHOR_CP_WALK_PCT = 27.7
# SI: source-pipeline audit_v2_freeze_20260703.md (also e3's ANCHOR_SOUND).
ANCHOR_SI_BROKEN = 1313


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


e3 = _load("e3_ablation", ROOT / "scripts" / "01_e3_ablation.py")
runner = _load("repair_runner", ROOT02 / "scripts" / "run_repair_batch_v2.py")

TRIP_FLAG_COLS = ["k1", "k2", "k3", "b1", "b2", "t3", "l1", "l2"]


# ------------------------------------------------------------------
# Narrative builder — runner's build_narrative with the speed function
# as a parameter. SI output is parity-guarded byte-for-byte against
# runner.build_narrative in prepare(); keep the two in lockstep.
# ------------------------------------------------------------------
def cp_speed(row: pd.Series) -> float:
    """Corrected-point speed: point distance over floored clock window
    (p1b K1-preview convention == E3 (0,0,0))."""
    tup = max(row["window_min"], e3.NAIVE_TIME_FLOOR_MIN)
    return row["dist_est_mid_m"] / (tup * 60.0) if tup > 0 else np.nan


def build_narrative(p: pd.Series, trips: pd.DataFrame, speed_fn) -> str | None:
    if len(trips) == 0:
        return None
    trips = trips.sort_values("th_seq")
    chain = runner.PLACE_LETTER.get(int(trips.iloc[0]["dep_place_type"]), "O") + "".join(
        "→" + runner.PLACE_LETTER.get(int(r), "O") for r in trips["dest_place_type"])
    persona = [
        f"PERSONA: {runner.GENDER_PROSE.get(int(p['gender']), 'Unknown')}, age {int(p['age'])} "
        f"({runner.age_group(p['age'])}), household income "
        f"{runner.INCOME_PROSE.get(int(p['income']), 'unknown income')}.",
        f"CHAIN  : {chain} ({len(trips)} trips)",
    ]

    seq = ["DAY SEQUENCE:"]
    alerts: list[tuple[int, str]] = []
    for i, (_, tr) in enumerate(trips.iterrows(), start=1):
        mode = runner.MODE_PROSE.get(int(tr["main_mode_code"]), f"Mode{int(tr['main_mode_code'])}")
        purp = runner.PURPOSE_PROSE.get(int(tr["purpose"]), "Other")
        o, d = runner.fmt_taz(tr["dep_zone_admin"]), runner.fmt_taz(tr["dest_zone_admin"])
        tags = []
        if tr["k1"]:
            tags.append("**[K1-KINE]**")
            alerts.append((i, f"Trip {i}: Walk {o}->{d} — provable speed at least "
                              f"{speed_fn(tr):.2f} m/s even under the most favourable "
                              f"assumptions; exceeds the 1.8 m/s walk limit."))
        if tr["k2"]:
            tags.append("**[K2-KINE]**")
            alerts.append((i, f"Trip {i}: Walk {o}->{d} by a {int(p['age'])}-year-old — provable "
                              f"speed at least {speed_fn(tr):.2f} m/s; exceeds the 0.96 m/s "
                              f"elderly walk limit."))
        if tr["k3"]:
            tags.append("**[K3-KINE]**")
            alerts.append((i, f"Trip {i}: {mode} {o}->{d} — provable speed at least "
                              f"{speed_fn(tr):.2f} m/s; exceeds the 60 m/s vehicle ceiling."))
        if tr["b1"]:
            tags.append("**[B1-BEHAV]**")
            alerts.append((i, f"Trip {i}: workplace dwell of {tr['dwell_min']:.0f} min at {d} — "
                              f"below the 150 min minimum for a work activity."))
        if tr["b2"]:
            tags.append("**[B2-BEHAV]**")
            alerts.append((i, f"Trip {i}: activity dwell of {tr['dwell_min']:.0f} min at {d} — "
                              f"below the 30 min minimum for a non-home activity."))
        if tr["t3"]:
            resid = tr["window_min"] - tr["legsum_tt_min"]
            tags.append("**[T3-TRANSFER]**")
            alerts.append((i, f"Trip {i}: {int(tr['n_legs'])} legs with {resid:.0f} min of "
                              f"unexplained waiting — exceeds 30 min per transfer."))
        if tr["l1"]:
            tags.append("**[L1-CONT]**")
            alerts.append((i, f"Trip {i}: departs from {o}, which is more than 500 m (provable) "
                              f"from the previous trip's destination — teleportation."))
        if tr["l2"]:
            tags.append("**[L2-CONT]**")
            alerts.append((i, f"Trip {i}: departs at {runner.fmt_time(tr['dep_min'])}, before the "
                              f"previous trip's arrival — time travel."))
        legs = f"({int(tr['n_legs'])} leg{'s' if tr['n_legs'] > 1 else ''})"
        line = (f"  Trip {i:2d}: {runner.fmt_time(tr['dep_min'])}->{runner.fmt_time(tr['arr_min'])}  "
                f"{purp:<22} via {mode} {legs:<8} {o}->{d}  "
                f"[{tr['window_min']:.0f} min, {runner.dist_str(tr)}]")
        if tags:
            line += "  " + " ".join(tags)
        seq.append(line)

    if p["b3_viol"]:
        alerts.append((0, "DAILY TRAVEL CEILING: cumulative travel time provably exceeds 240 min/day. "
                          "Merge or remove redundant trips."))
    if p["b4_viol"]:
        alerts.append((0, f"TRIP COUNT: {int(p['n_trips'])} trips exceed the 12-trip daily maximum."))
    if p["l3_viol"]:
        alerts.append((0, "OPEN TOUR: the last trip does not return to the first trip's origin zone. "
                          "The day must close (append or correct the return leg)."))

    feedback = [f"JUDGE'S REPORT ({len(alerts)} alert(s)):"]
    feedback += [f"  [!] SYMBOLIC ALERT: {m}" for _, m in sorted(alerts, key=lambda x: x[0])]
    sep = "-" * 72
    return "\n".join([sep,
                      f"MOBILITY MYSTERY — Person ID: {int(p['idx'])}  |  Primary Violation: {runner.primary_violation(p)}",
                      sep] + persona + [""] + seq + [""] + feedback + [sep])


# ------------------------------------------------------------------
# prepare — CP tables, cohort, anchors, parity guard (all CPU, local)
# ------------------------------------------------------------------
def _assert(name: str, got, want) -> None:
    status = "PASS" if got == want else "FAIL"
    print(f"  [{status}] {name}: {got} (frozen: {want})")
    if got != want:
        raise AssertionError(f"anchor mismatch: {name}={got}, frozen={want}")


def prepare() -> None:
    E2DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    ax = yaml.safe_load(e3.AXIOM_YAML.read_text(encoding="utf-8"))
    t, persons, zones = e3.prepare()
    const = e3.constant_flags(t, ax, persons)

    print("[anchors] CP corner vs e3_ablation_metrics_20260703.csv:")
    cp_res = e3.run_config(t, zones, ax, const, 0, 0, 0, "Naive point")
    for key, want in ANCHOR_CP.items():
        _assert(f"CP {key}", int(cp_res[key]), want)
    _assert("CP walk_flag_pct", float(cp_res["walk_flag_pct"]), ANCHOR_CP_WALK_PCT)
    print("[anchors] SI corner vs audit_v2_freeze_20260703.md:")
    si_res = e3.run_config(t, zones, ax, const, 1, 1, 1, "Sound (G+C+R)")
    for key, want in e3.ANCHOR_SOUND.items():
        _assert(f"SI {key}", int(si_res[key]), want)

    # ---- CP per-trip flags in the shipped trip_flags_v2 schema --------
    k1, k2, k3 = e3.kinematic_flags(t, ax["kinematic"], 0, 0, 0)
    t3 = e3.flag_t3(t, ax["transfer_logic"], 0, 0)
    l1 = e3.flag_l1(t, zones, ax["logical_continuity"], 0)
    b3 = e3.flag_b3(t, ax["behavioral"], 0)
    cp_trip = pd.DataFrame({"fid": t["fid"], "cp_k1": k1, "cp_k2": k2,
                            "cp_k3": k3, "cp_t3": t3, "cp_l1": l1})

    shipped = pd.read_csv(runner.FLAGS_CSV)
    if set(shipped["fid"]) != set(cp_trip["fid"]) or len(shipped) != len(cp_trip):
        raise AssertionError("fid mismatch between shipped trip_flags_v2 and canonical layer")
    cp_flags = shipped.merge(cp_trip, on="fid", validate="one_to_one")
    # constant point-rule axioms must be identical by construction; the
    # sound interval columns get REPLACED by the CP ones
    for col in ("k1", "k2", "k3", "t3", "l1"):
        cp_flags[col] = cp_flags[f"cp_{col}"]
    cp_flags = cp_flags.drop(columns=[f"cp_{c}" for c in ("k1", "k2", "k3", "t3", "l1")])

    # ---- CP person audit table in the shipped full_audit schema -------
    audit = pd.read_csv(runner.AUDIT_CSV)
    counts = cp_flags.groupby("idx")[TRIP_FLAG_COLS].sum().astype(int)
    counts.columns = [f"n_{c}" for c in counts.columns]
    cp_audit = counts.reset_index()
    b3_person = b3.rename("b3_viol").reset_index().rename(columns={b3.index.name or "index": "idx"})
    cp_audit = cp_audit.merge(b3_person, on="idx", how="left")
    cp_audit["b3_viol"] = cp_audit["b3_viol"].fillna(False)
    for col in ("b4_viol", "l3_viol", "dc_infant_flag", "age", "n_trips"):
        cp_audit[col] = cp_audit["idx"].map(audit.set_index("idx")[col])
    # freeze convention (E3 + audit_v2): DC excluded from totals entirely
    cp_audit["total_violations"] = (
        cp_audit[[f"n_{c}" for c in TRIP_FLAG_COLS]].sum(axis=1)
        + cp_audit[["b3_viol", "b4_viol", "l3_viol"]].sum(axis=1).astype(int))
    cp_audit["is_broken"] = cp_audit["total_violations"] > 0
    _assert("CP audit broken_persons", int(cp_audit["is_broken"].sum()),
            ANCHOR_CP["broken_persons"])
    _assert("SI shipped broken_persons", int(audit["is_broken"].sum()), ANCHOR_SI_BROKEN)

    # ---- subset property (design §2) ----------------------------------
    si_broken = set(audit.loc[audit["is_broken"], "idx"])
    cp_broken = set(cp_audit.loc[cp_audit["is_broken"], "idx"])
    if not si_broken <= cp_broken:
        raise AssertionError(f"SI-broken ⊄ CP-broken: {len(si_broken - cp_broken)} strays")
    print(f"  [PASS] SI-broken ⊆ CP-broken ({len(si_broken)} ⊆ {len(cp_broken)}; "
          f"CP-only = {len(cp_broken - si_broken)})")

    # ---- stratified cohort (design §3) ---------------------------------
    frame = cp_audit[cp_audit["is_broken"]].copy()
    frame["si_broken"] = frame["idx"].isin(si_broken)
    frame["primary_violation"] = frame.apply(runner.primary_violation, axis=1)
    frame["stratum"] = frame["si_broken"].map({True: "both", False: "cp_only"}) \
        + "|" + frame["primary_violation"]
    sizes = frame["stratum"].value_counts()
    quota_raw = sizes / sizes.sum() * N_COHORT
    quota = quota_raw.astype(int)
    for s in quota_raw.sub(quota).sort_values(ascending=False).index:  # largest remainder
        if quota.sum() >= N_COHORT:
            break
        quota[s] += 1
    rng = np.random.RandomState(SEED)
    picks = [frame[frame["stratum"] == s].sort_values("idx")["idx"]
             .sample(n=int(n), random_state=rng) for s, n in quota.items()]
    cohort = frame[frame["idx"].isin(pd.concat(picks))].copy()
    cohort = cohort.sort_values("idx").reset_index(drop=True)
    n_cp_only = int((~cohort["si_broken"]).sum())
    print(f"[cohort] N={len(cohort)} seed={SEED}; both={int(cohort['si_broken'].sum())} "
          f"cp_only={n_cp_only}; strata:\n{cohort['stratum'].value_counts().to_string()}")
    if n_cp_only < CP_ONLY_MIN_CELL:
        print(f"  [WARN] cp_only cell {n_cp_only} < {CP_ONLY_MIN_CELL}: too few persons "
              f"flagged only by the corrected-point verifier.")
    if len(cohort) != N_COHORT:
        raise AssertionError(f"cohort size {len(cohort)} != {N_COHORT}")

    # ---- parity guard (design §5): SI narrative == runner's ------------
    demo = _person_demographics(audit)
    n_checked = 0
    for _, p in cp_audit[cp_audit["idx"].isin(cohort.loc[cohort["si_broken"], "idx"])].iterrows():
        p_si = audit.loc[audit["idx"] == p["idx"]].iloc[0].copy()
        p_si["gender"], p_si["income"] = demo.loc[p_si["idx"], ["gender", "income"]]
        trips = shipped[shipped["idx"] == p_si["idx"]]
        mine = build_narrative(p_si, trips, runner.speed_lb)
        theirs = runner.build_narrative(p_si, trips)
        if mine != theirs:
            raise AssertionError(f"parity guard FAILED for idx={p_si['idx']}")
        n_checked += 1
    print(f"  [PASS] parity guard: {n_checked} SI narratives byte-identical to runner's")

    # ---- freeze ---------------------------------------------------------
    cp_flags.to_csv(E2DIR / f"e2_cp_trip_flags_{stamp}.csv", index=False)
    cp_audit.to_csv(E2DIR / f"e2_cp_audit_{stamp}.csv", index=False)
    cohort[["idx", "si_broken", "primary_violation", "stratum"]].to_csv(
        E2DIR / f"e2_cohort_{stamp}.csv", index=False)
    print(f"[frozen] e2_cp_trip_flags_{stamp}.csv, e2_cp_audit_{stamp}.csv, "
          f"e2_cohort_{stamp}.csv -> {E2DIR}")


def remaining_credits(api_key: str) -> float | None:
    """Runner's per-key guard first; account /credits fallback — the
    2026-07-16 key has no per-key limit, so the runner's version returns
    None and the budget gates would be inert without this."""
    rem = runner.remaining_credits(api_key)
    if rem is not None:
        return rem
    try:
        import requests
        r = requests.get("https://openrouter.ai/api/v1/credits",
                         headers={"Authorization": f"Bearer {api_key}"}, timeout=8)
        if r.status_code == 200:
            d = r.json().get("data", {})
            return float(d["total_credits"]) - float(d["total_usage"])
    except Exception:
        pass
    return None


def _person_demographics(audit: pd.DataFrame) -> pd.DataFrame:
    persons = pd.read_csv(runner.PERSONS_CSV).set_index("idx")
    demo = pd.DataFrame(index=audit["idx"])
    demo["gender"] = demo.index.map(persons["SQ2"])
    demo["income"] = demo.index.map(pd.to_numeric(persons["Q3"], errors="coerce")).fillna(99)
    return demo


def _latest(pattern: str) -> Path:
    hits = sorted(E2DIR.glob(pattern))
    if not hits:
        raise FileNotFoundError(f"no {pattern} in {E2DIR} — run prepare first")
    return hits[-1]


# ------------------------------------------------------------------
# run — one condition, one model, checkpointed (mirrors runner main)
# ------------------------------------------------------------------
def run(condition: str, model_key: str, limit: int, ollama_url: str) -> None:
    from openai import OpenAI

    backend, slug = MODEL_MENU[model_key]
    cohort = pd.read_csv(_latest("e2_cohort_*.csv"))
    if condition == "cp":
        flags = pd.read_csv(_latest("e2_cp_trip_flags_*.csv"))
        audit = pd.read_csv(_latest("e2_cp_audit_*.csv"))
        speed_fn, todo_ids = cp_speed, cohort["idx"]
    else:
        flags = pd.read_csv(runner.FLAGS_CSV)
        audit = pd.read_csv(runner.AUDIT_CSV)
        speed_fn = runner.speed_lb
        todo_ids = cohort.loc[cohort["si_broken"], "idx"]  # pass-through for the rest

    persons_meta = cohort.set_index("idx")
    audit = audit.set_index("idx")
    demo = _person_demographics(audit.reset_index())

    if backend == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY not set")
        base = "https://openrouter.ai/api/v1"
        rem = remaining_credits(api_key)
        print(f"[budget] remaining credits: {'$%.2f' % rem if rem is not None else 'no cap reported'}")
        if rem is not None and rem < 3.0:
            raise RuntimeError(f"remaining credit ${rem:.2f} < $3 gate (design §6)")
    else:
        api_key, base = "ollama", ollama_url
    client = OpenAI(base_url=base, api_key=api_key)
    probe = client.chat.completions.create(
        model=slug, messages=[{"role": "user", "content": "Reply with one word: ready"}],
        temperature=0.1, max_tokens=10)
    print(f"[probe] {slug}: '{(probe.choices[0].message.content or '').strip()}'")

    tag = f"e2_{condition}_{model_key}_{datetime.now():%Y%m%d_%H%M%S}"
    ckpt, log_path = E2DIR / f"batch_repaired_{tag}.jsonl", E2DIR / f"batch_log_{tag}.txt"
    done: set[int] = set()
    for prior in E2DIR.glob(f"batch_repaired_e2_{condition}_{model_key}_*.jsonl"):
        for line in prior.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                if r.get("status") == "ok":   # error records stay retryable
                    done.add(r["person_id"])
            except Exception:
                continue
    todo = [i for i in todo_ids if i not in done]
    if limit:
        todo = todo[:limit]
    disable_thinking = backend == "ollama" and "32b" not in slug
    print(f"[run] {condition.upper()} {len(todo)} persons (of {len(todo_ids)}; "
          f"{len(done)} already done) -> {ckpt.name}")

    n_ok = n_err = 0
    lat: list[float] = []
    with open(ckpt, "a", encoding="utf-8") as cf, open(log_path, "a", encoding="utf-8") as lf:
        lf.write(f"\n==== {datetime.now():%F %T} cond={condition} model={slug} todo={len(todo)}\n")
        for i, pid in enumerate(todo, start=1):
            p = audit.loc[pid].copy()
            p["idx"] = pid
            p["gender"], p["income"] = demo.loc[pid, ["gender", "income"]]
            narrative = build_narrative(p, flags[flags["idx"] == pid], speed_fn)
            if narrative is None:
                continue
            t0 = time.perf_counter()
            res = runner.call_llm(client, slug, narrative, disable_thinking)
            dt = time.perf_counter() - t0
            lat.append(dt)
            rec = {"person_id": int(pid), "e2_condition": condition,
                   "si_broken": bool(persons_meta.loc[pid, "si_broken"]),
                   "primary_violation": runner.primary_violation(p),
                   "total_violations": int(p["total_violations"]),
                   "original_n_trips": int(p["n_trips"]), "status": res["status"],
                   "llm_model": slug, "audit_version": "v2", "latency_s": round(dt, 1)}
            if res["status"] == "ok":
                d = res["data"]
                rec.update(repaired_chain=d.get("repaired_chain", ""),
                           repaired_trip_count=d.get("repaired_trip_count", len(d.get("repaired_trips", []))),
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
            if backend == "openrouter" and i % BUDGET_CHECK_EVERY == 0:
                rem = remaining_credits(api_key)
                if rem is not None and rem < BUDGET_STOP_USD:
                    print(f"[budget] HARD STOP at ${rem:.2f}"); lf.write(f"BUDGET STOP ${rem:.2f}\n"); break
                if rem is not None and rem < BUDGET_WARN_USD:
                    print(f"[budget] warn ${rem:.2f}")
            if i % PROGRESS_INTERVAL == 0 or i == len(todo):
                eta = np.mean(lat) * (len(todo) - i) / 3600
                print(f"  [{i}/{len(todo)}] ok={n_ok} err={n_err} avg={np.mean(lat):.1f}s ETA={eta:.1f}h")
    print(f"[done] {condition.upper()} ok={n_ok} err={n_err} -> {ckpt}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    rp = sub.add_parser("run")
    rp.add_argument("--condition", required=True, choices=["cp", "si"])
    rp.add_argument("--model", required=True, choices=sorted(MODEL_MENU))
    rp.add_argument("--limit", type=int, default=0, help="pilot: only N persons")
    rp.add_argument("--ollama-url", default="http://localhost:11434/v1")
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare()
    else:
        run(args.condition, args.model, args.limit, args.ollama_url)


if __name__ == "__main__":
    main()
