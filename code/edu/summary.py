"""Document-scoped summaries: walk every chunk of a page range in order, in bounded batches.

Not QA top-k: coverage is the pages that had text, and pages without usable text are listed.
Every point keeps global citations (chunk_id, page). Results are cached by a key over the
exact version, pages, snapshot and generator, and a cached summary is only returned while
its source version is still active.
"""

from collections import Counter
import hashlib
import json
import re
import uuid

from edu import generation, library
from edu import quiz_checks as checks
from edu.quiz import missing_pages
from edu.text import boilerplate, clean_line, shape, usable

SCHEMA_VERSION = "summary-v1"
PROMPT_VERSION = "summary-live-v1"
BATCH_CHARS = 6000  # ~3k tokens of source per request
MAX_PAGES = 60
OFFLINE = dict(
    kind="offline_extractive",
    version="extractive-v2",
    model=None,
    label="Offline – không dùng AI (trích câu tiêu biểu từng trang)",
)
LIVE_SYSTEM = (
    "Bạn tóm tắt bài giảng cho sinh viên bằng tiếng Việt. "
    + generation.DATA_RULE
    + ' Các đoạn có mã [E#]. Trả JSON {"points":[{"text":str,"evidence":["E1"]}]}: '
    "3–8 ý chính theo thứ tự tài liệu, mỗi ý ≤ 2 câu và PHẢI dẫn ít nhất một mã [E#] chứa ý đó. "
    "Không thêm kiến thức ngoài tài liệu."
)


def batches(chunks):
    batch, size = [], 0
    for row in chunks:
        if batch and size + len(row["text"]) > BATCH_CHARS:
            yield batch
            batch, size = [], 0
        batch.append(row)
        size += len(row["text"])
    if batch:
        yield batch


def _sentences(text):
    parts = re.split(r"(?<=[.!?;])\s+|\n+|\s*[•▪●]\s*", text)
    return [line for line in map(clean_line, parts) if 30 <= len(line) <= 300]


def offline_points(batch, weights, repeated=frozenset()):
    """Per page, the sentence with the highest document-level term weight (no headers)."""
    best = {}
    for row in batch:
        for sentence in _sentences(row["text"]):
            tokens = checks.content_tokens(sentence)
            if (
                len(tokens) < 4
                or shape(sentence) in repeated
                or not usable(sentence)  # headings, citations, copyright, fragments
                or re.search(r"https?://|www\.|^(source|nguồn)\b", sentence, re.I)
            ):
                continue
            score = sum(weights[t] for t in set(tokens)) / len(set(tokens)) ** 0.5
            if row["page"] not in best or score > best[row["page"]][0]:
                best[row["page"]] = (score, sentence, row)
    return [
        dict(text=sentence, citations=[dict(chunk_id=row["chunk_id"], page=row["page"])])
        for _, (score, sentence, row) in sorted(best.items())
    ]


def live_points(store, settings, batch, client=None):
    labels = {f"E{n}": row for n, row in enumerate(batch, 1)}
    user = "\n".join(f"[{label}] {generation.tag(row)}" for label, row in labels.items())
    payload, _ = generation.live_json(store, settings, LIVE_SYSTEM, user, 900, client)
    points = []
    for point in payload.get("points", []) if isinstance(payload, dict) else []:
        cited = [labels[e] for e in point.get("evidence", []) if e in labels]
        text = str(point.get("text", "")).strip()
        if text and cited:  # a point without a valid citation is dropped, never shown
            points.append(
                dict(
                    text=text,
                    citations=[dict(chunk_id=r["chunk_id"], page=r["page"]) for r in cited],
                )
            )
    return points


def cache_key(doc, page_range, snapshot_id, generator):
    raw = json.dumps(
        [doc["version_sha256"], list(page_range), snapshot_id, generator, SCHEMA_VERSION],
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def summarize(store, settings, version_id, page_range, live=None, client=None):
    """Returns (summary dict, cache_hit). Raises ValueError for an inactive source."""
    docs = {d["version_id"]: d for d in library.documents(store)}
    if version_id not in docs:
        raise ValueError("Tai lieu khong con trong kho dang dung; khong tom tat nguon cu")
    doc = docs[version_id]
    first, last = page_range
    if not 1 <= first <= last or last - first + 1 > MAX_PAGES:
        raise ValueError(f"Khoang trang khong hop le (toi da {MAX_PAGES} trang)")
    live = generation.live_allowed(settings) if live is None else live
    generator = (
        dict(
            kind="live",
            version=PROMPT_VERSION,
            model=settings.model,
            label=f"AI ({settings.model})",
        )
        if live
        else dict(OFFLINE)
    )
    snapshot, chunks = library.scoped_chunks(
        store, version_ids=[version_id], page_range=(first, last)
    )
    if library.quarantine(chunks)[1]:
        raise ValueError("Tai lieu dung ma chu cu (TCVN3), chu trich ra bi loi; khong tom tat")
    key = cache_key(doc, (first, last), snapshot["snapshot_id"], generator)
    row = store.connection.execute("SELECT * FROM summaries WHERE cache_key=?", (key,)).fetchone()
    if row is not None:
        return json.loads(row["content_json"]), True
    chunks = sorted(chunks, key=lambda r: (r["page"], r.get("char_start") or 0))
    weights = Counter(t for r in chunks for t in set(checks.content_tokens(r["text"])))
    repeated = boilerplate(chunks)
    sections, failed = [], 0
    for batch in batches(chunks):
        try:
            points = (
                live_points(store, settings, batch, client)
                if live
                else offline_points(batch, weights, repeated)
            )
        except (RuntimeError, ValueError, PermissionError):
            failed += 1
            points = []
        sections.append(dict(pages=[batch[0]["page"], batch[-1]["page"]], points=points))
    if live and failed == len(sections):  # every live batch failed: labelled offline fallback
        content, hit = summarize(store, settings, version_id, (first, last), live=False)
        return dict(content, live_failed_batches=failed), hit
    missing = missing_pages(chunks, [doc], (first, last))
    total = min(last, doc["page_count"]) - first + 1
    content = dict(
        file=doc["file"],
        version_id=version_id,
        version_sha256=doc["version_sha256"],
        pages=[first, last],
        snapshot_id=snapshot["snapshot_id"],
        sections=sections,
        missing_pages=[m["page"] for m in missing],
        failed_batches=failed,
        page_coverage=round((total - len(missing)) / total, 3) if total > 0 else 0.0,
        generator=generator,
        schema=SCHEMA_VERSION,
    )
    if failed == 0:  # never cache a partial result
        with store.connection:
            store.connection.execute(
                "INSERT OR IGNORE INTO summaries(summary_id,cache_key,snapshot_id,version_id,"
                "version_sha256,page_start,page_end,generator_json,content_json) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    key,
                    snapshot["snapshot_id"],
                    version_id,
                    doc["version_sha256"],
                    first,
                    last,
                    json.dumps(generator, ensure_ascii=False),
                    json.dumps(content, ensure_ascii=False),
                ),
            )
    return content, False


def as_markdown(content):
    lines = [f"Tóm tắt {content['file']} · trang {content['pages'][0]}–{content['pages'][1]}"]
    for section in content["sections"]:
        for point in section["points"]:
            pages = ", ".join(str(c["page"]) for c in point["citations"])
            lines.append(f"- {point['text']} (tr. {pages})")
    return "\n".join(lines)
