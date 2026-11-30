"""Benchmark preparation for the research protocol (M1): review, split, manifest, isolation.

Local only: no API call and no network. Every command except `search` prints IDs,
counts and hashes only, never question or answer text, so it can be run on held-out
data without exposing that data in a terminal log. The tools assist human reviewers;
they never accept, reject or label a question on their own.
"""

import argparse
import base64
import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import re
import sqlite3
import sys
import unicodedata

from config import ROOT, Settings
from errors import HeldOutGuardError, IntegrityError
import evaluate
import retrieval

REVIEW_KIND = "benchmark_human_review"
REVIEW_SCHEMA = 1
LEGACY_REVIEW_KIND = "test_v3_human_review"
LEGACY_DECISIONS = {"ok": "accept", "edit": "edit", "drop": "reject"}
DECISIONS = ("accept", "edit", "reject")
CLARITY = ("clear", "ambiguous")
CORPUS_ANSWERABLE = ("yes", "no", "partial", "uncertain")
EVIDENCE_STATUS = ("complete", "incomplete", "wrong_page", "not_applicable")
QUESTION_TYPES = (
    "single_fact",
    "single_passage_multi_fact",
    "multi_passage",
    "reasoning_multi_hop",
    "unanswerable",
)
LANGUAGES = ("vi", "en", "mixed")
ROLES = evaluate.PROTOCOL_ROLES
STRATEGIES = ("document_disjoint", "stratified")
NEAR_DUP_THRESHOLD = 0.6
NEAR_DUP_SHINGLE = 5
_VI = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]")


# ---------------------------------------------------------------- basics


def sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def load_dataset(path):
    raw = Path(path).read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        raise ValueError("Dataset phai la JSON co danh sach questions")
    return data, raw, sha256_bytes(raw)


def ensure_outside_repo(path, allow_inside_repo=False, label="output"):
    """Protected content (held-out, review pages) must be written outside the repository."""
    if allow_inside_repo:
        return
    if evaluate._inside(evaluate._real(path), evaluate._real(ROOT)):
        raise HeldOutGuardError(
            f"{label} phai nam ngoai repository (dung --allow-inside-repo chi cho du lieu dev)"
        )


def write_new(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(text)
    return path


def dump_json(data):
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def evidence_documents(question):
    return sorted({label["sha256"] for g in question.get("evidence_groups", []) for label in g})


def language_of(text):
    """vi / en / mixed by the share of words carrying Vietnamese diacritics (a hint)."""
    words = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text or "").lower())
    if not words:
        return "mixed"
    share = sum(bool(_VI.search(w)) for w in words) / len(words)
    return "vi" if share >= 0.3 else "en" if share <= 0.05 else "mixed"


def suggest_type(question):
    """Structural hint from the labels; reasoning_multi_hop is never suggested."""
    if not question.get("answerable"):
        return "unanswerable"
    groups = question.get("evidence_groups", [])
    if len(groups) <= 1:
        return "single_fact"
    places = {(g[0]["sha256"], g[0]["page"], g[0].get("region")) for g in groups if g}
    return "single_passage_multi_fact" if len(places) == 1 else "multi_passage"


def validate_dataset(data):
    """Schema problems as (question_id, problem) pairs; never the question text."""
    problems = []
    ids = Counter(q.get("question_id") for q in data["questions"])
    for q in data["questions"]:
        qid = q.get("question_id")
        if not qid or ids[qid] > 1:
            problems.append((qid, "question_id thieu hoac trung"))
        for key in ("question", "subject_ids", "answerable", "split"):
            if key not in q:
                problems.append((qid, f"thieu {key}"))
        if q.get("answerable"):
            groups = q.get("evidence_groups")
            if not groups or any(not g for g in groups):
                problems.append((qid, "cau co dap an can evidence_groups khong rong"))
            for g in groups or []:
                for label in g:
                    if not re.fullmatch(r"[0-9a-f]{64}", str(label.get("sha256", ""))):
                        problems.append((qid, "nhan bang chung thieu sha256"))
                    if type(label.get("page")) is not int:
                        problems.append((qid, "nhan bang chung thieu page"))
    return problems


# ---------------------------------------------------------------- snapshot (read-only)


def read_snapshot(db_path, snapshot_id=None):
    """Snapshot ID and chunks, read with mode=ro and hash-checked; never writes the DB."""
    db = Path(db_path).resolve()
    if not db.is_file():
        raise FileNotFoundError("Khong thay DB")
    connection = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        if snapshot_id is None:
            snapshot_id = connection.execute("SELECT active_snapshot FROM corpus_state").fetchone()[
                0
            ]
        row = connection.execute(
            "SELECT artifact_path, chunks_sha256 FROM snapshots WHERE snapshot_id=?",
            (snapshot_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise IntegrityError("Snapshot khong ton tai trong DB")
    chunks, digest = retrieval.read_chunks(Path(row[0]) / "chunks.jsonl")
    if digest != row[1]:
        raise IntegrityError("Snapshot chunks da thay doi; dung tra cuu de tranh sai nguon")
    return snapshot_id, chunks


def _source_paths(chunks):
    return {row["version"]: row["source_path"] for row in chunks}


def _page_text(chunks, sha, page, limit=3000):
    text = "\n".join(r["text"] for r in chunks if r["version"] == sha and r["page"] == page)
    return text[:limit]


def render_pages(keys, sources, zoom=1.1, quality=70):
    """JPEG thumbnails of (sha, page) via PyMuPDF; source files are hash-checked first."""
    import ingestion

    pdf = ingestion.load_pymupdf()
    images, checked = {}, {}
    for sha, page in sorted(keys):
        path = sources.get(sha)
        if not path or not Path(path).is_file():
            continue
        if sha not in checked:
            checked[sha] = sha256_bytes(Path(path).read_bytes()) == sha
        if not checked[sha]:
            raise IntegrityError("File nguon khong khop sha256 cua nhan bang chung")
        with pdf.open(path) as doc:
            if not 1 <= page <= doc.page_count:
                continue
            pixmap = doc[page - 1].get_pixmap(matrix=pdf.Matrix(zoom, zoom))
            data = pixmap.tobytes(output="jpeg", jpg_quality=quality)
        images[f"{sha}:{page}"] = base64.b64encode(data).decode("ascii")
    return images


# ---------------------------------------------------------------- review page


def review_items(data, chunks, hint_k=5):
    """Items for the review page, with structural/language hints and BM25 absence hints."""
    sources = _source_paths(chunks)
    files = {row["version"]: row["file"] for row in chunks}
    items, keys = [], set()
    for q in data["questions"]:
        groups = []
        evidence_text = []
        for group in q.get("evidence_groups", []):
            labels = []
            for label in group:
                key = (label["sha256"], label["page"])
                keys.add(key)
                text = _page_text(chunks, *key)
                evidence_text.append(text)
                labels.append(
                    dict(
                        key=f"{key[0]}:{key[1]}",
                        sha256=key[0],
                        page=key[1],
                        region=label.get("region"),
                        contains=label.get("contains"),
                        file=files.get(key[0], "(khong co trong snapshot)"),
                        pdf=(Path(sources[key[0]]).as_uri() + f"#page={key[1]}")
                        if key[0] in sources
                        else "",
                        text=text,
                    )
                )
            groups.append(labels)
        hints = []
        if not q.get("answerable"):
            scope = [r for r in chunks if set(q.get("subject_ids", [])) & set(r["subject_ids"])]
            for row in retrieval.search(q["question"], scope, hint_k):
                key = (row["version"], row["page"])
                keys.add(key)
                hints.append(
                    dict(
                        key=f"{key[0]}:{key[1]}",
                        file=row["file"],
                        page=row["page"],
                        score=round(row["score"], 3),
                        text=row["text"][:600],
                        pdf=Path(row["source_path"]).as_uri() + f"#page={row['page']}",
                    )
                )
        items.append(
            dict(
                id=q["question_id"],
                subject_ids=q.get("subject_ids", []),
                category=q.get("category"),
                answerable=bool(q.get("answerable")),
                question=q["question"],
                reference_answer=q.get("reference_answer", ""),
                groups=groups,
                hints=hints,
                absence_checked_terms=q.get("absence_checked_terms", []),
                suggest=dict(
                    question_type=suggest_type(q),
                    question_language=language_of(q["question"]),
                    evidence_language=language_of(" ".join(evidence_text))
                    if evidence_text
                    else "mixed",
                ),
            )
        )
    return items, keys


def build_review_page(
    dataset_path,
    out_path,
    db_path=None,
    snapshot_id=None,
    images=True,
    allow_inside_repo=False,
):
    ensure_outside_repo(out_path, allow_inside_repo, "trang duyet")
    data, _, digest = load_dataset(dataset_path)
    problems = validate_dataset(data)
    if problems:
        raise ValueError(f"Dataset co {len(problems)} loi schema; chay lenh validate")
    snapshot_id, chunks = read_snapshot(
        db_path or Settings.from_env().database, snapshot_id or data.get("snapshot_id")
    )
    items, keys = review_items(data, chunks)
    pictures = render_pages(keys, _source_paths(chunks)) if images else {}
    meta = dict(
        kind=REVIEW_KIND,
        schema=REVIEW_SCHEMA,
        dataset_sha256=digest,
        dataset_version=data.get("version"),
        snapshot_id=snapshot_id,
        legacy_key=f"duyet_test_v3:{data.get('version')}",
        built_at=datetime.now(timezone.utc).isoformat(),
        labels=dict(
            decision=DECISIONS,
            clarity=CLARITY,
            corpus_answerable=CORPUS_ANSWERABLE,
            evidence_status=EVIDENCE_STATUS,
            question_type=QUESTION_TYPES,
            language=LANGUAGES,
        ),
    )
    payload = json.dumps(dict(meta=meta, items=items, images=pictures), ensure_ascii=False)
    # "<" is escaped so no question text can close the script element.
    page = REVIEW_HTML.replace("__PAYLOAD__", payload.replace("<", "\\u003c")).replace(
        "__SCRIPT__", REVIEW_JS
    )
    write_new(out_path, page)
    return dict(
        out=str(out_path),
        questions=len(items),
        answerable=sum(i["answerable"] for i in items),
        page_images=len(pictures),
        absence_hints=sum(len(i["hints"]) for i in items),
        dataset_sha256=digest,
        snapshot_id=snapshot_id,
    )


# ---------------------------------------------------------------- applying a review


def record_problems(question, record):
    """Blocking problems of one review record (the page runs the same rules)."""
    out = []
    decision = record.get("decision")
    if decision not in DECISIONS:
        return ["chua co quyet dinh"]
    if decision == "reject":
        return [] if (record.get("note") or "").strip() else ["loai can ghi ly do"]
    for key, allowed in (
        ("clarity", CLARITY),
        ("corpus_answerable", CORPUS_ANSWERABLE),
        ("evidence_status", EVIDENCE_STATUS),
        ("question_type", QUESTION_TYPES),
        ("question_language", LANGUAGES),
        ("evidence_language", LANGUAGES),
    ):
        if record.get(key) not in allowed:
            out.append(f"thieu nhan {key}")
    if not (record.get("question") or "").strip():
        out.append("cau hoi rong")
    answerable = record.get("corpus_answerable") in ("yes", "partial")
    if answerable and not (record.get("reference_answer") or "").strip():
        out.append("dap an mau rong")
    if record.get("clarity") == "ambiguous" and decision == "accept":
        out.append("cau mo ho phai sua hoac loai")
    if (record.get("corpus_answerable") == "no") != (record.get("question_type") == "unanswerable"):
        out.append("corpus_answerable=no di cung question_type=unanswerable")
    if record.get("corpus_answerable") == "no":
        if not record.get("absence_confirmed") or not (record.get("searched_terms") or "").strip():
            out.append("cau khong co dap an can xac nhan da tim va ghi tu khoa")
        if record.get("evidence_status") != "not_applicable":
            out.append("cau khong co dap an dung evidence_status=not_applicable")
    elif record.get("evidence_status") == "not_applicable":
        out.append("cau co dap an can danh gia bang chung")
    if record.get("evidence_status") in ("incomplete", "wrong_page") and not page_fix(record):
        out.append("bang chung thieu/sai trang: ghi trang dung hoac loai")
    if page_fix(record) is None:
        out.append("trang dung phai la so nguyen, phan cach bang dau phay")
    if answerable and not question.get("evidence_groups") and not page_fix(record):
        out.append("cau co dap an nhung khong co trang bang chung")
    return out


def page_fix(record):
    """[] when empty, list of pages when valid, None when malformed."""
    text = (record.get("page_fix") or "").strip()
    if not text:
        return []
    try:
        pages = [int(p) for p in re.split(r"[,\s]+", text) if p]
    except ValueError:
        return None
    return pages if pages and all(p >= 1 for p in pages) else None


def from_legacy(payload, data):
    """Decisions exported by the old duyet_test_v3 page; labels must still be added."""
    if payload.get("kind") != LEGACY_REVIEW_KIND:
        raise ValueError("Khong phai file ket qua cua cong cu duyet cu")
    known = {q["question_id"] for q in data["questions"]}
    state = {}
    for qid, old in (payload.get("decisions") or {}).items():
        if qid in known and old.get("decision") in LEGACY_DECISIONS:
            state[qid] = dict(
                decision=LEGACY_DECISIONS[old["decision"]],
                question=old.get("question", ""),
                reference_answer=old.get("reference_answer", ""),
                note=old.get("note", ""),
                migrated_from=LEGACY_REVIEW_KIND,
            )
    return state


def apply_review(dataset_path, review_path, out_path, allow_inside_repo=False, allow_partial=False):
    """Reviewed dataset: edits applied, labels attached, rejected items removed (IDs kept)."""
    ensure_outside_repo(out_path, allow_inside_repo, "dataset da duyet")
    data, _, digest = load_dataset(dataset_path)
    review = json.loads(Path(review_path).read_text(encoding="utf-8"))
    if review.get("kind") != REVIEW_KIND or review.get("schema") != REVIEW_SCHEMA:
        raise ValueError("File duyet khong dung dinh dang benchmark_human_review")
    if review.get("dataset_sha256") != digest:
        raise ValueError("File duyet thuoc mot dataset khac (sha256 khong khop)")
    decisions = review.get("decisions") or {}
    unknown = sorted(set(decisions) - {q["question_id"] for q in data["questions"]})
    if unknown:
        raise ValueError(f"File duyet co {len(unknown)} ID khong thuoc dataset")
    missing, invalid = [], {}
    for q in data["questions"]:
        record = decisions.get(q["question_id"])
        if record is None:
            missing.append(q["question_id"])
            continue
        problems = record_problems(q, record)
        if problems:
            invalid[q["question_id"]] = problems
    if invalid or (missing and not allow_partial):
        return dict(ok=False, missing=missing, invalid=invalid)
    kept, rejected, excluded = [], [], []
    for q in data["questions"]:
        record = decisions.get(q["question_id"])
        if record is None:
            continue
        if record["decision"] == "reject":
            rejected.append(dict(question_id=q["question_id"], reason=record["note"].strip()))
            continue
        item = dict(q)
        changed = (
            record["question"].strip() != q["question"].strip()
            or (record.get("reference_answer") or "").strip()
            != (q.get("reference_answer") or "").strip()
        )
        item["question"] = record["question"].strip()
        item["reference_answer"] = (record.get("reference_answer") or "").strip()
        answerable = record["corpus_answerable"] in ("yes", "partial")
        item["answerable"] = answerable
        if not answerable:
            item["evidence_groups"] = []
        pages = page_fix(record)
        if answerable and pages:
            source = (evidence_documents(q) or [None])[0]
            if source is None:
                raise ValueError(f"{q['question_id']}: khong biet tai lieu de sua trang")
            # Page-level labels; the region/contains of the old label no longer apply.
            item["evidence_groups"] = [[dict(sha256=source, page=p)] for p in pages]
        item.pop("needs_human_review", None)
        item.pop("draft_status", None)
        item["review"] = dict(
            decision="edit" if changed or pages else record["decision"],
            clarity=record["clarity"],
            corpus_answerable=record["corpus_answerable"],
            evidence_status=record["evidence_status"],
            question_type=record["question_type"],
            question_language=record["question_language"],
            evidence_language=record["evidence_language"],
            required_facts=[
                f.strip() for f in (record.get("required_facts") or "").splitlines() if f.strip()
            ],
            searched_terms=(record.get("searched_terms") or "").strip() or None,
            page_fix=pages or None,
            reviewer=review.get("reviewer"),
            reviewed_at=record.get("at"),
            migrated_from=record.get("migrated_from"),
        )
        # Uncertain answerability or a still-ambiguous edited item stays out of the
        # primary population and is reported separately.
        item["primary_eligible"] = record["corpus_answerable"] != "uncertain" and (
            record["clarity"] == "clear"
        )
        if not item["primary_eligible"]:
            excluded.append(q["question_id"])
        kept.append(item)
    out = {k: v for k, v in data.items() if k != "questions"}
    out.update(
        version=f"{data.get('version')}-reviewed",
        review_status="human_reviewed" if not missing else "partially_reviewed",
        source_dataset_sha256=digest,
        reviewer=review.get("reviewer"),
        reviewed_at=review.get("exported_at"),
        rejected=rejected,
        questions=kept,
    )
    write_new(out_path, dump_json(out))
    return dict(
        ok=True,
        out=str(out_path),
        kept=len(kept),
        rejected=len(rejected),
        not_primary=len(excluded),
        missing=len(missing),
        types=dict(Counter(q["review"]["question_type"] for q in kept)),
    )


# ---------------------------------------------------------------- near-duplicates, clusters


def _fold(text):
    text = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", text))


def shingles(text, n=NEAR_DUP_SHINGLE):
    folded = _fold(text)
    if len(folded) <= n:
        return {folded}
    return {folded[i : i + n] for i in range(len(folded) - n + 1)}


def near_duplicates(left, right=None, threshold=NEAR_DUP_THRESHOLD, n=NEAR_DUP_SHINGLE):
    """(id_a, id_b, jaccard) pairs at or above threshold; texts are never returned."""
    a = [(q["question_id"], shingles(q["question"], n)) for q in left]
    b = a if right is None else [(q["question_id"], shingles(q["question"], n)) for q in right]
    pairs = []
    for i, (id_a, s_a) in enumerate(a):
        for j, (id_b, s_b) in enumerate(b):
            if right is None and j <= i:
                continue
            union = len(s_a | s_b)
            score = len(s_a & s_b) / union if union else 0.0
            if score >= threshold:
                pairs.append((id_a, id_b, round(score, 4)))
    return pairs


class _Union:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def cluster_questions(questions, near_pairs=()):
    """Connected components over documents, near-duplicates and subject-level refusals."""
    union = _Union()
    for q in questions:
        node = ("q", q["question_id"])
        union.find(node)
        docs = evidence_documents(q)
        if q.get("answerable") and docs:
            for doc in docs:
                union.join(node, ("doc", doc))
        else:
            # Refusal items have no document; group them by subject (and family).
            union.join(node, ("unanswerable", tuple(sorted(q.get("subject_ids", [])))))
    for a, b, _ in near_pairs:
        union.join(("q", a), ("q", b))
    roots = {}
    clusters = {}
    for q in questions:
        root = union.find(("q", q["question_id"]))
        roots.setdefault(root, f"c{len(roots) + 1:03d}")
        clusters[q["question_id"]] = roots[root]
    return clusters


def question_type(q):
    return (q.get("review") or {}).get("question_type") or suggest_type(q)


def split_report(questions, assignment, clusters, dev_documents):
    report = dict(
        questions={s: sum(1 for v in assignment.values() if v == s) for s in ("dev", "test")},
        clusters={
            s: len({clusters[q] for q, v in assignment.items() if v == s}) for s in ("dev", "test")
        },
    )
    by = defaultdict(lambda: Counter())
    for q in questions:
        split = assignment[q["question_id"]]
        by["subject"][(q.get("subject_ids") or ["?"])[0], split] += 1
        by["question_type"][question_type(q), split] += 1
        by["answerable"][str(bool(q.get("answerable"))), split] += 1
        by["category"][str(q.get("category")), split] += 1
    report.update(
        {
            name: {f"{key}|{split}": n for (key, split), n in sorted(counter.items())}
            for name, counter in by.items()
        }
    )
    test_docs = {
        d
        for q in questions
        if assignment[q["question_id"]] == "test"
        for d in evidence_documents(q)
    }
    split_of = defaultdict(set)
    for q in questions:
        for d in evidence_documents(q):
            split_of[d].add(assignment[q["question_id"]])
    report.update(
        test_documents_seen_in_old_dev=len(test_docs & dev_documents),
        documents_in_both_splits=sum(1 for s in split_of.values() if len(s) > 1),
        largest_cluster=max(Counter(clusters.values()).values()) if clusters else 0,
        multi_document_questions=sum(1 for q in questions if len(evidence_documents(q)) > 1),
    )
    return report


def split_questions(
    questions,
    dev_questions,
    strategy="document_disjoint",
    seed=0,
    test_fraction=0.65,
    threshold=NEAR_DUP_THRESHOLD,
):
    """Assign each reviewed question to dev or test without breaking a cluster.

    document_disjoint: clusters touching a document or a near-duplicate of the old dev
    sets go to dev, the rest to test (refusal clusters follow their subject's majority).
    stratified: per subject, clusters are shuffled with `seed` and filled into test until
    the target fraction; seen-document clusters are reported, not forced.
    """
    if strategy not in STRATEGIES:
        raise ValueError("Chien luoc chia khong hop le")
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction phai trong (0, 1)")
    internal = near_duplicates(questions, threshold=threshold)
    external = near_duplicates(questions, dev_questions, threshold=threshold)
    clusters = cluster_questions(questions, internal)
    dev_documents = {d for q in dev_questions for d in evidence_documents(q)}
    members = defaultdict(list)
    for q in questions:
        members[clusters[q["question_id"]]].append(q)
    seen = {
        c
        for c, qs in members.items()
        if any(set(evidence_documents(q)) & dev_documents for q in qs)
    } | {clusters[a] for a, _, _ in external}
    assignment = {}
    rng = random.Random(seed)
    if strategy == "document_disjoint":
        refusal = {c for c, qs in members.items() if not any(q.get("answerable") for q in qs)}
        for c, qs in members.items():
            if c not in refusal:
                for q in qs:
                    assignment[q["question_id"]] = "dev" if c in seen else "test"
        subject_votes = defaultdict(Counter)
        for q in questions:
            if q["question_id"] in assignment:
                subject_votes[tuple(q.get("subject_ids", []))][assignment[q["question_id"]]] += 1
        for c in sorted(refusal):
            qs = members[c]
            votes = subject_votes[tuple(qs[0].get("subject_ids", []))]
            split = "dev" if c in seen or votes["dev"] >= votes["test"] else "test"
            for q in qs:
                assignment[q["question_id"]] = split
    else:
        by_subject = defaultdict(list)
        for c, qs in sorted(members.items()):
            by_subject[(qs[0].get("subject_ids") or ["?"])[0]].append(c)
        for subject in sorted(by_subject):
            group = sorted(by_subject[subject])
            rng.shuffle(group)
            total = sum(len(members[c]) for c in group)
            in_test = 0
            for c in group:
                split = "test" if in_test < test_fraction * total else "dev"
                in_test += len(members[c]) if split == "test" else 0
                for q in members[c]:
                    assignment[q["question_id"]] = split
    report = split_report(questions, assignment, clusters, dev_documents)
    report.update(
        strategy=strategy,
        seed=seed,
        test_fraction_target=test_fraction if strategy == "stratified" else None,
        near_duplicate_threshold=threshold,
        near_duplicate_pairs_internal=len(internal),
        near_duplicate_pairs_with_old_dev=len(external),
        near_duplicates_with_old_dev_in_test=sum(
            1 for a, _, _ in external if assignment[a] == "test"
        ),
        seen_document_clusters=len(seen),
        seen_document_clusters_in_test=sum(
            1 for c in seen if any(assignment[q["question_id"]] == "test" for q in members[c])
        ),
    )
    return assignment, clusters, report


def write_split(
    reviewed_path,
    dev_paths,
    strategy,
    seed,
    test_fraction,
    dev_out,
    test_out,
    report_out,
    allow_inside_repo=False,
    allow_unreviewed=False,
):
    """Write v3-dev, v3-test (outside the repository) and an ID-only split report."""
    ensure_outside_repo(test_out, allow_inside_repo, "test split")
    data, _, digest = load_dataset(reviewed_path)
    if data.get("review_status") not in VALIDATED_STATUSES and not allow_unreviewed:
        raise HeldOutGuardError("Chi chia sau khi da duyet/kiem chung xong (review_status)")
    questions = [q for q in data["questions"] if q.get("review") or allow_unreviewed]
    if len(questions) != len(data["questions"]):
        raise HeldOutGuardError("Co cau chua co nhan duyet")
    dev_questions = [q for p in dev_paths for q in load_dataset(p)[0]["questions"]]
    assignment, clusters, report = split_questions(
        questions, dev_questions, strategy, seed, test_fraction
    )
    outputs = {}
    for split, path in (("dev", dev_out), ("test", test_out)):
        chosen = []
        for q in questions:
            if assignment[q["question_id"]] == split:
                chosen.append(dict(q, split=split, cluster=clusters[q["question_id"]]))
        body = {k: v for k, v in data.items() if k not in ("questions", "rejected")}
        body.update(
            version=f"{data.get('version')}-{split}",
            split_of=digest,
            split_strategy=strategy,
            split_seed=seed,
            questions=chosen,
        )
        write_new(path, dump_json(body))
        outputs[split] = dict(path=str(path), sha256=sha256_bytes(Path(path).read_bytes()))
    report.update(
        source_sha256=digest,
        review_status=data.get("review_status"),
        outputs=outputs,
        created_at=_now(),
    )
    report["assignment"] = {qid: [s, clusters[qid]] for qid, s in sorted(assignment.items())}
    write_new(report_out, dump_json(report))
    return report


def _now():
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- automated validation

# v1.1 (before any run on v3): bigram support added after dev fault injection (DEC-09).
AUDIT_VERSION = "auto-validation-v1.1"
SUPPORT_MIN = 0.2
SUPPORT_BIGRAM_MIN = 0.05
LEXICAL_COPY_MIN = 0.8
ANSWER_IN_QUESTION_MIN = 0.6
MIN_QUESTION_WORDS = 4
VALIDATED_STATUSES = ("human_reviewed", "automated_validated")
_DEICTIC = re.compile(
    r"^\s*(nó|này|đó|chúng|họ|cái đó|điều đó|it|this|that|they|these|those)\b", re.I
)
_STOP = set(
    "the and for are with that this from what which how why when who does into have has can "
    "not but its their they them was were been will would there here also than then such "
    "cua cac nhung mot nay cho trong voi duoc khong la va co de khi thi neu hay gi nao "
    "bang tren duoi theo nhu ve tai sao the nao lam gom bao nhieu".split()
)


def _words(text):
    return _fold(text or "").split()


def _content(text):
    return [w for w in _words(text) if len(w) >= 3 and w not in _STOP]


def _grams(words, n=5):
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def _toc_like(text):
    head = _fold(text[:80])
    if any(k in head for k in ("muc luc", "contents", "noi dung", "table of content")):
        return True
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return (
        len(lines) >= 5 and sum(bool(re.search(r"\d+\s*$", s)) for s in lines) / len(lines) >= 0.4
    )


class AuditContext:
    """Read-only view of the snapshot used by the checks (no API, no writes)."""

    def __init__(self, chunks, dev_questions=()):
        self.page_text = defaultdict(list)
        self.doc_subjects = defaultdict(set)
        self.sources = _source_paths(chunks)
        self.subject_text = defaultdict(list)
        for row in chunks:
            self.page_text[(row["version"], row["page"])].append(row["text"])
            self.doc_subjects[row["version"]].update(row["subject_ids"])
            for subject in row["subject_ids"]:
                self.subject_text[subject].append(row["text"])
        self.page_text = {k: "\n".join(v) for k, v in self.page_text.items()}
        self.page_fold = {k: " " + _fold(v) + " " for k, v in self.page_text.items()}
        self.subject_fold = {
            k: " " + _fold(" ".join(v)) + " " for k, v in self.subject_text.items()
        }
        self.source_ok = {}
        self.dev_questions = list(dev_questions)
        self.dev_documents = {d for q in self.dev_questions for d in evidence_documents(q)}

    def source_matches(self, sha):
        if sha not in self.source_ok:
            path = self.sources.get(sha)
            self.source_ok[sha] = bool(
                path and Path(path).is_file() and sha256_bytes(Path(path).read_bytes()) == sha
            )
        return self.source_ok[sha]


def audit_question(q, ctx):
    """Hard failures and soft flags of one question; codes only, never text."""
    hard, soft = [], []
    if validate_dataset(dict(questions=[q])):
        hard.append("A1_schema")
        return dict(hard=hard, soft=soft)
    question = q["question"]
    letters = [w for w in re.findall(r"[^\W\d_]+", question)]
    if len(letters) < MIN_QUESTION_WORDS:
        hard.append("A8_too_short")
    if _DEICTIC.search(question) and not q.get("history"):
        soft.append("deictic_reference")
    labels = [label for g in q.get("evidence_groups", []) for label in g]
    evidence = []
    for label in labels:
        key = (label["sha256"], label["page"])
        if label["sha256"] not in ctx.doc_subjects or not ctx.source_matches(label["sha256"]):
            hard.append("A2_source")
            continue
        if key not in ctx.page_text:
            hard.append("A3_page")
            continue
        evidence.append(ctx.page_text[key])
        contains = label.get("contains")
        phrases = contains if isinstance(contains, list) else [contains] if contains else []
        for phrase in phrases:
            if (
                " " + _fold(phrase) + " " not in ctx.page_fold[key]
                and _fold(phrase) not in ctx.page_fold[key]
            ):
                hard.append("A4_contains")
        if _toc_like(ctx.page_text[key]):
            soft.append("toc_like_evidence")
    scope = set(q.get("subject_ids", []))
    if q.get("answerable"):
        for group in q.get("evidence_groups", []):
            if not any(ctx.doc_subjects.get(label["sha256"], set()) & scope for label in group):
                hard.append("A5_scope")
        answer = q.get("reference_answer", "")
        content = set(_content(answer))
        if content and evidence:
            joined = "\n".join(evidence)
            # Lexical support is only meaningful within one language (v1.1, DEC-09).
            same = language_of(answer) == language_of(joined)
            if same:
                words = _words(joined)
                unigram = len(content & set(words)) / len(content)
                answer_pairs = set(zip(_words(answer), _words(answer)[1:]))
                bigram = (
                    len(answer_pairs & set(zip(words, words[1:]))) / len(answer_pairs)
                    if answer_pairs
                    else 1.0
                )
                if unigram < SUPPORT_MIN or bigram < SUPPORT_BIGRAM_MIN:
                    hard.append("A6_answer_support")
            else:
                soft.append("support_unchecked_crosslingual")
            q_words = _words(question)
            grams = _grams(q_words)
            if grams:
                page_grams = _grams(_words(joined))
                if len(grams & page_grams) / len(grams) >= LEXICAL_COPY_MIN:
                    soft.append("lexical_copy")
            if (
                len(content) >= 3
                and len(content & set(q_words)) / len(content) >= ANSWER_IN_QUESTION_MIN
            ):
                soft.append("answer_in_question")
    else:
        for term in q.get("absence_checked_terms", []) or []:
            folded = _fold(term)
            if folded and any(f" {folded} " in ctx.subject_fold.get(s, "") for s in scope):
                hard.append("A7_absence_term_found")
                break
    if set(evidence_documents(q)) & ctx.dev_documents:
        soft.append("seen_document")
    return dict(hard=sorted(set(hard)), soft=sorted(set(soft)))


def audit_dataset(dataset_path, db_path=None, dev_paths=()):
    """auto-validation-v1 over a dataset: decisions and codes per question ID only."""
    data, _, digest = load_dataset(dataset_path)
    snapshot_id, chunks = read_snapshot(db_path or Settings.from_env().database)
    dev_questions = [q for p in dev_paths for q in load_dataset(p)[0]["questions"]]
    ctx = AuditContext(chunks, dev_questions)
    internal = near_duplicates(data["questions"])
    external = near_duplicates(data["questions"], dev_questions) if dev_questions else []
    dup_internal = {a for a, _, _ in internal} | {b for _, b, _ in internal}
    dup_dev = {a for a, _, _ in external}
    items = {}
    for q in data["questions"]:
        result = audit_question(q, ctx)
        if q.get("question_id") in dup_internal:
            result["soft"].append("near_duplicate_internal")
        if q.get("question_id") in dup_dev:
            result["soft"].append("near_duplicate_dev")
        result["soft"] = sorted(set(result["soft"]))
        result["decision"] = "quarantine" if result["hard"] else "accept"
        result["question_type"] = suggest_type(q)
        result["primary_eligible"] = (
            result["decision"] == "accept" and "deictic_reference" not in result["soft"]
        )
        items[q.get("question_id")] = result
    counts = Counter(r["decision"] for r in items.values())
    return dict(
        audit_version=AUDIT_VERSION,
        dataset_sha256=digest,
        dataset_version=data.get("version"),
        snapshot_id=snapshot_id,
        dataset_snapshot_matches=data.get("snapshot_id") in (None, snapshot_id),
        created_at=_now(),
        questions=len(items),
        decisions=dict(counts),
        hard_failures=dict(Counter(c for r in items.values() for c in r["hard"])),
        soft_flags=dict(Counter(c for r in items.values() for c in r["soft"])),
        types_accepted=dict(
            Counter(r["question_type"] for r in items.values() if r["decision"] == "accept")
        ),
        near_duplicate_pairs_internal=len(internal),
        near_duplicate_pairs_dev=len(external),
        independent_llm_reviewer="not_performed: no provider permission or budget (DEC-03)",
        items=items,
    )


def auto_review(dataset_path, audit_path, out_path, allow_inside_repo=False):
    """Dataset of accepted questions labelled as automated validation (never as human)."""
    ensure_outside_repo(out_path, allow_inside_repo, "dataset da kiem chung")
    data, _, digest = load_dataset(dataset_path)
    audit = json.loads(Path(audit_path).read_text(encoding="utf-8"))
    if audit.get("dataset_sha256") != digest or audit.get("audit_version") != AUDIT_VERSION:
        raise ValueError("Bao cao kiem chung khong thuoc dataset nay hoac sai phien ban")
    kept, quarantined = [], []
    for q in data["questions"]:
        result = audit["items"][q["question_id"]]
        if result["decision"] != "accept":
            quarantined.append(dict(question_id=q["question_id"], codes=result["hard"]))
            continue
        item = {k: v for k, v in q.items() if k not in ("needs_human_review", "draft_status")}
        item["primary_eligible"] = result["primary_eligible"]
        item["review"] = dict(
            method=AUDIT_VERSION,
            human_reviewed=False,
            corpus_answerable="yes" if q.get("answerable") else "no",
            question_type=result["question_type"],
            reasoning="unknown",
            flags=result["soft"],
        )
        kept.append(item)
    out = {k: v for k, v in data.items() if k != "questions"}
    out.update(
        version=f"{data.get('version')}-autovalidated",
        review_status="automated_validated",
        source_dataset_sha256=digest,
        audit_version=AUDIT_VERSION,
        quarantined=quarantined,
        questions=kept,
    )
    write_new(out_path, dump_json(out))
    return dict(ok=True, out=str(out_path), kept=len(kept), quarantined=len(quarantined))


# ---------------------------------------------------------------- manifest


def manifest_entry(path, role):
    if role not in ROLES:
        raise ValueError("Vai tro khong hop le")
    data, raw, digest = load_dataset(path)
    return dict(
        sha256=digest,
        role=role,
        version=data.get("version"),
        question_ids=[q["question_id"] for q in data["questions"]],
        question_sha256=[evaluate.question_digest(q["question"]) for q in data["questions"]],
        snapshot_id=data.get("snapshot_id"),
    )


def _freeze_digest(manifest):
    body = {k: v for k, v in manifest.items() if k not in ("freeze_id", "frozen", "frozen_at")}
    return sha256_bytes(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def build_manifest(entries, snapshot_id, out_path, note=None):
    """entries: [(role, path)]. Unfrozen: protected roles cannot run until `freeze`."""
    datasets = [manifest_entry(path, role) for role, path in entries]
    for item in datasets:
        if item["snapshot_id"] not in (None, snapshot_id):
            raise ValueError("Dataset ghim snapshot khac manifest")
    manifest = dict(
        schema=evaluate.MANIFEST_SCHEMA,
        snapshot_id=snapshot_id,
        created_at=_now(),
        note=note,
        datasets=datasets,
        frozen=False,
    )
    manifest["freeze_id"] = "unfrozen-" + _freeze_digest(manifest)[:16]
    write_new(out_path, dump_json(manifest))
    evaluate.load_manifest(out_path)  # must be accepted by the guard
    return manifest


def freeze_manifest(manifest_path, out_path):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    evaluate.load_manifest(manifest_path)
    if manifest.get("frozen"):
        raise ValueError("Manifest da dong bang")
    manifest.update(frozen=True, frozen_at=_now())
    manifest["freeze_id"] = "freeze-" + _freeze_digest(manifest)[:16]
    write_new(out_path, dump_json(manifest))
    evaluate.load_manifest(out_path)
    return manifest["freeze_id"]


def verify_manifest(manifest_path, files, db_path=None):
    """Recompute hashes/IDs/question hashes; compare the snapshot when a DB is given."""
    manifest, manifest_sha = evaluate.load_manifest(manifest_path)
    checks = []
    by_sha = {d["sha256"]: d for d in manifest["datasets"]}
    seen = set()
    for role, path in files:
        data, _, digest = load_dataset(path)
        entry = by_sha.get(digest)
        problems = []
        if entry is None:
            problems.append("sha256 khong co trong manifest")
        else:
            seen.add(digest)
            if entry["role"] != role:
                problems.append("vai tro khac manifest")
            if entry["question_ids"] != [q["question_id"] for q in data["questions"]]:
                problems.append("question_ids khac manifest")
            hashes = entry.get("question_sha256") or []
            if hashes and hashes != [
                evaluate.question_digest(q["question"]) for q in data["questions"]
            ]:
                problems.append("question_sha256 khac manifest")
        if data.get("snapshot_id") not in (None, manifest["snapshot_id"]):
            problems.append("snapshot cua dataset khac manifest")
        checks.append(dict(role=role, sha256=digest, ok=not problems, problems=problems))
    unlisted = [d["sha256"] for d in manifest["datasets"] if d["sha256"] not in seen]
    snapshot_ok = None
    if db_path is not None:
        snapshot_ok = read_snapshot(db_path)[0] == manifest["snapshot_id"]
    ok = all(c["ok"] for c in checks) and snapshot_ok is not False
    return dict(
        ok=ok,
        manifest_sha256=manifest_sha,
        freeze_id=manifest["freeze_id"],
        frozen=bool(manifest.get("frozen", True)),
        snapshot_matches_db=snapshot_ok,
        checks=checks,
        manifest_datasets_not_checked=unlisted,
    )


# ---------------------------------------------------------------- research runtime


def research_db(source, dest, role="dev", allow_inside_repo=False):
    """Consistent copy of the application DB for research runs (the source is read-only).

    Snapshot artifacts stay where they are (immutable); query_runs of research runs go
    to the copy. A held-out copy must live outside the repository.
    """
    source, dest = Path(source).resolve(), Path(dest)
    if role not in ROLES:
        raise ValueError("Vai tro khong hop le")
    if role != "dev":
        ensure_outside_repo(dest, allow_inside_repo, "DB held-out")
    if evaluate._real(dest) == evaluate._real(source):
        raise ValueError("DB dich phai khac DB ung dung")
    if dest.exists():
        raise FileExistsError("DB dich da ton tai")
    before = sha256_bytes(source.read_bytes())
    dest.parent.mkdir(parents=True, exist_ok=True)
    reader = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
    writer = sqlite3.connect(dest)
    try:
        reader.backup(writer)
    finally:
        writer.close()
        reader.close()
    if sha256_bytes(source.read_bytes()) != before:
        raise IntegrityError("DB ung dung thay doi trong luc sao chep")
    snapshot_id, chunks = read_snapshot(dest)
    source_snapshot = read_snapshot(source)[0]
    if snapshot_id != source_snapshot:
        raise IntegrityError("Ban sao co snapshot khac DB ung dung")
    sidecar = dict(
        role=role,
        source_sha256=before,
        copy_sha256=sha256_bytes(dest.read_bytes()),
        snapshot_id=snapshot_id,
        chunks=len(chunks),
        created_at=_now(),
    )
    write_new(dest.with_name(dest.name + ".provenance.json"), dump_json(sidecar))
    return sidecar


def preflight(manifest, dataset, role, db, output, freeze_id=None, split="test"):
    """The exact Held-out Guard check of a research run, without running anything."""
    raw = Path(dataset).read_bytes()
    authorization = evaluate.research_guard(
        manifest, dataset, raw, split, role, db, output, freeze_id
    )
    return dict(authorization, questions=len(authorization.pop("question_ids")))


# ---------------------------------------------------------------- natural question set N

N_QUESTION_COLUMNS = (
    "writer_id",
    "written_at",
    "subject_id",
    "question",
    "question_language",
    "writer_expects",
    "writer_note",
)
N_ANNOTATION_COLUMNS = (
    "question_id",
    "corpus_answerable",
    "reference_answer",
    "required_facts",
    "evidence",
    "question_type",
    "searched_terms",
    "annotator_id",
    "second_checker_id",
    "annotation_note",
)


def n_template(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, columns in (
        ("n_questions.csv", N_QUESTION_COLUMNS),
        ("n_annotations.csv", N_ANNOTATION_COLUMNS),
    ):
        path = out / name
        with path.open("x", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerow(columns)
        paths[name] = str(path)
    return paths


def _read_csv(path, columns):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if rows and set(columns) - set(rows[0]):
        raise ValueError(f"{Path(path).name}: thieu cot {sorted(set(columns) - set(rows[0]))}")
    return rows


def parse_evidence(text, files):
    """'file.pdf:12[:contains] | other.pdf:3 / other.pdf:4' -> evidence_groups.

    '|' separates required groups, '/' separates acceptable alternatives. A document is
    named by its file name or a sha256 prefix of at least 8 characters.
    """
    groups = []
    for group_text in [g for g in (text or "").split("|") if g.strip()]:
        group = []
        for alternative in [a for a in group_text.split("/") if a.strip()]:
            parts = [p.strip() for p in alternative.split(":")]
            if len(parts) < 2 or not parts[1].isdigit():
                raise ValueError("bang chung phai co dang tep:trang[:cum tu]")
            name, page = parts[0], int(parts[1])
            matches = sorted(
                sha
                for sha, file in files.items()
                if file == name or (len(name) >= 8 and sha.startswith(name.lower()))
            )
            if len(matches) != 1:
                raise ValueError("khong xac dinh duy nhat tai lieu trong snapshot")
            label = dict(sha256=matches[0], page=page)
            if len(parts) > 2 and parts[2]:
                label["contains"] = ":".join(parts[2:])
            group.append(label)
        groups.append(group)
    return groups


def n_import(questions_csv, annotations_csv, out_path, db_path=None, allow_inside_repo=False):
    """Build the external_n dataset; problems are reported by row ID, never by text."""
    ensure_outside_repo(out_path, allow_inside_repo, "tap N")
    snapshot_id, chunks = read_snapshot(db_path or Settings.from_env().database)
    files = {row["version"]: row["file"] for row in chunks}
    pages = {(row["version"], row["page"]) for row in chunks}
    subjects = {s for row in chunks for s in row["subject_ids"]}
    questions = _read_csv(questions_csv, N_QUESTION_COLUMNS)
    annotations = {a["question_id"]: a for a in _read_csv(annotations_csv, N_ANNOTATION_COLUMNS)}
    out, problems = [], {}
    for index, row in enumerate(questions, 1):
        qid = f"N{index:03d}"
        note = annotations.get(qid)
        issues = []
        if not row["question"].strip():
            issues.append("cau hoi rong")
        if row["subject_id"] not in subjects:
            issues.append("subject_id khong co trong snapshot")
        if not row["writer_id"].strip():
            issues.append("thieu writer_id")
        if note is None:
            problems[qid] = issues + ["chua gan nhan"]
            continue
        answerable = note["corpus_answerable"]
        if answerable not in CORPUS_ANSWERABLE:
            issues.append("corpus_answerable khong hop le")
        if note["question_type"] not in QUESTION_TYPES:
            issues.append("question_type khong hop le")
        if not note["annotator_id"].strip():
            issues.append("thieu annotator_id")
        groups = []
        try:
            groups = parse_evidence(note["evidence"], files)
        except ValueError as error:
            issues.append(str(error))
        if answerable in ("yes", "partial"):
            if not groups:
                issues.append("cau co dap an can bang chung")
            if not note["reference_answer"].strip():
                issues.append("thieu dap an mau")
            if any((label["sha256"], label["page"]) not in pages for g in groups for label in g):
                issues.append("trang bang chung khong co trong snapshot")
        if answerable == "no":
            if not note["searched_terms"].strip():
                issues.append("cau khong co dap an can ghi tu khoa da tim")
            if not note["second_checker_id"].strip() or (
                note["second_checker_id"].strip() == note["annotator_id"].strip()
            ):
                issues.append("cau khong co dap an can nguoi thu hai xac nhan")
            if note["question_type"] != "unanswerable":
                issues.append("cau khong co dap an dung question_type=unanswerable")
        if issues:
            problems[qid] = issues
            continue
        out.append(
            dict(
                question_id=qid,
                split="test",
                family=qid,
                subject_ids=[row["subject_id"]],
                question=row["question"].strip(),
                answerable=answerable in ("yes", "partial"),
                reference_answer=note["reference_answer"].strip(),
                evidence_groups=groups if answerable in ("yes", "partial") else [],
                primary_eligible=answerable != "uncertain",
                review=dict(
                    corpus_answerable=answerable,
                    question_type=note["question_type"],
                    question_language=row["question_language"] or language_of(row["question"]),
                    required_facts=[
                        f.strip() for f in note["required_facts"].split(";") if f.strip()
                    ],
                    searched_terms=note["searched_terms"].strip() or None,
                    writer_id=row["writer_id"].strip(),
                    annotator_id=note["annotator_id"].strip(),
                    second_checker_id=note["second_checker_id"].strip() or None,
                ),
            )
        )
    if problems:
        return dict(ok=False, problems=problems, valid=len(out))
    body = dict(
        version=f"natural-n-{datetime.now():%Y%m%d}",
        independent=True,
        snapshot_id=snapshot_id,
        annotation="Cau hoi do nguoi viet khong nhin chunk; nhan gan sau. Chi dung lam test.",
        questions=out,
    )
    write_new(out_path, dump_json(body))
    return dict(ok=True, out=str(out_path), questions=len(out))


def search_corpus(query, subject_ids, k=8, db_path=None):
    """Local BM25 lookup for annotators (no API). Prints corpus text, not to be logged."""
    _, chunks = read_snapshot(db_path or Settings.from_env().database)
    scope = [r for r in chunks if not subject_ids or set(subject_ids) & set(r["subject_ids"])]
    return [
        dict(
            file=r["file"],
            sha256_prefix=r["version"][:12],
            page=r["page"],
            score=round(r["score"], 3),
            text=r["text"][:300],
        )
        for r in retrieval.search(query, scope, k)
    ]


# ---------------------------------------------------------------- CLI


def _entries(values):
    out = []
    for value in values or []:
        role, _, path = value.partition("=")
        if role not in ROLES or not path:
            raise ValueError("--entry phai co dang vai_tro=duong_dan")
        out.append((role, path))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    db_default = Settings.from_env().database

    p = sub.add_parser("validate", help="Kiem schema dataset (chi in ID/so dem)")
    p.add_argument("--dataset", type=Path, required=True)

    p = sub.add_parser("review-page", help="Tao trang HTML duyet chay offline")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--db", type=Path, default=db_default)
    p.add_argument("--no-images", action="store_true")
    p.add_argument("--allow-inside-repo", action="store_true")

    p = sub.add_parser("apply-review", help="Ap ket qua duyet thanh dataset da duyet")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--review", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--allow-inside-repo", action="store_true")

    p = sub.add_parser("audit", help="Kiem chung tu dong auto-validation-v1 (chi ID/ma)")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--db", type=Path, default=db_default)
    p.add_argument("--old-dev", type=Path, action="append", default=[])
    p.add_argument("--out", type=Path)

    p = sub.add_parser("auto-review", help="Tao dataset da kiem chung tu dong (khong phai nguoi)")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--audit", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--allow-inside-repo", action="store_true")

    p = sub.add_parser("near-dup", help="Cap cau gan trung (chi ID va diem)")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--against", type=Path, action="append", default=[])
    p.add_argument("--threshold", type=float, default=NEAR_DUP_THRESHOLD)

    p = sub.add_parser("split", help="Chia dev/test theo cum (sau khi duyet xong)")
    p.add_argument("--reviewed", type=Path, required=True)
    p.add_argument("--old-dev", type=Path, action="append", default=[])
    p.add_argument("--strategy", choices=STRATEGIES, default="document_disjoint")
    p.add_argument("--seed", type=int, default=20261130)
    p.add_argument("--test-fraction", type=float, default=0.65)
    p.add_argument("--dev-out", type=Path, required=True)
    p.add_argument("--test-out", type=Path, required=True)
    p.add_argument("--report-out", type=Path, required=True)
    p.add_argument("--allow-inside-repo", action="store_true")

    p = sub.add_parser("manifest", help="Tao manifest (chua dong bang)")
    p.add_argument("--entry", action="append", required=True, help="vai_tro=duong_dan")
    p.add_argument("--db", type=Path, default=db_default)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--note")

    p = sub.add_parser("freeze", help="Dong bang manifest sau khi chu du an duyet")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("verify-manifest", help="Kiem hash/ID/snapshot")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--entry", action="append", default=[])
    p.add_argument("--db", type=Path)

    p = sub.add_parser("research-db", help="Sao chep DB cho thuc nghiem")
    p.add_argument("--source", type=Path, default=db_default)
    p.add_argument("--dest", type=Path, required=True)
    p.add_argument("--role", choices=ROLES, default="dev")

    p = sub.add_parser("preflight", help="Kiem Held-out Guard truoc khi chay")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--role", choices=ROLES, required=True)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--freeze-id")
    p.add_argument("--split", default="test")

    p = sub.add_parser("n-template", help="Tao mau CSV cho tap cau hoi tu nhien N")
    p.add_argument("--out-dir", type=Path, required=True)

    p = sub.add_parser("n-import", help="Chuyen CSV tap N thanh dataset")
    p.add_argument("--questions", type=Path, required=True)
    p.add_argument("--annotations", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--db", type=Path, default=db_default)

    p = sub.add_parser("search", help="Tim BM25 cuc bo de gan bang chung (in noi dung hoc lieu)")
    p.add_argument("query")
    p.add_argument("--subject", action="append", default=[])
    p.add_argument("-k", type=int, default=8)
    p.add_argument("--db", type=Path, default=db_default)

    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            data, _, digest = load_dataset(args.dataset)
            problems = validate_dataset(data)
            result = dict(
                ok=not problems,
                sha256=digest,
                questions=len(data["questions"]),
                answerable=sum(bool(q.get("answerable")) for q in data["questions"]),
                splits=dict(Counter(q.get("split") for q in data["questions"])),
                suggested_types=dict(Counter(suggest_type(q) for q in data["questions"])),
                problems=[f"{qid}: {problem}" for qid, problem in problems],
            )
        elif args.command == "review-page":
            result = build_review_page(
                args.dataset,
                args.out,
                args.db,
                images=not args.no_images,
                allow_inside_repo=args.allow_inside_repo,
            )
        elif args.command == "apply-review":
            result = apply_review(args.dataset, args.review, args.out, args.allow_inside_repo)
        elif args.command == "audit":
            report = audit_dataset(args.dataset, args.db, args.old_dev)
            if args.out:
                write_new(args.out, dump_json(report))
            result = {k: v for k, v in report.items() if k != "items"}
            result["quarantined_ids"] = sorted(
                k for k, v in report["items"].items() if v["decision"] != "accept"
            )
        elif args.command == "auto-review":
            result = auto_review(args.dataset, args.audit, args.out, args.allow_inside_repo)
        elif args.command == "near-dup":
            data = load_dataset(args.dataset)[0]["questions"]
            others = [q for path in args.against for q in load_dataset(path)[0]["questions"]]
            result = dict(
                threshold=args.threshold,
                internal=near_duplicates(data, threshold=args.threshold),
                against=near_duplicates(data, others, threshold=args.threshold) if others else [],
            )
        elif args.command == "split":
            report = write_split(
                args.reviewed,
                args.old_dev,
                args.strategy,
                args.seed,
                args.test_fraction,
                args.dev_out,
                args.test_out,
                args.report_out,
                args.allow_inside_repo,
            )
            result = {k: v for k, v in report.items() if k != "assignment"}
        elif args.command == "manifest":
            manifest = build_manifest(
                _entries(args.entry), read_snapshot(args.db)[0], args.out, args.note
            )
            result = dict(
                out=str(args.out),
                freeze_id=manifest["freeze_id"],
                datasets=[
                    (d["role"], d["sha256"], len(d["question_ids"])) for d in manifest["datasets"]
                ],
            )
        elif args.command == "freeze":
            result = dict(out=str(args.out), freeze_id=freeze_manifest(args.manifest, args.out))
        elif args.command == "verify-manifest":
            result = verify_manifest(args.manifest, _entries(args.entry), args.db)
        elif args.command == "research-db":
            result = research_db(args.source, args.dest, args.role)
        elif args.command == "preflight":
            result = preflight(
                args.manifest,
                args.dataset,
                args.role,
                args.db,
                args.output,
                args.freeze_id,
                args.split,
            )
        elif args.command == "n-template":
            result = n_template(args.out_dir)
        elif args.command == "n-import":
            result = n_import(args.questions, args.annotations, args.out, args.db)
        else:
            result = search_corpus(args.query, args.subject, args.k, args.db)
    except (HeldOutGuardError, ValueError, OSError) as error:
        parser.error(str(error))
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


# ---------------------------------------------------------------- review page template

REVIEW_HTML = """<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Duyệt bộ câu hỏi</title>
<style>
:root{--bg:#f5f6fb;--card:#fff;--ink:#1d2433;--muted:#667085;--line:#d9dde8;--ok:#2e7d32;
--edit:#b26a00;--drop:#c62828;--accent:#4c51bf}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 "Segoe UI",Arial,sans-serif;background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:5;display:flex;gap:10px;align-items:center;padding:10px 16px;
background:var(--card);border-bottom:1px solid var(--line);flex-wrap:wrap}
header h1{font-size:17px;margin:0 8px 0 0}header input{padding:5px 8px;border:1px solid var(--line);border-radius:6px}
.progress{flex:1;min-width:160px}.bar{height:8px;background:#e8eaf3;border-radius:4px;overflow:hidden}
.bar span{display:block;height:100%;background:var(--accent)}
button{font:inherit;padding:6px 12px;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer}
button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
button.accept{background:var(--ok);color:#fff;border-color:var(--ok)}button.reject{background:var(--drop);color:#fff;border-color:var(--drop)}
.layout{display:grid;grid-template-columns:200px 1fr;gap:12px;padding:12px 16px}
aside select{width:100%;margin-bottom:8px;padding:5px}.qlist{display:flex;flex-direction:column;gap:3px;max-height:80vh;overflow:auto}
.qlist button{text-align:left;padding:4px 8px;display:flex;gap:6px;align-items:center}.qlist button.active{outline:2px solid var(--accent)}
.dot{width:9px;height:9px;border-radius:50%;background:#c7ccd8;flex:none}.dot.accept{background:var(--ok)}
.dot.edit{background:var(--edit)}.dot.reject{background:var(--drop)}.dot.problem{background:#7e57c2}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
.split{display:grid;grid-template-columns:minmax(320px,1fr) minmax(320px,1fr);gap:16px}
label{display:block;font-weight:600;margin:10px 0 3px}textarea,select.f,input.f{width:100%;font:inherit;padding:6px;border:1px solid var(--line);border-radius:6px}
textarea.changed{border-color:var(--edit);background:#fff8ec}.chip{display:inline-block;padding:1px 8px;margin:0 4px 4px 0;border-radius:10px;background:#eef0f8;font-size:13px}
.chip.no{background:#fdecea}.grid{display:grid;grid-template-columns:1fr 1fr;gap:4px 12px}
.group{border:1px solid var(--line);border-radius:8px;padding:8px;margin-bottom:10px}.group h4{margin:0 0 6px;font-size:14px}
.page img{max-width:100%;border:1px solid var(--line);cursor:zoom-in}.snip{background:#fff3b0;padding:0 3px;margin-right:4px}
details.text pre{white-space:pre-wrap;font:13px/1.4 Consolas,monospace;background:#f7f7fa;padding:6px;max-height:240px;overflow:auto}
.problems{color:#7e57c2;margin-top:8px}.warn{color:var(--edit)}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.help{background:#fff;border:1px solid var(--line);border-radius:8px;padding:6px 12px;margin-bottom:10px}
.overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,.75);align-items:center;justify-content:center;z-index:9}
.overlay img{max-width:95vw;max-height:95vh}.toast{position:fixed;bottom:16px;right:16px;background:#222;color:#fff;padding:8px 14px;border-radius:8px;opacity:0;transition:opacity .3s}
kbd{font-size:11px;border:1px solid #bbb;border-radius:3px;padding:0 4px;margin-left:6px}
@media (max-width:900px){.layout{grid-template-columns:1fr}.split{grid-template-columns:1fr}}
</style>
</head>
<body>
<header>
  <h1>Duyệt bộ câu hỏi</h1>
  <input id="reviewer" placeholder="Tên người duyệt">
  <div class="progress"><div class="bar"><span id="bar"></span></div><small id="progressText"></small></div>
  <button id="importBtn">Mở kết quả đã xuất</button>
  <button id="exportBtn" class="primary">Xuất kết quả</button>
  <input type="file" id="importFile" accept="application/json" hidden>
</header>
<div class="layout">
  <aside>
    <select id="filter">
      <option value="all">Tất cả câu</option><option value="todo">Chưa duyệt</option>
      <option value="problem">Cần bổ sung nhãn</option><option value="done">Đã duyệt xong</option>
      <option value="reject">Đã loại</option><option value="no">Câu không có đáp án</option>
    </select>
    <div class="qlist" id="qlist"></div>
  </aside>
  <main>
    <details class="help" id="help" open><summary><b>Cách duyệt</b></summary>
      <ol>
        <li>Đọc câu hỏi: nếu có thể hiểu theo hai cách thì chọn <b>Mơ hồ</b>, rồi sửa câu hỏi hoặc loại câu.</li>
        <li>Xem ảnh trang PDF của từng nhóm bằng chứng. Đáp án mẫu phải đúng với trang. Nếu thiếu trang, chọn "Thiếu" hoặc "Sai trang" và ghi số trang đúng.</li>
        <li>Câu không có đáp án: xem các trang gợi ý do tìm kiếm từ khóa cục bộ trả về, tự tìm thêm trong PDF, ghi các từ khóa đã tìm rồi đánh dấu xác nhận.</li>
        <li>Xác nhận loại câu và ngôn ngữ. Các giá trị điền sẵn chỉ là gợi ý tự động, hãy sửa nếu sai.</li>
        <li><b>Đạt</b> (phím 1) hoặc <b>Loại</b> (phím 3, cần ghi lý do). Nếu đã sửa chữ, hệ thống tự ghi là "Sửa". Cuối buổi bấm <b>Xuất kết quả</b>.</li>
      </ol>
      Kết quả lưu trong trình duyệt và trong file xuất ra. Trang này không gọi mạng hay dịch vụ AI.
    </details>
    <div class="card" id="card"></div>
  </main>
</div>
<div class="overlay" id="overlay"><img id="overlayImg" alt=""></div>
<div class="toast" id="toast"></div>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
__SCRIPT__
</script>
</body>
</html>
"""

REVIEW_JS = r"""
"use strict";
const OPTIONS = {
  clarity: [["clear", "Rõ ràng"], ["ambiguous", "Mơ hồ"]],
  corpus_answerable: [["yes", "Có đáp án trong kho"], ["partial", "Chỉ một phần"], ["no", "Không có trong kho"], ["uncertain", "Không chắc"]],
  evidence_status: [["complete", "Đủ"], ["incomplete", "Thiếu"], ["wrong_page", "Sai trang"], ["not_applicable", "Không áp dụng"]],
  question_type: [["single_fact", "Một ý, một đoạn"], ["single_passage_multi_fact", "Nhiều ý, một đoạn"], ["multi_passage", "Nhiều đoạn"], ["reasoning_multi_hop", "Suy luận nhiều bước"], ["unanswerable", "Không có đáp án"]],
  language: [["vi", "Tiếng Việt"], ["en", "Tiếng Anh"], ["mixed", "Trộn"]],
};

function defaultRecord(it) {
  return {
    decision: "", question: it.question, reference_answer: it.reference_answer,
    clarity: "clear", corpus_answerable: it.answerable ? "yes" : "no",
    evidence_status: it.answerable ? "complete" : "not_applicable",
    question_type: it.suggest.question_type, question_language: it.suggest.question_language,
    evidence_language: it.suggest.evidence_language, required_facts: "", page_fix: "",
    absence_confirmed: false, searched_terms: (it.absence_checked_terms || []).join(", "), note: "",
  };
}

function pageFix(r) {
  const text = (r.page_fix || "").trim();
  if (!text) return [];
  const parts = text.split(/[,\s]+/).filter(Boolean);
  if (!parts.every((p) => /^\d+$/.test(p) && Number(p) >= 1)) return null;
  return parts.map(Number);
}

// Same rules as benchmark.record_problems (Python); kept in step by tests.
function problems(it, r) {
  const out = [];
  if (!["accept", "edit", "reject"].includes(r.decision)) return ["chua co quyet dinh"];
  if (r.decision === "reject") return (r.note || "").trim() ? [] : ["loai can ghi ly do"];
  const allowed = {clarity: ["clear", "ambiguous"], corpus_answerable: ["yes", "no", "partial", "uncertain"],
    evidence_status: ["complete", "incomplete", "wrong_page", "not_applicable"],
    question_type: ["single_fact", "single_passage_multi_fact", "multi_passage", "reasoning_multi_hop", "unanswerable"],
    question_language: ["vi", "en", "mixed"], evidence_language: ["vi", "en", "mixed"]};
  for (const [key, values] of Object.entries(allowed)) if (!values.includes(r[key])) out.push("thieu nhan " + key);
  if (!(r.question || "").trim()) out.push("cau hoi rong");
  const answerable = ["yes", "partial"].includes(r.corpus_answerable);
  if (answerable && !(r.reference_answer || "").trim()) out.push("dap an mau rong");
  if (r.clarity === "ambiguous" && r.decision === "accept") out.push("cau mo ho phai sua hoac loai");
  if ((r.corpus_answerable === "no") !== (r.question_type === "unanswerable")) out.push("corpus_answerable=no di cung question_type=unanswerable");
  if (r.corpus_answerable === "no") {
    if (!r.absence_confirmed || !(r.searched_terms || "").trim()) out.push("cau khong co dap an can xac nhan da tim va ghi tu khoa");
    if (r.evidence_status !== "not_applicable") out.push("cau khong co dap an dung evidence_status=not_applicable");
  } else if (r.evidence_status === "not_applicable") out.push("cau co dap an can danh gia bang chung");
  const fix = pageFix(r);
  if (["incomplete", "wrong_page"].includes(r.evidence_status) && !(fix && fix.length)) out.push("bang chung thieu/sai trang: ghi trang dung hoac loai");
  if (fix === null) out.push("trang dung phai la so nguyen, phan cach bang dau phay");
  if (answerable && !it.groups.length && !(fix && fix.length)) out.push("cau co dap an nhung khong co trang bang chung");
  return out;
}

function normalize(it, r) {
  const changed = r.question.trim() !== it.question.trim() || (r.reference_answer || "").trim() !== (it.reference_answer || "").trim();
  if (r.decision === "accept" && changed) r.decision = "edit";
  return r;
}

function fromLegacy(payload, items) {
  if (!payload || payload.kind !== "test_v3_human_review") throw new Error("not legacy");
  const map = {ok: "accept", edit: "edit", drop: "reject"}, out = {};
  const byId = Object.fromEntries(items.map((it) => [it.id, it]));
  for (const [id, old] of Object.entries(payload.decisions || {})) {
    if (!byId[id] || !map[old.decision]) continue;
    out[id] = Object.assign(defaultRecord(byId[id]), {decision: map[old.decision], question: old.question || byId[id].question,
      reference_answer: old.reference_answer || byId[id].reference_answer, note: old.note || "", migrated_from: "test_v3_human_review", at: old.at});
  }
  return out;
}

function init() {
  const DATA = JSON.parse(document.getElementById("payload").textContent);
  const META = DATA.meta, ITEMS = DATA.items, IMAGES = DATA.images;
  const KEY = "benchmark_review:" + META.dataset_sha256;
  const $ = (id) => document.getElementById(id);
  let state = {};
  try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
  if (!Object.keys(state).length) {
    // Decisions made with the earlier review page are carried over; labels still needed.
    try {
      const legacy = JSON.parse(localStorage.getItem(META.legacy_key) || "null");
      if (legacy) state = fromLegacy({kind: "test_v3_human_review", decisions: legacy}, ITEMS);
    } catch (e) {}
  }
  let filter = "all", current = 0;
  try { $("reviewer").value = localStorage.getItem("benchmark_reviewer") || ""; } catch (e) {}
  $("reviewer").oninput = () => { try { localStorage.setItem("benchmark_reviewer", $("reviewer").value); } catch (e) {} };

  function el(tag, attrs = {}, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") node.className = v; else if (k === "text") node.textContent = v; else node.setAttribute(k, v);
    }
    for (const kid of kids) if (kid) node.append(kid);
    return node;
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
  function toast(text) { const t = $("toast"); t.textContent = text; t.style.opacity = 1; clearTimeout(t._h); t._h = setTimeout(() => t.style.opacity = 0, 1800); }
  function status(it) {
    const r = state[it.id];
    if (!r || !r.decision) return "todo";
    if (problems(it, r).length) return "problem";
    return r.decision;
  }
  function visible() {
    return ITEMS.map((_, i) => i).filter((i) => {
      const it = ITEMS[i], s = status(it);
      if (filter === "todo") return s === "todo";
      if (filter === "problem") return s === "problem";
      if (filter === "done") return ["accept", "edit"].includes(s);
      if (filter === "reject") return s === "reject";
      if (filter === "no") return !it.answerable;
      return true;
    });
  }
  function renderProgress() {
    const counts = {todo: 0, problem: 0, accept: 0, edit: 0, reject: 0};
    for (const it of ITEMS) counts[status(it)]++;
    const done = ITEMS.length - counts.todo - counts.problem;
    $("bar").style.width = (100 * done / ITEMS.length) + "%";
    $("progressText").textContent = `Xong ${done}/${ITEMS.length} · đạt ${counts.accept} · sửa ${counts.edit} · loại ${counts.reject} · cần bổ sung ${counts.problem}`;
  }
  function renderList() {
    const list = $("qlist"); list.replaceChildren();
    for (const i of visible()) {
      const it = ITEMS[i];
      const b = el("button", {class: i === current ? "active" : ""}, el("span", {class: "dot " + status(it)}), el("span", {text: it.id}));
      b.onclick = () => { current = i; render(); };
      list.append(b);
    }
  }
  function pageBlock(p, extra) {
    const box = el("div", {class: "page"});
    if (IMAGES[p.key]) {
      const img = el("img", {src: "data:image/jpeg;base64," + IMAGES[p.key], alt: "Trang " + p.page, loading: "lazy"});
      img.onclick = () => { $("overlayImg").src = img.src; $("overlay").style.display = "flex"; };
      box.append(img);
    }
    box.append(el("div", {}, p.pdf ? el("a", {href: p.pdf, target: "_blank", rel: "noopener", text: `${p.file} · trang ${p.page}`}) : el("span", {text: `${p.file} · trang ${p.page}`}), extra || null));
    if (p.contains) box.append(el("div", {}, el("span", {class: "snip", text: p.contains})));
    if (p.text) box.append(el("details", {class: "text"}, el("summary", {text: "Chữ trích từ trang"}), el("pre", {text: p.text})));
    return box;
  }
  function select(name, options, value) {
    const s = el("select", {class: "f", id: name});
    for (const [v, label] of options) { const o = el("option", {value: v, text: label}); if (v === value) o.selected = true; s.append(o); }
    return s;
  }
  function read(it) {
    const prev = state[it.id] || defaultRecord(it);
    const r = Object.assign({}, prev);
    for (const k of ["question", "reference_answer", "note", "required_facts", "page_fix", "searched_terms"]) if ($(k)) r[k] = $(k).value;
    for (const k of ["clarity", "corpus_answerable", "evidence_status", "question_type", "question_language", "evidence_language"]) if ($(k)) r[k] = $(k).value;
    if ($("absence_confirmed")) r.absence_confirmed = $("absence_confirmed").checked;
    return r;
  }
  function decide(decision) {
    const it = ITEMS[current];
    const r = normalize(it, Object.assign(read(it), {decision, at: new Date().toISOString()}));
    state[it.id] = r; save();
    const issues = problems(it, r);
    if (issues.length) { render(); toast("Đã lưu, còn thiếu: " + issues[0]); return; }
    toast(decision === "reject" ? "Đã loại" : r.decision === "edit" ? "Đã lưu bản sửa" : "Đạt");
    const order = visible(), pos = order.indexOf(current);
    const next = order.slice(pos + 1).find((i) => status(ITEMS[i]) === "todo") ?? order[pos + 1];
    if (next !== undefined) current = next;
    render();
  }
  function move(step) {
    const order = visible(); if (!order.length) return;
    const pos = Math.max(0, order.indexOf(current));
    current = order[Math.min(order.length - 1, Math.max(0, pos + step))]; render();
  }
  function render() {
    renderProgress(); renderList();
    const it = ITEMS[current], r = state[it.id] || defaultRecord(it);
    const card = $("card"); card.replaceChildren();
    const meta = el("div", {},
      el("span", {class: "chip", text: it.id}), ...it.subject_ids.map((s) => el("span", {class: "chip", text: s})),
      it.category ? el("span", {class: "chip", text: it.category}) : null,
      it.answerable ? null : el("span", {class: "chip no", text: "Bản nháp ghi: không có trong tài liệu"}));
    const q = el("textarea", {id: "question", rows: "2"}); q.value = r.question;
    const a = el("textarea", {id: "reference_answer", rows: "5"}); a.value = r.reference_answer;
    for (const [box, original] of [[q, it.question], [a, it.reference_answer]]) {
      const mark = () => box.classList.toggle("changed", box.value.trim() !== (original || "").trim());
      box.oninput = mark; mark();
    }
    const left = el("div", {}, meta, el("label", {text: "Câu hỏi"}), q, el("label", {text: "Đáp án mẫu"}), a);
    const grid = el("div", {class: "grid"},
      el("div", {}, el("label", {text: "Độ rõ ràng"}), select("clarity", OPTIONS.clarity, r.clarity)),
      el("div", {}, el("label", {text: "Kho có trả lời được không"}), select("corpus_answerable", OPTIONS.corpus_answerable, r.corpus_answerable)),
      el("div", {}, el("label", {text: "Bằng chứng"}), select("evidence_status", OPTIONS.evidence_status, r.evidence_status)),
      el("div", {}, el("label", {text: "Loại câu (gợi ý: " + it.suggest.question_type + ")"}), select("question_type", OPTIONS.question_type, r.question_type)),
      el("div", {}, el("label", {text: "Ngôn ngữ câu hỏi"}), select("question_language", OPTIONS.language, r.question_language)),
      el("div", {}, el("label", {text: "Ngôn ngữ bằng chứng"}), select("evidence_language", OPTIONS.language, r.evidence_language)));
    left.append(grid);
    const fix = el("input", {class: "f", id: "page_fix", placeholder: "Ví dụ: 12, 14 (chỉ khi thiếu hoặc sai trang)"}); fix.value = r.page_fix || "";
    const facts = el("textarea", {id: "required_facts", rows: "3", placeholder: "Mỗi ý bắt buộc một dòng (không bắt buộc)"}); facts.value = r.required_facts || "";
    const note = el("textarea", {id: "note", rows: "2", placeholder: "Ghi chú; bắt buộc khi loại"}); note.value = r.note || "";
    left.append(el("label", {text: "Trang đúng (nếu cần sửa)"}), fix, el("label", {text: "Các ý bắt buộc phải có trong câu trả lời"}), facts);
    const right = el("div", {});
    if (it.groups.length) {
      it.groups.forEach((group, n) => {
        const box = el("div", {class: "group"}, el("h4", {text: `Nhóm bằng chứng ${n + 1}` + (group.length > 1 ? " (một trong các trang)" : "")}));
        for (const p of group) box.append(pageBlock(p));
        right.append(box);
      });
    } else {
      right.append(el("div", {class: "group"}, el("h4", {text: "Không có trang bằng chứng trong bản nháp"})));
    }
    if (!it.answerable || r.corpus_answerable === "no") {
      const confirm = el("input", {type: "checkbox", id: "absence_confirmed"}); confirm.checked = !!r.absence_confirmed;
      const terms = el("input", {class: "f", id: "searched_terms", placeholder: "Các từ khóa đã tìm, phân cách bằng dấu phẩy"}); terms.value = r.searched_terms || "";
      const box = el("div", {class: "group"}, el("h4", {text: "Xác minh không có đáp án"}),
        el("div", {text: "Các trang gần nhất theo tìm kiếm từ khóa (BM25, chạy cục bộ). Mở PDF và tự tìm thêm bằng Ctrl+F."}));
      for (const h of it.hints) box.append(pageBlock(h, el("small", {text: ` · điểm ${h.score}`})));
      box.append(el("label", {text: "Từ khóa đã tìm"}), terms, el("label", {}, confirm, document.createTextNode(" Tôi đã tìm và không thấy đáp án trong kho")));
      right.append(box);
    }
    left.append(el("label", {text: "Ghi chú"}), note);
    const issues = state[it.id] ? problems(it, r) : [];
    if (issues.length) left.append(el("div", {class: "problems", text: "Cần bổ sung: " + issues.join("; ")}));
    const accept = el("button", {class: "accept"}, "Đạt", el("kbd", {text: "1"})); accept.onclick = () => decide("accept");
    const reject = el("button", {class: "reject"}, "Loại", el("kbd", {text: "3"})); reject.onclick = () => decide("reject");
    const reset = el("button", {text: "Về bản nháp gốc"}); reset.onclick = () => { delete state[it.id]; save(); render(); };
    const prev = el("button", {}, "← Trước"); prev.onclick = () => move(-1);
    const next = el("button", {}, "Sau →"); next.onclick = () => move(1);
    left.append(el("div", {class: "actions"}, accept, reject, state[it.id] ? reset : null, prev, next));
    card.append(el("div", {class: "split"}, left, right));
  }
  $("filter").onchange = (e) => { filter = e.target.value; const order = visible(); if (order.length && !order.includes(current)) current = order[0]; render(); };
  $("overlay").onclick = () => $("overlay").style.display = "none";
  $("exportBtn").onclick = () => {
    const payload = {kind: META.kind, schema: META.schema, dataset_sha256: META.dataset_sha256, dataset_version: META.dataset_version,
      snapshot_id: META.snapshot_id, reviewer: $("reviewer").value.trim(), exported_at: new Date().toISOString(),
      total: ITEMS.length, reviewed: Object.keys(state).length, decisions: state};
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 1)], {type: "application/json"}));
    const link = el("a", {href: url, download: "ket_qua_duyet_" + META.dataset_sha256.slice(0, 8) + ".json"});
    document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast("Đã xuất kết quả");
  };
  $("importBtn").onclick = () => $("importFile").click();
  $("importFile").onchange = async (e) => {
    try {
      const payload = JSON.parse(await e.target.files[0].text());
      if (payload.kind === META.kind && payload.dataset_sha256 === META.dataset_sha256) state = payload.decisions || {};
      else if (payload.kind === "test_v3_human_review") state = Object.assign(fromLegacy(payload, ITEMS), state);
      else throw new Error();
      save(); render(); toast("Đã mở kết quả");
    } catch (err) { toast("File không đúng định dạng hoặc thuộc bộ câu hỏi khác"); }
  };
  document.addEventListener("keydown", (e) => {
    if (["TEXTAREA", "INPUT", "SELECT"].includes(document.activeElement.tagName)) return;
    if (e.key === "1") decide("accept"); else if (e.key === "3") decide("reject");
    else if (e.key === "ArrowRight") move(1); else if (e.key === "ArrowLeft") move(-1);
    else if (e.key === "Escape") $("overlay").style.display = "none";
  });
  const firstTodo = ITEMS.findIndex((it) => status(it) === "todo");
  current = firstTodo >= 0 ? firstTodo : 0;
  if (Object.keys(state).length) $("help").open = false;
  render();
}

if (typeof document !== "undefined") init();
if (typeof module !== "undefined") module.exports = {defaultRecord, problems, normalize, fromLegacy, pageFix};
"""


if __name__ == "__main__":
    main()
