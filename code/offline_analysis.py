"""E1 retrieval research from existing logs and local BM25 only (no API, no network).

Reads experiment logs produced on snapshot 6916b5ee, recomputes BM25 locally where no
log exists, and writes one JSON report. Dev data only; held-out files are never read.
Usage: python offline_analysis.py --out ../experiments/<date>_e1_offline_retrieval.json
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import statistics as st

import benchmark
from config import ROOT, Settings
import evaluate
import rag
import retrieval

EXP = ROOT / "experiments"
BENCH = ROOT / "data" / "benchmark"
DEV_SETS = (
    "test_independent.json",
    "questions.json",
    "rag_next_diagnostic.json",
    "rag_next_dialogue.json",
    "v3_dev.json",
)
SCOPE_LOG = "20261129_retrieval_scope_and_bm25_analyzer.json"
FOCUS_LOG = "20261130_answer_quality_focused_retrieval.json"


class Corpus:
    def __init__(self, db):
        self.snapshot_id, chunks = benchmark.read_snapshot(db)
        self.chunks = chunks
        self.by_id = {row["chunk_id"]: row for row in chunks}
        self.page_text = defaultdict(list)
        for row in chunks:
            self.page_text[(row["version"], row["page"])].append(row["text"])
        _, _, tiktoken = retrieval.dense_dependencies()
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def rows(self, ids):
        return [self.by_id[i] for i in ids if i in self.by_id]

    def scope(self, subject_ids):
        return [r for r in self.chunks if set(subject_ids) & set(r["subject_ids"])]

    def evidence_language(self, question):
        text = " ".join(
            " ".join(self.page_text.get((label["sha256"], label["page"]), []))
            for group in question.get("evidence_groups", [])
            for label in group
        )
        return benchmark.language_of(text) if text else "none"

    def context(self, rows, budget=4000):
        """Same block format and budget rule as rag.build_context, without file hashing."""
        used, kept, dropped, seen = 0, [], [], set()
        for n, row in enumerate(rows, 1):
            key = " ".join(row["text"].split())
            if key in seen:
                dropped.append("duplicate")
                continue
            block = f"[E{len(kept) + 1}] {row['file']} | trang PDF {row['page']}\n{row['text']}"
            tokens = len(self.encoding.encode(block, disallowed_special=()))
            if used + tokens > budget:
                dropped.append("budget")
                continue
            used += tokens
            kept.append(row)
            seen.add(key)
        return kept, used, dropped


def coverage(rows, groups):
    if not groups:
        return None
    return sum(any(evaluate.matches(r, lab) for r in rows for lab in g) for g in groups) / len(
        groups
    )


def precision(rows, groups):
    if not rows:
        return None
    labels = [lab for g in groups for lab in g]
    return sum(any(evaluate.matches(r, lab) for lab in labels) for r in rows) / len(rows)


def mean(values):
    values = [v for v in values if v is not None]
    return round(st.mean(values), 4) if values else None


def load_questions():
    out = {}
    for name in DEV_SETS:
        data = benchmark.load_dataset(BENCH / name)[0]
        for q in data["questions"]:
            out[(name, q["question_id"])] = q
    return out


# ------------------------------------------------------------- A. methods from scope log


def methods_from_scope_log(corpus, questions):
    log = json.loads((EXP / SCOPE_LOG).read_text(encoding="utf-8"))
    sets = {
        "diagnostic": ("rag_next_diagnostic.json", log["runs"]["before"], "diagnostic/scoped/{m}"),
        "test_v2": ("test_independent.json", log["runs"]["heldout"], "accented/scoped/{m}"),
    }
    names = {
        "bm25": ("bm25", "bm25/vi-fold"),
        "dense": ("dense", "dense"),
        "hybrid": ("hybrid", "hybrid/vi-fold"),
    }
    result = {}
    for label, (dataset, runs, pattern) in sets.items():
        per_method = {}
        ranked = {}
        for method, (diag_key, v2_key) in names.items():
            key = pattern.format(m=diag_key if label == "diagnostic" else v2_key)
            run = runs[key]
            assert run["snapshot_id"] == corpus.snapshot_id
            ranked[method] = {
                r["question_id"]: [x["chunk_id"] for x in r["retrieved"]] for r in run["runs"]
            }
            answerable = [
                q for (n, qid), q in questions.items() if n == dataset and q["answerable"]
            ]
            per_method[method] = {
                f"group_coverage@{k}": mean(
                    coverage(
                        corpus.rows(ranked[method][q["question_id"]][:k]), q["evidence_groups"]
                    )
                    for q in answerable
                )
                for k in (1, 5, 10)
            }
            per_method[method]["log_key"] = key
        answerable = [q for (n, _), q in questions.items() if n == dataset and q["answerable"]]
        agreement, unique = [], Counter()
        failures = []
        for q in answerable:
            qid = q["question_id"]
            b5, d5 = set(ranked["bm25"][qid][:5]), set(ranked["dense"][qid][:5])
            agreement.append(len(b5 & d5) / len(b5 | d5) if b5 | d5 else 1.0)
            hit_b = coverage(corpus.rows(ranked["bm25"][qid][:10]), q["evidence_groups"]) > 0
            hit_d = coverage(corpus.rows(ranked["dense"][qid][:10]), q["evidence_groups"]) > 0
            unique[
                {(1, 1): "both", (1, 0): "bm25_only", (0, 1): "dense_only", (0, 0): "neither"}[
                    (hit_b, hit_d)
                ]
            ] += 1
            if not coverage(corpus.rows(ranked["hybrid"][qid][:5]), q["evidence_groups"]):
                failures.append(
                    dict(
                        question_id=qid,
                        evidence_language=corpus.evidence_language(q),
                        category=q.get("category"),
                        bm25_hit10=hit_b,
                        dense_hit10=hit_d,
                    )
                )
        result[label] = dict(
            dataset=dataset,
            answerable=len(answerable),
            methods=per_method,
            bm25_dense_top5_jaccard_mean=mean(agreement),
            gold_at10_by_branch=dict(unique),
            hybrid_top5_failures=len(failures),
            hybrid_top5_failures_by_evidence_language=dict(
                Counter(f["evidence_language"] for f in failures)
            ),
            answerable_by_evidence_language=dict(
                Counter(corpus.evidence_language(q) for q in answerable)
            ),
            failures=failures,
        )
    return result


# ------------------------------------------------- B. focused pipeline stages (trace log)


def stages_from_focus_log(corpus, questions, scope_methods):
    log = json.loads((EXP / FOCUS_LOG).read_text(encoding="utf-8"))
    scope = json.loads((EXP / SCOPE_LOG).read_text(encoding="utf-8"))["runs"]["heldout"][
        "accented/scoped/hybrid/vi-fold"
    ]
    initial = {r["question_id"]: [x["chunk_id"] for x in r["retrieved"]] for r in scope["runs"]}
    out = {}
    for run_name, dataset in (
        ("after/retry/test/rep1", "test_independent.json"),
        ("after/retry/test/rep2", "test_independent.json"),
        ("after/retry/debug/rep1", "questions.json"),
    ):
        rows = defaultdict(list)
        for g in log["runs"][run_name]["grades"]:
            q = questions[(dataset, g["question_id"])]
            if not q["answerable"]:
                continue
            steps = {s["stage"]: s for s in g["trace"]}
            fused = steps["retrieve_focus"]["candidate_chunk_ids"]
            selected = steps.get("select", {}).get("selected", [])
            select_top5 = (selected + [c for c in fused if c not in selected])[:5]
            added = [
                c for s in g["trace"] if s["stage"] == "retrieve_more" for c in s["new_chunk_ids"]
            ]
            groups = q["evidence_groups"]
            contexts = {
                "W12": corpus.rows(fused[:12]),
                "L": corpus.rows(select_top5),
                "C_approx": corpus.rows(select_top5 + added[:4]),
            }
            if dataset == "test_independent.json" and g["question_id"] in initial:
                contexts["F"] = corpus.rows(initial[g["question_id"]][:5])
            rows["fused@5"].append(coverage(corpus.rows(fused[:5]), groups))
            rows["fused@12"].append(coverage(corpus.rows(fused[:12]), groups))
            rows["fused@20"].append(coverage(corpus.rows(fused[:20]), groups))
            rows["select@5"].append(coverage(corpus.rows(select_top5), groups))
            rows["coverage_added_gold"].append(
                float(
                    coverage(corpus.rows(select_top5 + added), groups)
                    > coverage(corpus.rows(select_top5), groups)
                )
            )
            rows["coverage_rounds_with_additions"].append(float(bool(added)))
            for name, ctx_rows in contexts.items():
                kept, used, dropped = corpus.context(ctx_rows)
                rows[f"{name}.context_tokens"].append(used)
                rows[f"{name}.gold_coverage"].append(coverage(kept, groups))
                rows[f"{name}.precision"].append(precision(kept, groups))
                rows[f"{name}.dropped_budget"].append(dropped.count("budget"))
                rows[f"{name}.dropped_duplicate"].append(dropped.count("duplicate"))
        summary = {}
        for key, values in rows.items():
            values = [v for v in values if v is not None]
            if key.endswith("context_tokens"):
                summary[key] = dict(
                    median=st.median(values), max=max(values), mean=round(st.mean(values), 1)
                )
            elif "dropped" in key:
                summary[key] = sum(values)
            else:
                summary[key] = mean(values)
        summary["questions"] = len(rows["fused@5"])
        out[run_name] = summary
    return out


# ------------------------------------------------------------- C. local BM25 everywhere


def local_bm25(corpus, questions):
    out = {}
    by_set = defaultdict(list)
    for (name, _), q in questions.items():
        if q["answerable"]:
            by_set[name].append(q)
    for name, qs in by_set.items():
        cov = defaultdict(list)
        by_type = defaultdict(list)
        for q in qs:
            ranked = retrieval.search(q["question"], corpus.scope(q["subject_ids"]), 20)
            for k in (5, 10, 20):
                cov[k].append(coverage(ranked[:k], q["evidence_groups"]))
            qtype = (q.get("review") or {}).get("question_type") or benchmark.suggest_type(q)
            by_type[qtype].append(coverage(ranked[:5], q["evidence_groups"]))
            by_type["evidence_" + corpus.evidence_language(q)].append(
                coverage(ranked[:5], q["evidence_groups"])
            )
        out[name] = dict(
            answerable=len(qs),
            **{f"group_coverage@{k}": mean(v) for k, v in cov.items()},
            group_coverage5_by_type={k: [mean(v), len(v)] for k, v in sorted(by_type.items())},
        )
    return out


def page_requests(corpus, questions):
    """Page-N questions: does the page-filtered retrieval of C/L reach the gold page?"""
    out = []
    for (name, qid), q in questions.items():
        match = re.search(r"\btrang\s+(\d+)", q["question"], re.I)
        if not match:
            continue
        page = int(match[1])
        scope = corpus.scope(q["subject_ids"])
        plain = retrieval.search(q["question"], scope, 5)
        on_page = retrieval.search(q["question"], [r for r in scope if r["page"] == page], 5)
        out.append(
            dict(
                dataset=name,
                question_id=qid,
                answerable=q["answerable"],
                requested_page=page,
                gold_on_requested_page=any(
                    lab["page"] == page for g in q.get("evidence_groups", []) for lab in g
                ),
                bm25_top5_gold=coverage(plain, q["evidence_groups"]) if q["answerable"] else None,
                page_filter_top5_gold=coverage(on_page, q["evidence_groups"])
                if q["answerable"]
                else None,
                page_filter_documents=len({r["version"] for r in on_page}),
            )
        )
    return out


def language_intervention(corpus, questions):
    """BM25 gold rank for the original question vs the two logged LLM rewrites."""
    log = json.loads((EXP / FOCUS_LOG).read_text(encoding="utf-8"))
    rows = []
    for run_name, dataset in (
        ("after/retry/test/rep1", "test_independent.json"),
        ("after/retry/debug/rep1", "questions.json"),
    ):
        for g in log["runs"][run_name]["grades"]:
            q = questions[(dataset, g["question_id"])]
            variants = next(
                (s.get("queries", []) for s in g["trace"] if s["stage"] == "expand"), []
            )
            if not q["answerable"] or len(variants) < 2:
                continue
            scope = corpus.scope(q["subject_ids"])
            ranks = []
            for text in (q["question"], variants[0], variants[1]):
                ranked = retrieval.search(text, scope, 50)
                ranks.append(
                    next(
                        (
                            n
                            for n, r in enumerate(ranked, 1)
                            if coverage([r], q["evidence_groups"][:1])
                        ),
                        None,
                    )
                )
            rows.append((corpus.evidence_language(q), ranks))
    out = {}
    for lang in ("en", "vi", "mixed"):
        sel = [r for code, r in rows if code == lang]
        if sel:
            out[lang] = dict(
                n=len(sel),
                **{
                    name: dict(
                        top5=sum(1 for r in sel if r[i] and r[i] <= 5),
                        top20=sum(1 for r in sel if r[i] and r[i] <= 20),
                    )
                    for i, name in enumerate(("original", "llm_vi_keywords", "llm_en_query"))
                },
            )
    return out


def prompt_overhead(corpus):
    """Prompt tokens of the generation call excluding context (system + question frame)."""
    system = len(corpus.encoding.encode(rag.SYSTEM_PROMPT + rag.REPAIR_HINTS["empty_answer"]))
    v3 = len(corpus.encoding.encode(rag.SYSTEM_PROMPT_V3_FAST))
    return dict(
        system_v2=system,
        system_v3_fast=v3,
        note="cl100k counts; billing uses the provider tokenizer",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Settings.from_env().database)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    corpus = Corpus(args.db)
    questions = load_questions()
    methods = methods_from_scope_log(corpus, questions)
    report = dict(
        kind="e1_offline_retrieval",
        snapshot_id=corpus.snapshot_id,
        api_calls=0,
        sources=[SCOPE_LOG, FOCUS_LOG, "local BM25 (vi-fold)"] + list(DEV_SETS),
        methods_logged=methods,
        focused_stages=stages_from_focus_log(corpus, questions, methods),
        local_bm25=local_bm25(corpus, questions),
        page_requests=page_requests(corpus, questions),
        language_intervention_bm25=language_intervention(corpus, questions),
        prompt_overhead=prompt_overhead(corpus),
        provenance=evaluate.code_provenance(),
    )
    benchmark.write_new(args.out, benchmark.dump_json(report))
    print(
        json.dumps({k: v for k, v in report.items() if k in ("snapshot_id", "api_calls")}, indent=1)
    )


if __name__ == "__main__":
    main()
