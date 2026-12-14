"""Batch repair runner for corrected-audit repairs on canonical v2 data.

Uses a one-record-per-line JSONL checkpoint schema compatible with the
included reconstruction code. Narratives and
constraints are built ENTIRELY from the v2 audit
(data/03_processed/{full_audit_results_v2,trip_flags_v2}.csv) — no phantom
Length distances, no dropped axioms (K4/T1/T2), K-family alerts quote the
provable speed lower bound.

Usage:
  python run_repair_batch_v2.py --model gpt-4o [--limit 25]
  python run_repair_batch_v2.py --model qwen3.5-9b --ollama-url http://localhost:11434/v1

API key: environment variable OPENROUTER_API_KEY only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from openai import OpenAI

# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
AUDIT_CSV = ROOT / "data" / "03_processed" / "full_audit_results_v2.csv"
FLAGS_CSV = ROOT / "data" / "03_processed" / "trip_flags_v2.csv"
PERSONS_CSV = ROOT / "data" / "02_intermediate" / "persons_canonical_v2.csv"
OUT_DIR = ROOT / "data" / "03_processed"

MODEL_MENU = {
    "gpt-4o":     ("openrouter", "openai/gpt-4o"),
    "qwen3.5-9b": ("ollama",     "qwen3.5:9b"),
    "qwen2.5-7b": ("ollama",     "qwen2.5:7b"),
    "qwen3-32b":  ("ollama",     "qwen3:32b"),
    "gpt-oss-20b": ("ollama",    "gpt-oss:20b"),
}
MAX_RETRIES = 3
PROGRESS_INTERVAL = 25
BUDGET_WARN_USD, BUDGET_STOP_USD, BUDGET_CHECK_EVERY = 5.00, 1.00, 25
CLOCK_SLACK_MIN = 5.0

MODE_PROSE = {1: "Walk", 2: "Private Car", 3: "City Bus", 4: "Express Bus",
              5: "Other Bus", 7: "Subway/Metro", 8: "Train", 9: "KTX/SRT",
              10: "Taxi", 11: "Truck", 12: "Bicycle", 13: "Motorcycle",
              14: "E-Kickboard", 15: "Wheelchair", 16: "Airplane", 17: "Ship",
              97: "Other"}
PURPOSE_PROSE = {1: "Return Home", 2: "Return to Work", 3: "Commute to Work",
                 4: "School", 5: "Academy/Cram School", 6: "Business/Work-Related",
                 7: "Shopping", 8: "Leisure/Tourism", 9: "Dining",
                 10: "Visit Family/Friends", 11: "Medical/Hospital",
                 12: "Pick-up / Drop-off", 97: "Other"}
GENDER_PROSE = {1: "Male", 2: "Female"}
INCOME_PROSE = {1: "under 1M KRW/month", 2: "1-3M KRW/month", 3: "3-5M KRW/month",
                4: "5-10M KRW/month", 5: "10-15M KRW/month", 6: "15M+ KRW/month",
                99: "unknown income"}
PLACE_LETTER = {1: "H", 2: "W", 3: "S", 97: "O"}

SYSTEM_PROMPT = """\
You are a Senior Mobility Researcher ("The Semantic Detective") for Daejeon,
South Korea, specialising in Activity-Based Travel Demand modelling.

## Your Mission
You receive "Mobility Mysteries" — daily activity-travel chains that contain
constraint violations AND over-reported micro-trips that inflate chain length
beyond what any real person would experience. Produce a **semantically
plausible daily story** — not just patched timestamps.

## PART A — Semantic Consolidation Rules (S1–S4)

**S1 — Merge Redundant Trips:** multiple consecutive trips with the same
Purpose AND the same origin+destination TAZ are one long activity stay —
merge them (earliest departure, latest arrival).

**S2 — Reality-Check the Walk:** distances shown are zone-centroid
ESTIMATES (same-TAZ trips have no measurable distance). If a flagged Walk
connects two distant TAZs, first ask whether the trip is even necessary:
same-TAZ duplicates should be DELETED or MERGED; genuine long trips should
switch to a plausible motorised mode.

**S3 — Mode Diversity:** avoid the "Bus-Only trap". High income (>= 5M
KRW/month) -> prefer Private Car; late night (after 21:00) -> Taxi or
Private Car; short intra-TAZ -> Walk; medium (1–10 km est.) -> City Bus or
Private Car by income; long (> 10 km est.) -> Private Car, Express Bus, or
Subway/Metro.

**S4 — Target Day Structure:** aim for a logical daily pattern of 2–5
meaningful activities (e.g., H→W→O→W→H), not a chain of survey-noise
micro-trips.

## PART B — Hard Constraints (Symbolic Auditor v2 — every alert must be fixed)

1. **Kinematic K1/K2/K3:** Walk speed <= 1.8 m/s (elderly 65+: <= 0.96 m/s).
   Automobile (car/taxi/truck/motorcycle) speed <= 60 m/s. Alerts quote the
   PROVABLE minimum speed — even the most favourable assumptions cannot
   explain the trip. Fix by changing mode OR adjusting timestamps.
2. **Behavioral B1/B2:** Work dwell >= 150 min; any non-home activity
   dwell >= 30 min. Adjust timestamps so activities are credible.
3. **Behavioral B3/B4:** Daily total travel time <= 240 min; at most 12
   trips per day. Merge or remove redundant trips.
4. **Transfer T3:** within a multi-leg trip, unexplained waiting must not
   exceed 30 min per transfer. Tighten timestamps or simplify the trip.
5. **Continuity L1/L2:** consecutive trips must connect in space (endpoints
   match or lie within 500 m) and in time (no departure before the previous
   arrival).
6. **Continuity L3:** the day must close — the last trip must return to the
   first trip's origin zone (tour closure). Append a return leg if missing.

## TAZ Codes
TAZ codes are atomic tokens (e.g., TAZ3017053000). Do NOT split, merge, or
invent TAZ codes. Only use TAZ codes that appear in the input narrative.

## Output Format
Return a JSON object with exactly these keys:
{
  "person_id": <int>,
  "repaired_chain": "<simplified chain like H→W→O→H>",
  "original_trip_count": <int>,
  "repaired_trip_count": <int>,
  "repaired_trips": [
    {"trip_num": 1, "departure": "HH:MM", "arrival": "HH:MM",
     "mode": "<mode name>", "purpose": "<purpose>",
     "origin_taz": "TAZ...", "dest_taz": "TAZ...",
     "change_made": "<description citing S1-S4 / K1 / B2 / L3 etc.>"}
  ],
  "reasoning": "<3-5 sentence explanation>",
  "merges_performed": <int>,
  "trips_deleted": <int>,
  "violations_resolved": <int>,
  "remaining_issues": "<any unresolvable issues or 'None'>"
}

## Principles
- Reconstruct the TRUE daily activity pattern from noisy survey data.
- Consolidate first (S1–S4), then fix remaining alerts (K/B/T/L).
- Match modes to persona income and time of day.
- Cite the rule in each change_made field. Aim for 2–5 trips.
"""

ONE_SHOT_USER = """\
------------------------------------------------------------------------
MOBILITY MYSTERY — Person ID: 99999  |  Primary Violation: Kinematic
------------------------------------------------------------------------
PERSONA: Male, age 35 (Adult(30-44)), household income 5-10M KRW/month.
CHAIN  : H→W→O→O→O→O→W→H (7 trips)

DAY SEQUENCE:
  Trip  1: 07:30->07:40  Commute to Work         via Walk (1 leg)      TAZ3017053000->TAZ3017064000  [10 min, ~4.5 km est.]  **[K1-KINE]**
  Trip  2: 11:50->12:00  Dining                  via Walk (1 leg)      TAZ3017064000->TAZ3017064000  [10 min, same-TAZ]
  Trip  3: 12:10->12:20  Dining                  via Walk (1 leg)      TAZ3017064000->TAZ3017064000  [10 min, same-TAZ]
  Trip  4: 12:30->12:40  Dining                  via Walk (1 leg)      TAZ3017064000->TAZ3017064000  [10 min, same-TAZ]
  Trip  5: 12:50->13:00  Shopping                via Walk (1 leg)      TAZ3017064000->TAZ3017064000  [10 min, same-TAZ]  **[B2-BEHAV]**
  Trip  6: 13:10->13:20  Return to Work          via Walk (1 leg)      TAZ3017064000->TAZ3017064000  [10 min, same-TAZ]
  Trip  7: 18:00->18:30  Return Home             via Walk (1 leg)      TAZ3017064000->TAZ3017053000  [30 min, ~1.2 km est.]

JUDGE'S REPORT (2 alert(s)):
  [!] SYMBOLIC ALERT: Trip 1: Walk TAZ3017053000->TAZ3017064000 — provable speed at least 4.10 m/s even under the most favourable assumptions; exceeds the 1.8 m/s walk limit.
  [!] SYMBOLIC ALERT: Trip 5: activity dwell of 10 min at TAZ3017064000 — below the 30 min minimum for a non-home activity.
------------------------------------------------------------------------
"""

ONE_SHOT_ASSISTANT = """\
{
  "person_id": 99999,
  "repaired_chain": "H→W→O→W→H",
  "original_trip_count": 7,
  "repaired_trip_count": 4,
  "repaired_trips": [
    {"trip_num": 1, "departure": "07:30", "arrival": "08:00", "mode": "Private Car", "purpose": "Commute to Work", "origin_taz": "TAZ3017053000", "dest_taz": "TAZ3017064000",
     "change_made": "K1: Walk cannot cover ~4.5 km est. in 10 min; changed to Private Car (S3: income 5-10M supports car) and extended arrival to 08:00 for a plausible drive."},
    {"trip_num": 2, "departure": "11:50", "arrival": "12:35", "mode": "Walk", "purpose": "Dining", "origin_taz": "TAZ3017064000", "dest_taz": "TAZ3017064000",
     "change_made": "S1: MERGED Trips 2-4 (three consecutive same-TAZ Dining micro-trips) into one 45-min lunch. S2: Trip 5 (same-TAZ Shopping, 10 min) DELETED as a survey duplicate, folded into the lunch outing — resolves B2."},
    {"trip_num": 3, "departure": "12:45", "arrival": "12:55", "mode": "Walk", "purpose": "Return to Work", "origin_taz": "TAZ3017064000", "dest_taz": "TAZ3017064000",
     "change_made": "Kept from original Trip 6; short same-TAZ walk, no violation."},
    {"trip_num": 4, "departure": "18:00", "arrival": "18:30", "mode": "Private Car", "purpose": "Return Home", "origin_taz": "TAZ3017064000", "dest_taz": "TAZ3017053000",
     "change_made": "S3: matched evening mode to the morning Private Car commute; ~1.2 km est. in 30 min is plausible. L3 preserved: day closes at the home TAZ."}
  ],
  "reasoning": "The 7-trip chain was survey over-reporting: three 10-minute same-TAZ Dining entries were one lunch break and the same-TAZ Shopping entry a duplicate. I merged Trips 2-4 (S1), deleted Trip 5 (S2), and switched the impossible morning walk to Private Car (K1 + S3) consistent with the persona's income. The repaired H→W→O→W→H day has 4 trips and satisfies every auditor constraint.",
  "merges_performed": 1,
  "trips_deleted": 1,
  "violations_resolved": 2,
  "remaining_issues": "None"
}"""


# ------------------------------------------------------------------
# Narrative builder (v2 evidence only)
# ------------------------------------------------------------------
def fmt_time(minutes: float) -> str:
    if pd.isna(minutes):
        return "??:??"
    h, m = divmod(int(minutes), 60)
    return f"{h:02d}:{m:02d}"


def fmt_taz(code: float) -> str:
    return "TAZ_EXTERNAL" if pd.isna(code) else f"TAZ{int(code)}"


def age_group(age: float) -> str:
    if age < 15: return "Child(<15)"
    if age < 30: return "Young(15-29)"
    if age < 45: return "Adult(30-44)"
    if age < 60: return "Adult(45-59)"
    return "Senior(60+)"


def dist_str(row: pd.Series) -> str:
    if row["dist_basis"] == "external":
        return "cross-boundary"
    if row["dist_basis"] == "intrazonal":
        return "same-TAZ"
    return f"~{row['dist_est_mid_m'] / 1000:.1f} km est."


def speed_lb(row: pd.Series) -> float:
    t_upper = max(row["window_min"] + CLOCK_SLACK_MIN,
                  row["legsum_tt_min"] if not pd.isna(row["legsum_tt_min"]) else 0.0)
    return row["dist_lower_bound_m"] / (t_upper * 60.0) if t_upper > 0 else np.nan


def primary_violation(p: pd.Series) -> str:
    if p[["n_k1", "n_k2", "n_k3"]].sum() > 0:
        return "Kinematic"
    if p["n_l1"] > 0 or p["n_l2"] > 0 or p["l3_viol"]:
        return "Continuity"
    return "Behavioral"


def build_narrative(p: pd.Series, trips: pd.DataFrame) -> str | None:
    if len(trips) == 0:
        return None
    trips = trips.sort_values("th_seq")
    chain = PLACE_LETTER.get(int(trips.iloc[0]["dep_place_type"]), "O") + "".join(
        "→" + PLACE_LETTER.get(int(r), "O") for r in trips["dest_place_type"])
    persona = [
        f"PERSONA: {GENDER_PROSE.get(int(p['gender']), 'Unknown')}, age {int(p['age'])} "
        f"({age_group(p['age'])}), household income {INCOME_PROSE.get(int(p['income']), 'unknown income')}.",
        f"CHAIN  : {chain} ({len(trips)} trips)",
    ]

    seq = ["DAY SEQUENCE:"]
    alerts: list[tuple[int, str]] = []
    for i, (_, tr) in enumerate(trips.iterrows(), start=1):
        mode = MODE_PROSE.get(int(tr["main_mode_code"]), f"Mode{int(tr['main_mode_code'])}")
        purp = PURPOSE_PROSE.get(int(tr["purpose"]), "Other")
        o, d = fmt_taz(tr["dep_zone_admin"]), fmt_taz(tr["dest_zone_admin"])
        tags = []
        if tr["k1"]:
            tags.append("**[K1-KINE]**")
            alerts.append((i, f"Trip {i}: Walk {o}->{d} — provable speed at least "
                              f"{speed_lb(tr):.2f} m/s even under the most favourable "
                              f"assumptions; exceeds the 1.8 m/s walk limit."))
        if tr["k2"]:
            tags.append("**[K2-KINE]**")
            alerts.append((i, f"Trip {i}: Walk {o}->{d} by a {int(p['age'])}-year-old — provable "
                              f"speed at least {speed_lb(tr):.2f} m/s; exceeds the 0.96 m/s "
                              f"elderly walk limit."))
        if tr["k3"]:
            tags.append("**[K3-KINE]**")
            alerts.append((i, f"Trip {i}: {mode} {o}->{d} — provable speed at least "
                              f"{speed_lb(tr):.2f} m/s; exceeds the 60 m/s vehicle ceiling."))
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
            alerts.append((i, f"Trip {i}: departs at {fmt_time(tr['dep_min'])}, before the "
                              f"previous trip's arrival — time travel."))
        legs = f"({int(tr['n_legs'])} leg{'s' if tr['n_legs'] > 1 else ''})"
        line = (f"  Trip {i:2d}: {fmt_time(tr['dep_min'])}->{fmt_time(tr['arr_min'])}  "
                f"{purp:<22} via {mode} {legs:<8} {o}->{d}  "
                f"[{tr['window_min']:.0f} min, {dist_str(tr)}]")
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
                      f"MOBILITY MYSTERY — Person ID: {int(p['idx'])}  |  Primary Violation: {primary_violation(p)}",
                      sep] + persona + [""] + seq + [""] + feedback + [sep])


# ------------------------------------------------------------------
# LLM plumbing
# ------------------------------------------------------------------
def resolve_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if key:
        return key
    raise RuntimeError("No OpenRouter key: set OPENROUTER_API_KEY")


def remaining_credits(api_key: str) -> float | None:
    try:
        r = requests.get("https://openrouter.ai/api/v1/auth/key",
                         headers={"Authorization": f"Bearer {api_key}"}, timeout=8)
        if r.status_code == 200:
            d = r.json().get("data", {})
            if d.get("limit") is not None and d.get("usage") is not None:
                return float(d["limit"]) - float(d["usage"])
    except Exception:
        pass
    return None


def call_llm(client: OpenAI, model: str, narrative: str, disable_thinking: bool) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": ONE_SHOT_USER},
        {"role": "assistant", "content": ONE_SHOT_ASSISTANT},
        {"role": "user", "content": narrative + "\n\nReturn ONLY the JSON object. Do not wrap in markdown fences."},
    ]
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            kwargs = dict(model=model, messages=messages, temperature=0.1, max_tokens=4000)
            if disable_thinking:
                kwargs["extra_body"] = {"think": False}
            resp = client.chat.completions.create(**kwargs)
            msg = resp.choices[0].message
            raw = (getattr(msg, "content", "") or "").strip() or (getattr(msg, "reasoning", "") or "").strip()
            if raw.startswith("```"):
                raw = "\n".join(l for l in raw.split("\n") if not l.strip().startswith("```")).strip()
            s, e = raw.find("{"), raw.rfind("}")
            if s != -1 and e > s:
                raw = raw[s:e + 1]
            return {"status": "ok", "data": json.loads(raw)}
        except Exception as exc:
            if attempt < MAX_RETRIES:
                time.sleep(3)
            else:
                return {"status": "error", "error": str(exc), "data": None}


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------
def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=sorted(MODEL_MENU))
    ap.add_argument("--limit", type=int, default=0, help="pilot: only N persons")
    ap.add_argument("--ollama-url", default="http://localhost:11434/v1")
    args = ap.parse_args()
    backend, slug = MODEL_MENU[args.model]

    audit = pd.read_csv(AUDIT_CSV)
    flags = pd.read_csv(FLAGS_CSV)
    persons = pd.read_csv(PERSONS_CSV).set_index("idx")
    broken = audit[audit["is_broken"]].copy()
    broken["gender"] = broken["idx"].map(persons["SQ2"])
    broken["income"] = broken["idx"].map(pd.to_numeric(persons["Q3"], errors="coerce")).fillna(99)

    if backend == "openrouter":
        api_key, base = resolve_key(), "https://openrouter.ai/api/v1"
        rem = remaining_credits(api_key)
        print(f"[budget] remaining credits: {'$%.2f' % rem if rem is not None else 'no cap reported'}")
    else:
        api_key, base = "ollama", args.ollama_url
    client = OpenAI(base_url=base, api_key=api_key)
    probe = client.chat.completions.create(model=slug, messages=[{"role": "user", "content": "Reply with one word: ready"}],
                                           temperature=0.1, max_tokens=10)
    print(f"[probe] {slug}: '{(probe.choices[0].message.content or '').strip()}'")

    tag = f"v2_{slug.split('/')[-1].replace(':', '-')}_{datetime.now():%Y%m%d_%H%M%S}"
    ckpt = OUT_DIR / f"batch_repaired_{tag}.jsonl"
    log_path = OUT_DIR / f"batch_log_{tag}.txt"
    # resume across same-model v2 runs: union of done pids from prior v2 checkpoints
    done: set[int] = set()
    for prior in OUT_DIR.glob(f"batch_repaired_v2_{slug.split('/')[-1].replace(':', '-')}_*.jsonl"):
        for line in prior.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["person_id"])
            except Exception:
                continue
    todo = broken[~broken["idx"].isin(done)].reset_index(drop=True)
    if args.limit:
        todo = todo.head(args.limit)
    disable_thinking = backend == "ollama" and "32b" not in slug
    print(f"[run] {len(todo)} persons to repair (of {len(broken)} broken; {len(done)} already done) -> {ckpt.name}")

    n_ok = n_err = 0
    lat: list[float] = []
    with open(ckpt, "a", encoding="utf-8") as cf, open(log_path, "a", encoding="utf-8") as lf:
        lf.write(f"\n==== {datetime.now():%F %T} model={slug} todo={len(todo)}\n")
        for i, (_, p) in enumerate(todo.iterrows(), start=1):
            trips = flags[flags["idx"] == p["idx"]]
            narrative = build_narrative(p, trips)
            if narrative is None:
                continue
            t0 = time.perf_counter()
            res = call_llm(client, slug, narrative, disable_thinking)
            dt = time.perf_counter() - t0
            lat.append(dt)
            rec = {"person_id": int(p["idx"]), "primary_violation": primary_violation(p),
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
            lf.write(f"[{i}/{len(todo)}] {int(p['idx'])} {res['status']} {dt:.1f}s\n")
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
    print(f"[done] ok={n_ok} err={n_err} -> {ckpt}")


if __name__ == "__main__":
    main()
