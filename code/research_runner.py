"""M2/M3 research runner and preregistered dev analysis (RAG_EXPERIMENT_PROTOCOL.md v1).

plan    : list the batches of a stage and their estimated tokens (dry run, no API)
run     : execute a stage through the Held-out Guard, only if RESEARCH_BUDGET.json
          approves enough tokens AND provider data permission (D6); resumable; stops at
          1.2 x estimate; adds measured usage to the budget file
analyze : preregistered dev screening and candidate selection from run reports (no API)
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
import statistics as st
import subprocess

import benchmark
from config import ROOT
import evaluate

BUDGET_FILE = ROOT / "research" / "RESEARCH_BUDGET.json"
MANIFEST = ROOT / "experiments" / "manifest.frozen.json"
RUNS = ROOT / "experiments" / "m3"
RESEARCH_DB = ROOT / "runtime" / "research" / "dev.sqlite3"
CANDIDATE_LOCK = ROOT / "experiments" / "candidate_lock.json"
SEED = 20261130
DELTA = 0.08
CAP_FACTOR = 1.2
RESAMPLES = 10000  # protocol 8.2: 10,000 resamples with SEED
# (dataset file, split, use_history) of the dev role; v3_dev comes from the frozen split.
DEV_RUNS = (
    ("test_independent.json", "test", False),
    ("questions.json", "debug", False),
    ("questions.json", "dev", False),
    ("rag_next_diagnostic.json", "debug", False),
    ("rag_next_dialogue.json", "debug", True),
    ("v3_dev.json", "dev", False),
)
# Prompt tokens per question per run (protocol section 9); judge counted separately.
UNIT_TOKENS = {
    "C": 6015,
    "L": 4234,
    "W12": 2785,
    "F": 1160,
    "F_v3": 1200,
    "K0_L": 3000,
    "K0_W": 2400,
}
JUDGE_TOKENS = 1650
STAGES = {
    "M2c": dict(policies=("C",), repetitions=(1,), sample=10),
    "E2": dict(policies=("C", "L"), repetitions=(1, 2)),
    "E3": dict(policies=("W12",), repetitions=(1, 2)),
    "E5": dict(policies=("F", "F_v3"), repetitions=(1, 2)),
    "E7": dict(policies=("K0_L", "K0_W"), repetitions=(1,), sample=40),
}
# Stages whose runs enter the screening; the M2c accounting pilot is excluded (protocol M2-c).
SCREENING_STAGES = ("E2", "E3", "E5", "E7")
CANDIDATES = ("L", "W12", "K0_L", "K0_W")
SIMPLICITY = {"W12": 0, "L": 1, "K0_W": 2, "K0_L": 3}


def bench_path(name):
    return ROOT / "data" / "benchmark" / name


def dev_questions():
    out = []
    for name, split, history in DEV_RUNS:
        data = benchmark.load_dataset(bench_path(name))[0]
        out.extend((name, split, history, q) for q in data["questions"] if q["split"] == split)
    return out


def sample_ids(stage, size):
    """Seeded, stratified by dataset; for E7 also by F_v3 fast coverage when available."""
    rng = random.Random(f"{SEED}:{stage}")
    pool = defaultdict(list)
    for name, split, _, q in dev_questions():
        if q["answerable"]:
            pool[(name, split)].append(q["question_id"])
    keys = sorted(pool)
    chosen = defaultdict(list)
    order = [(k, qid) for k in keys for qid in sorted(pool[k])]
    rng.shuffle(order)
    for key, qid in order[:size]:
        chosen[key].append(qid)
    return {k: sorted(v) for k, v in chosen.items()}


def plan(stage):
    spec = STAGES[stage]
    subset = sample_ids(stage, spec["sample"]) if "sample" in spec else None
    batches = []
    for name, split, history in DEV_RUNS:
        ids = None
        count = sum(1 for n, s, _, _ in dev_questions() if (n, s) == (name, split))
        if subset is not None:
            ids = subset.get((name, split))
            if not ids:
                continue
            count = len(ids)
        for policy in spec["policies"]:
            for rep in spec["repetitions"]:
                batches.append(
                    dict(
                        stage=stage,
                        dataset=name,
                        split=split,
                        history=history,
                        policy=policy,
                        repetition=rep,
                        question_ids=ids,
                        questions=count,
                        estimate_tokens=count * (UNIT_TOKENS[policy] + JUDGE_TOKENS),
                        output=str(
                            RUNS / stage / f"{Path(name).stem}__{split}__{policy}__r{rep}.json"
                        ),
                    )
                )
    return batches


def budget_gate(estimate, budget, db=None):
    """Reasons to refuse a paid stage; empty when allowed."""
    db = Path(db) if db is not None else RESEARCH_DB
    approved = budget["approved"]
    spent = budget["spent"]
    used = spent["chat_prompt_tokens"] + spent["embedding_tokens"] + spent["judge_prompt_tokens"]
    reasons = []
    if not approved.get("provider_data_permission_D6"):
        reasons.append("BL-2: chua xac nhan quyen gui hoc lieu toi provider (D6)")
    if (approved.get("paid_api_tokens") or 0) - used < estimate * CAP_FACTOR:
        reasons.append("BL-1: ngan sach token da duyet khong du cho lo nay (can 1.2 x uoc tinh)")
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        reasons.append("thieu OPENAI_API_KEY trong moi truong")
    if not db.is_file():
        reasons.append(f"chua co DB nghien cuu: benchmark.py research-db --dest {db}")
    return reasons


def report_usage(report):
    online = defaultdict(int)
    judge = defaultdict(int)
    for entry in report["grades"]:
        for key, value in (entry.get("ledger_totals") or {}).items():
            online[key] += value
        for key, value in (entry.get("judge_totals") or {}).items():
            judge[key] += value
    return dict(
        chat_prompt_tokens=online["chat_input_tokens"],
        chat_completion_tokens=online["chat_output_tokens"],
        embedding_tokens=online["embedding_tokens"],
        judge_prompt_tokens=judge["judge_input_tokens"],
        api_requests=online["chat_requests"]
        + online["embedding_requests"]
        + judge["judge_requests"],
    )


def book_usage(budget, usage, phase, budget_path):
    """Add measured usage to the budget file; returns the prompt tokens booked."""
    booked = sum(
        usage[k] for k in ("chat_prompt_tokens", "embedding_tokens", "judge_prompt_tokens")
    )
    for key, value in usage.items():
        budget["spent"][key] = budget["spent"].get(key, 0) + value
    budget["spent"]["by_phase"][phase] = budget["spent"]["by_phase"].get(phase, 0) + booked
    budget["updated_at"] = datetime.now(timezone.utc).isoformat()
    Path(budget_path).write_text(json.dumps(budget, indent=2) + "\n", encoding="utf-8")
    return booked


def run(stage, runner=None, budget_path=BUDGET_FILE):
    """Execute the stage batch by batch; already written outputs are skipped (resumable)."""
    batches = plan(stage)
    estimate = sum(b["estimate_tokens"] for b in batches)
    budget = json.loads(Path(budget_path).read_text(encoding="utf-8"))
    refused = budget_gate(estimate, budget) if runner is None else []
    if refused:
        return dict(stage=stage, ran=False, estimate_tokens=estimate, refused=refused)
    runner = runner or evaluate.research_grade
    spent_stage, done = 0, []
    for batch in batches:
        output = Path(batch["output"])
        if output.exists():
            done.append(dict(output=str(output), skipped=True))
            continue
        if spent_stage > estimate * CAP_FACTOR:
            return dict(stage=stage, ran=True, stopped="cap", spent=spent_stage, done=done)
        report = runner(
            bench_path(batch["dataset"]),
            MANIFEST,
            "dev",
            RESEARCH_DB,
            output,
            batch["split"],
            "hybrid",
            mode="retry",
            repetition=batch["repetition"],
            embedding_memo=True,
            judge_evidence="cited",
            correctness=True,
            use_history=batch["history"],
            policy=batch["policy"],
            question_ids=batch["question_ids"],
        )
        usage = report_usage(report)
        spent_stage += book_usage(budget, usage, "M2" if stage == "M2c" else "M3", budget_path)
        failures = sum(1 for e in report["grades"] if e["answer_status"] == "service_error")
        done.append(dict(output=str(output), usage=usage, service_errors=failures))
        if failures > 0.05 * max(len(report["grades"]), 1):
            return dict(stage=stage, ran=True, stopped="service_error_rate", done=done)
    return dict(stage=stage, ran=True, stopped=None, spent=spent_stage, done=done)


# ---------------------------------------------------------------- analysis (no API)


def gc(entry):
    return float(
        entry["answer_status"] == "answered"
        and entry.get("verdict") == "grounded"
        and entry.get("correctness") == "correct"
    )


def wrong_or_ungrounded(entry):
    return entry["answer_status"] == "answered" and (
        entry.get("verdict") == "wrong_or_ungrounded" or entry.get("correctness") == "incorrect"
    )


def load_runs(folder=RUNS):
    """{policy: {(dataset, qid): [entries over repetitions]}} plus report metadata."""
    runs, meta = defaultdict(lambda: defaultdict(list)), {}
    paths = [p for stage in SCREENING_STAGES for p in sorted((Path(folder) / stage).glob("*.json"))]
    for path in paths:
        report = json.loads(path.read_text(encoding="utf-8"))
        dataset = path.name.split("__")[0] + ".json"
        policy = report.get("policy")
        meta[(policy, dataset, report.get("repetition"))] = evaluate.replay_meta(report)
        for entry in report["grades"]:
            runs[policy][(dataset, entry["question_id"])].append(entry)
    return runs, meta


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 4), round(centre + half, 4)]


def policy_summary(entries_by_q):
    flat = [e for es in entries_by_q.values() for e in es]
    answerable = [e for e in flat if e["answerable"]]
    answered = [e for e in answerable if e["answer_status"] == "answered"]
    refusals = [e for e in flat if not e["answerable"]]
    latency = sorted(e["latency_ms"] for e in flat if e.get("latency_ms") is not None)
    tokens = [e["ledger_totals"]["chat_input_tokens"] for e in flat if e.get("ledger_totals")]
    return dict(
        runs=len(flat),
        questions=len(entries_by_q),
        gc=round(st.mean(gc(e) for e in answerable), 4) if answerable else None,
        correct=round(st.mean(e.get("correctness") == "correct" for e in answerable), 4)
        if answerable
        else None,
        grounded=round(st.mean(e.get("verdict") == "grounded" for e in answered), 4)
        if answered
        else None,
        wrong_ungrounded_all=round(st.mean(wrong_or_ungrounded(e) for e in answerable), 4)
        if answerable
        else None,
        wrong_ungrounded_answered=round(st.mean(wrong_or_ungrounded(e) for e in answered), 4)
        if answered
        else None,
        false_abstention=round(
            st.mean(e["answer_status"] == "insufficient_evidence" for e in answerable), 4
        )
        if answerable
        else None,
        abstention_recall=round(
            st.mean(e["answer_status"] == "insufficient_evidence" for e in refusals), 4
        )
        if refusals
        else None,
        citation_rejected=round(
            st.mean(e["answer_status"] == "citation_rejected" for e in flat), 4
        ),
        service_error=round(st.mean(e["answer_status"] == "service_error" for e in flat), 4),
        prompt_tokens_mean=round(st.mean(tokens), 1) if tokens else None,
        latency_p50=latency[len(latency) // 2] if latency else None,
        latency_p95=latency[min(len(latency) - 1, int(0.95 * len(latency)))] if latency else None,
    )


def clusters_for(keys):
    questions = []
    lookup = {}
    for name, split, _, q in dev_questions():
        lookup[(name, q["question_id"])] = q
    for key in keys:
        q = dict(lookup[key], question_id=f"{key[0]}::{key[1]}")
        questions.append(q)
    raw = benchmark.cluster_questions(questions)
    return {tuple(k.split("::", 1)): v for k, v in raw.items()}


def replay_entries(runs, meta, policy):
    """E6: K0 entries simulated from F_v3 and L/W12 runs of the same question and repetition."""
    deep_policy = evaluate.DEEP_FOR[policy]
    fast_runs, deep_runs = runs.get("F_v3"), runs.get(deep_policy)
    if not fast_runs or not deep_runs:
        return None, dict(replayable=0, total=0)
    out, replayable, total = defaultdict(list), 0, 0
    for key, fast_list in fast_runs.items():
        for fast in fast_list:
            deep = next(
                (
                    d
                    for d in deep_runs.get(key, [])
                    if d.get("repetition") == fast.get("repetition")
                ),
                None,
            )
            if deep is None:
                continue
            total += 1
            result = evaluate.replay_k0(
                fast,
                deep,
                meta.get(("F_v3", key[0], fast.get("repetition")), {}),
                meta.get((deep_policy, key[0], deep.get("repetition")), {}),
                policy=policy,
            )
            if not result["replayable"]:
                continue
            replayable += 1
            out[key].append(
                dict(
                    question_id=key[1],
                    answerable=fast["answerable"],
                    answer_status=result["status"],
                    verdict=result.get("verdict"),
                    correctness=result.get("correctness"),
                    ledger_totals=result["cost"],
                    latency_ms=None,
                    accepted_fast=result["accepted_fast"],
                    escalation_reason=result["escalation_reason"],
                    fast_context_gold_coverage=fast.get("context_gold_coverage"),
                )
            )
    return out, dict(replayable=replayable, total=total)


def e7_agreement(runs, replays, policy):
    """Share of E7 real runs whose accept/escalate decision equals the replay's."""
    real, simulated = runs.get(policy) or {}, replays or {}
    pairs = [
        (r.get("escalation_reason") == "none", s.get("accepted_fast"))
        for key, entries in real.items()
        for r in entries
        for s in simulated.get(key, [])[:1]
    ]
    return round(sum(a == b for a, b in pairs) / len(pairs), 4) if pairs else None


def k0_checks(entries, reference):
    """Section 7 item 4: sensitivity to fast-context misses and accepted-fast error rate."""
    missed = [
        e
        for es in entries.values()
        for e in es
        if e["answerable"]
        and e.get("fast_context_gold_coverage") is not None
        and e["fast_context_gold_coverage"] < 1
    ]
    escalated = sum(1 for e in missed if not e["accepted_fast"])
    accepted = [
        (k, e) for k, es in entries.items() for e in es if e["answerable"] and e["accepted_fast"]
    ]
    wrong_fast = st.mean(1 - gc(e) for _, e in accepted) if accepted else None
    wrong_ref = (
        st.mean(1 - st.mean(gc(r) for r in reference[k]) for k, _ in accepted if k in reference)
        if accepted
        else None
    )
    sensitivity = escalated / len(missed) if missed else None
    return dict(
        sensitivity=round(sensitivity, 4) if sensitivity is not None else None,
        sensitivity_ci=wilson(escalated, len(missed)),
        misses=len(missed),
        accepted_fast=len(accepted),
        p_wrong_accepted_fast=round(wrong_fast, 4) if wrong_fast is not None else None,
        p_wrong_reference_same_questions=round(wrong_ref, 4) if wrong_ref is not None else None,
        sensitivity_ok=sensitivity is not None and sensitivity >= 0.8,
        accepted_error_ok=wrong_fast is not None
        and wrong_ref is not None
        and wrong_fast <= wrong_ref + 0.05,
    )


def guardrails(summary, ref):
    """AC3 (both denominators, +0.03) and AC4 (+0.05) as point estimates against C."""
    return dict(
        ac3_all=summary["wrong_ungrounded_all"] <= ref["wrong_ungrounded_all"] + 0.03,
        ac3_answered=(summary["wrong_ungrounded_answered"] or 0)
        <= (ref["wrong_ungrounded_answered"] or 0) + 0.03,
        ac4=summary["false_abstention"] <= ref["false_abstention"] + 0.05,
    )


def screen(runs, replays=None, e7_agreement=None):
    """Preregistered section 7 screening of each candidate against C_ref on dev."""
    reference = runs.get("C")
    if not reference:
        return dict(status="no_reference_runs")
    summaries = {p: policy_summary(runs[p]) for p in runs}
    ref = summaries["C"]
    out = {}
    for candidate in CANDIDATES:
        # K0 is screened on full-dev replay (E6); its E7 real runs only measure agreement.
        entries = (
            (replays or {}).get(candidate) if candidate.startswith("K0") else runs.get(candidate)
        )
        if not entries:
            out[candidate] = dict(status="not_run")
            continue
        keys = sorted(k for k in entries if k in reference and reference[k][0]["answerable"])
        a = {f"{d}::{q}": st.mean(gc(e) for e in reference[(d, q)]) for d, q in keys}
        b = {f"{d}::{q}": st.mean(gc(e) for e in entries[(d, q)]) for d, q in keys}
        clusters = {f"{d}::{q}": c for (d, q), c in clusters_for(keys).items()}
        boot = evaluate.paired_cluster_bootstrap(a, b, clusters, resamples=RESAMPLES, seed=SEED)
        summary = policy_summary(entries)
        checks = dict(quality_lb5=boot["lb5"] > -DELTA, **guardrails(summary, ref))
        extra = {}
        if candidate.startswith("K0"):
            agreement = (e7_agreement or {}).get(candidate)
            extra = k0_checks(entries, reference)
            checks.update(
                sensitivity=extra["sensitivity_ok"],
                accepted_fast_error=extra["accepted_error_ok"],
                e7_replay_agreement=agreement is not None and agreement >= 0.9,
            )
            extra["e7_agreement"] = agreement
        out[candidate] = dict(
            status="pass" if all(checks.values()) else "not_screened_in",
            checks=checks,
            bootstrap=boot,
            p_d=round(st.mean(a[k] != b[k] for k in a), 4),
            n_needed_delta=round(6.19 * st.mean(a[k] != b[k] for k in a) / DELTA**2),
            summary=summary,
            k0=extra or None,
        )
    passing = [c for c in CANDIDATES if out[c].get("status") == "pass"]
    chosen = None
    if passing:
        cheapest = min(out[c]["summary"]["prompt_tokens_mean"] for c in passing)
        near = [c for c in passing if out[c]["summary"]["prompt_tokens_mean"] <= cheapest * 1.05]
        chosen = sorted(near, key=lambda c: (SIMPLICITY[c], out[c]["summary"]["latency_p95"] or 0))[
            0
        ]
    return dict(
        delta=DELTA,
        reference=ref,
        candidates=out,
        selected=chosen or "C",
        selection_note=None if chosen else "khong co ung vien qua sang loc; giu C",
    )


def analyze(folder=RUNS):
    """E6 replay plus section 7 screening over the stage runs (no API)."""
    runs, meta = load_runs(folder)
    replays, coverage = {}, {}
    for policy in ("K0_L", "K0_W"):
        replays[policy], coverage[policy] = replay_entries(runs, meta, policy)
    agreement = {p: e7_agreement(runs, replays[p], p) for p in replays}
    result = screen(runs, replays, agreement)
    result["replay_coverage"] = coverage
    return result


# ------------------------------------------------- candidate lock and M4 (protocol 8, 11, 13)

# Counterbalanced order; None stands for the locked candidate.
M4_ORDER = (("C", 1), (None, 1), (None, 2), ("C", 2))
EXPORT_FIELDS = (
    "question_id",
    "answerable",
    "answer_status",
    "verdict",
    "correctness",
    "latency_ms",
    "repetition",
)
EXPORT_LEDGER = (
    "chat_requests",
    "embedding_requests",
    "failed_requests",
    "usage_missing",
    "chat_input_tokens",
    "chat_output_tokens",
    "embedding_tokens",
)
EXPORT_JUDGE = ("judge_requests", "judge_input_tokens", "judge_output_tokens")
EXPORT_REPORT = (
    "policy",
    "policy_version",
    "repetition",
    "protocol_role",
    "snapshot_id",
    "dataset_sha256",
    "generation_model",
    "judge_model",
    "judge_evidence",
    "embedding_memo",
    "code_sha256",
    "support_code_sha256",
    "prompt_sha256",
    "git_head",
    "git_dirty",
)


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git_head():
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def lock_candidate(result, path=CANDIDATE_LOCK, manifest=MANIFEST):
    """Record the dev selection once, before M4; never overwritten (protocol 13.5)."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Ung vien da khoa tai {path}; khong ghi de")
    text = json.dumps(result, ensure_ascii=False, sort_keys=True, default=str)
    lock = dict(
        selected=result["selected"],
        m4_allowed=result["selected"] != "C",
        note=result.get("selection_note"),
        delta=DELTA,
        screening_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        manifest_sha256=_sha256(manifest),
        freeze_id=json.loads(Path(manifest).read_text(encoding="utf-8"))["freeze_id"],
        git_head=_git_head(),
        locked_at=datetime.now(timezone.utc).isoformat(),
    )
    path.write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return lock


def m4_paths(heldout_dir):
    folder = Path(heldout_dir)
    return dict(
        manifest=folder / "manifest.frozen.json",
        dataset=folder / "v3_test.json",
        db=folder / "heldout.sqlite3",
        runs=folder / "m4",
    )


def m4_plan(heldout_dir, lock):
    paths = m4_paths(heldout_dir)
    batches = []
    for policy, rep in M4_ORDER:
        policy = policy or lock["selected"]
        batches.append(
            dict(policy=policy, repetition=rep, output=paths["runs"] / f"{policy}__r{rep}.json")
        )
    return batches


def m4_run(heldout_dir, runner=None, budget_path=BUDGET_FILE, lock_path=CANDIDATE_LOCK):
    """Owner-run held-out evaluation with exactly the dev settings; prints numbers only."""
    lock = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    if not lock["m4_allowed"]:
        return dict(ran=False, refused=["khong co ung vien qua sang loc: dung truoc M4 (13.2)"])
    paths = m4_paths(heldout_dir)
    missing = [str(p) for key, p in paths.items() if key != "runs" and not p.is_file()]
    if missing:
        return dict(ran=False, refused=[f"thieu file: {m}" for m in missing])
    if json.loads(paths["manifest"].read_text(encoding="utf-8"))["freeze_id"] != lock["freeze_id"]:
        return dict(ran=False, refused=["freeze_id cua manifest khac ban da khoa"])
    count = len(json.loads(paths["dataset"].read_text(encoding="utf-8"))["questions"])
    estimate = sum(
        count * (UNIT_TOKENS[b["policy"]] + JUDGE_TOKENS) for b in m4_plan(heldout_dir, lock)
    )
    budget = json.loads(Path(budget_path).read_text(encoding="utf-8"))
    refused = budget_gate(estimate, budget, db=paths["db"]) if runner is None else []
    if refused:
        return dict(ran=False, estimate_tokens=estimate, refused=refused)
    runner = runner or evaluate.research_grade
    done = []
    for batch in m4_plan(heldout_dir, lock):
        output = batch["output"]
        if output.exists():  # resume after an interruption; a finished run is never redone
            done.append(dict(policy=batch["policy"], repetition=batch["repetition"], skipped=True))
            continue
        report = runner(
            paths["dataset"],
            paths["manifest"],
            "heldout",
            paths["db"],
            output,
            "test",
            "hybrid",
            mode="retry",
            freeze_id=lock["freeze_id"],
            repetition=batch["repetition"],
            embedding_memo=True,
            judge_evidence="cited",
            correctness=True,
            use_history=False,
            policy=batch["policy"],
        )
        book_usage(budget, report_usage(report), "M4", budget_path)
        failures = sum(1 for e in report["grades"] if e["answer_status"] == "service_error")
        done.append(
            dict(
                policy=batch["policy"],
                repetition=batch["repetition"],
                questions=len(report["grades"]),
                service_errors=failures,
            )
        )
    return dict(ran=True, estimate_tokens=estimate, done=done)


def _calls_without_usage(entry):
    calls = (entry.get("calls") or []) + (entry.get("judge_calls") or [])
    return sum(1 for c in calls if c.get("usage") is None and c.get("missing_reason") is None)


def m4_export(heldout_dir, out=None):
    """Owner-side: reduce M4 reports to IDs and numbers (allowlist) for the agent."""
    paths = m4_paths(heldout_dir)
    dataset = json.loads(paths["dataset"].read_text(encoding="utf-8"))
    clusters = {q["question_id"]: q["cluster"] for q in dataset["questions"]}
    reports = []
    for path in sorted(paths["runs"].glob("*.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        meta = {k: report.get(k) for k in EXPORT_REPORT}
        meta["freeze_id"] = (report.get("authorization") or {}).get("freeze_id")
        entries = []
        for e in report["grades"]:
            row = {k: e.get(k) for k in EXPORT_FIELDS}
            row["cluster"] = clusters[e["question_id"]]
            row["ledger_totals"] = {k: (e.get("ledger_totals") or {}).get(k) for k in EXPORT_LEDGER}
            row["judge_totals"] = {k: (e.get("judge_totals") or {}).get(k) for k in EXPORT_JUDGE}
            row["calls_without_usage"] = _calls_without_usage(e)
            entries.append(row)
        reports.append(dict(meta, grades=entries))
    export = dict(
        kind="m4_export",
        dataset_sha256=_sha256(paths["dataset"]),
        manifest_sha256=_sha256(paths["manifest"]),
        created_at=datetime.now(timezone.utc).isoformat(),
        reports=reports,
    )
    if out is not None:
        Path(out).write_text(
            json.dumps(export, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return export


def m4_analyze(export, lock):
    """Section 8: NI by paired cluster bootstrap, AC3/AC4/AC5, AC2 reported separately."""
    candidate = lock["selected"]
    runs, clusters, problems = defaultdict(lambda: defaultdict(list)), {}, []
    for report in export["reports"]:
        if report.get("freeze_id") != lock["freeze_id"]:
            problems.append(f"freeze_id lech: {report.get('policy')} r{report.get('repetition')}")
        if report.get("git_dirty"):
            problems.append(f"git_dirty: {report.get('policy')} r{report.get('repetition')}")
        if report.get("protocol_role") != "heldout":
            problems.append(f"role khac heldout: {report.get('policy')}")
        for e in report["grades"]:
            runs[report["policy"]][e["question_id"]].append(e)
            clusters[e["question_id"]] = e["cluster"]
    if set(runs) != {"C", candidate}:
        return dict(status="incomplete", policies=sorted(runs), problems=problems)
    hashes = {json.dumps(r.get("code_sha256"), sort_keys=True) for r in export["reports"]}
    if len(hashes) != 1:
        problems.append("code_sha256 khac nhau giua cac luot")
    reps = {p: sorted({len(v) for v in runs[p].values()}) for p in runs}
    if reps != {"C": [2], candidate: [2]}:
        problems.append(f"so luot moi cau khong phai 2: {reps}")
    ref, cand = runs["C"], runs[candidate]
    keys = sorted(q for q in ref if q in cand and ref[q][0]["answerable"])
    a = {q: st.mean(gc(e) for e in ref[q]) for q in keys}
    b = {q: st.mean(gc(e) for e in cand[q]) for q in keys}
    boot = evaluate.paired_cluster_bootstrap(
        a, b, {q: clusters[q] for q in keys}, resamples=RESAMPLES, seed=SEED
    )
    outcome = evaluate.classify_noninferiority(boot["lb5"], boot["ub95"], DELTA)
    s_ref, s_cand = policy_summary(ref), policy_summary(cand)
    checks = guardrails(s_cand, s_ref)
    calls_missing = sum(e["calls_without_usage"] for r in export["reports"] for e in r["grades"])
    checks["ac5"] = calls_missing == 0
    flat = {p: [e for es in runs[p].values() for e in es if e["answerable"]] for p in runs}
    rate_ci = {
        p: dict(
            wrong_ungrounded_all=wilson(sum(wrong_or_ungrounded(e) for e in es), len(es)),
            false_abstention=wilson(
                sum(e["answer_status"] == "insufficient_evidence" for e in es), len(es)
            ),
        )
        for p, es in flat.items()
    }
    ac2 = dict(
        prompt_ratio=round(s_cand["prompt_tokens_mean"] / s_ref["prompt_tokens_mean"], 4),
        p50_ratio=round(s_cand["latency_p50"] / s_ref["latency_p50"], 4),
        p95_delta_ms=round(s_cand["latency_p95"] - s_ref["latency_p95"], 1),
    )
    ac2["met"] = (
        ac2["prompt_ratio"] <= 0.5 and ac2["p50_ratio"] <= 0.6 and ac2["p95_delta_ms"] <= 1000
    )
    success = outcome == "non_inferior" and all(checks.values()) and not problems
    return dict(
        status="ok" if not problems else "problems",
        problems=problems,
        candidate=candidate,
        delta=DELTA,
        questions=len(keys),
        clusters=len({clusters[q] for q in keys}),
        p_d=round(st.mean(a[q] != b[q] for q in keys), 4),
        bootstrap=boot,
        outcome=outcome,
        checks=checks,
        success=success,
        ac2=ac2,
        reference=s_ref,
        summary=s_cand,
        rate_ci=rate_ci,
        classification="exploratory, preregistered (DEC-07); NI theo judge tu dong (Phu luc A)",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "run"):
        p = sub.add_parser(name)
        p.add_argument("stage", choices=tuple(STAGES))
    sub.add_parser("analyze")
    sub.add_parser("lock", help="khoa ung vien tu analyze (mot lan, truoc M4)")
    for name in ("m4-run", "m4-export"):
        p = sub.add_parser(name, help="chu du an tu chay trong terminal cua minh")
        p.add_argument("--heldout-dir", type=Path, required=True)
    sub.choices["m4-export"].add_argument("--out", type=Path, required=True)
    p = sub.add_parser("m4-analyze")
    p.add_argument("--export", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "plan":
        batches = plan(args.stage)
        result = dict(
            stage=args.stage,
            batches=len(batches),
            questions_runs=sum(b["questions"] for b in batches),
            estimate_tokens=sum(b["estimate_tokens"] for b in batches),
            cap_tokens=round(CAP_FACTOR * sum(b["estimate_tokens"] for b in batches)),
            gate=budget_gate(
                sum(b["estimate_tokens"] for b in batches),
                json.loads(BUDGET_FILE.read_text(encoding="utf-8")),
            ),
        )
    elif args.command == "run":
        result = run(args.stage)
    elif args.command == "analyze":
        result = analyze()
    elif args.command == "lock":
        result = lock_candidate(analyze())
    elif args.command == "m4-run":
        result = m4_run(args.heldout_dir)
    elif args.command == "m4-export":
        export = m4_export(args.heldout_dir, args.out)
        result = dict(out=str(args.out), reports=len(export["reports"]))
    else:
        lock = json.loads(CANDIDATE_LOCK.read_text(encoding="utf-8"))
        result = m4_analyze(json.loads(args.export.read_text(encoding="utf-8")), lock)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
