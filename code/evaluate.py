"""Retrieval evaluation using the same snapshot and functions as the application."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import uuid

from config import ROOT, Settings
from retrieval import retrieve
from storage import Storage


def matches(row, label):
    return (
        row["version"] == label["sha256"]
        and row["page"] == label["page"]
        and (not label.get("region") or row["region"] == label["region"])
        and (not label.get("contains") or label["contains"].casefold() in row["text"].casefold())
    )


def score_retrieval(rows, groups):
    """Each required evidence group may have alternative acceptable source spans."""
    if not groups:
        return dict(recall_at_5=None, mrr_at_10=None)
    found = sum(any(matches(row, label) for row in rows[:5] for label in group) for group in groups)
    rank = next(
        (
            n
            for n, row in enumerate(rows[:10], 1)
            if any(matches(row, label) for group in groups for label in group)
        ),
        None,
    )
    return dict(recall_at_5=found / len(groups), mrr_at_10=1 / rank if rank else 0.0)


def evaluate(
    store, dataset, split="debug", method="bm25", deduplicate=False, subject_scope=True, client=None
):
    all_cases = dataset["questions"]
    if len({q["question_id"] for q in all_cases}) != len(all_cases):
        raise ValueError("question_id trung trong benchmark")
    families = defaultdict(set)
    for case in all_cases:
        families[case.get("family", case["question_id"])].add(case["split"])
        if (
            not case["question"].strip()
            or case["split"] not in ("debug", "dev", "test")
            or not case["subject_ids"]
            or bool(case.get("evidence_groups")) != bool(case["answerable"])
            or any(not group for group in case.get("evidence_groups", []))
        ):
            raise ValueError("Cau hoi/nhan/split benchmark khong hop le")
    if any(len(splits) > 1 for splits in families.values()):
        raise ValueError("Cung ho cau hoi dang nam o nhieu split")
    cases = [q for q in all_cases if q["split"] == split]
    if not cases or len({q["question_id"] for q in cases}) != len(cases):
        raise ValueError("Split rong hoac question_id trung")
    snapshot = store.get_snapshot()
    if snapshot is None:
        raise ValueError("Chua co snapshot de danh gia")
    valid_checksums = {store.get_version(v["version_id"])["checksum"] for v in snapshot["versions"]}
    runs = []
    for case in cases:
        labels = case.get("evidence_groups", [])
        if any(label["sha256"] not in valid_checksums for group in labels for label in group):
            raise ValueError(f"Bang chung khong nam trong snapshot: {case['question_id']}")
        start = time.perf_counter()
        rows = retrieve(
            store,
            case["question"],
            case["subject_ids"] if subject_scope else None,
            method,
            10,
            snapshot["snapshot_id"],
            client,
            deduplicate,
        )
        runs.append(
            dict(
                question_id=case["question_id"],
                subject_ids=case["subject_ids"],
                answerable=case["answerable"],
                metrics=score_retrieval(rows, labels)
                if case["answerable"]
                else score_retrieval([], []),
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                retrieved=[
                    dict(
                        chunk_id=r["chunk_id"],
                        sha256=r["version"],
                        page=r["page"],
                        region=r["region"],
                        score=r["score"],
                    )
                    for r in rows
                ],
            )
        )
    scored = [r for r in runs if r["answerable"]]
    by_subject = defaultdict(list)
    for r in scored:
        for s in r["subject_ids"]:
            by_subject[s].append(r)

    def aggregate(values):
        return dict(
            questions=len(values),
            recall_at_5=sum(r["metrics"]["recall_at_5"] for r in values) / len(values)
            if values
            else None,
            mrr_at_10=sum(r["metrics"]["mrr_at_10"] for r in values) / len(values)
            if values
            else None,
        )

    per_subject = {s: aggregate(values) for s, values in by_subject.items()}
    return dict(
        snapshot_id=snapshot["snapshot_id"],
        chunks_sha256=snapshot["chunks_sha256"],
        dataset_version=dataset["version"],
        split=split,
        method=method,
        deduplicate=deduplicate,
        subject_scope=subject_scope,
        independent=dataset.get("independent", False),
        summary=aggregate(scored),
        per_subject=per_subject,
        macro_subject_recall_at_5=sum(v["recall_at_5"] for v in per_subject.values())
        / len(per_subject)
        if per_subject
        else None,
        no_answer_questions=sum(not r["answerable"] for r in runs),
        note="No-answer cases have no retrieval-recall denominator; refusal/generation needs separate grading.",
        runs=runs,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data/benchmark/questions.json")
    parser.add_argument("--db", type=Path, default=Settings.from_env().database)
    parser.add_argument("--split", choices=["debug", "dev", "test"], default="debug")
    parser.add_argument("--method", choices=["bm25", "dense", "hybrid"], default="bm25")
    parser.add_argument("--deduplicate", action="store_true")
    parser.add_argument("--all-subjects", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    raw = args.dataset.read_bytes()
    dataset = json.loads(raw.decode("utf-8"))
    with Storage(args.db) as store:
        report = evaluate(
            store, dataset, args.split, args.method, args.deduplicate, not args.all_subjects
        )
    report.update(
        created_at=datetime.now(timezone.utc).isoformat(),
        dataset_sha256=hashlib.sha256(raw).hexdigest(),
    )
    output = (
        args.output
        or ROOT / "experiments" / f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(
        json.dumps(
            dict(output=str(output), summary=report["summary"], independent=report["independent"]),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
