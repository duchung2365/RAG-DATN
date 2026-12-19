"""Library service: subjects -> documents (active versions) -> pages, and source status."""

from collections import defaultdict
from pathlib import Path

import retrieval
from edu.text import legacy_encoded

_CACHE = {}


def scoped_chunks(store, snapshot_id=None, subject_ids=None, version_ids=None, page_range=None):
    """Integrity-checked chunks of one snapshot, cached per snapshot (chunks are immutable)."""
    snapshot = store.get_snapshot(snapshot_id)
    if snapshot is None:
        return None, []
    key = (str(store.path), snapshot["snapshot_id"], snapshot["chunks_sha256"])
    if key not in _CACHE:
        _CACHE.clear()  # one snapshot at a time keeps memory bounded
        _CACHE[key] = retrieval.snapshot_chunks(store, snapshot["snapshot_id"])[1]
    chunks = _CACHE[key]
    if subject_ids is not None:
        known = {s["subject_id"] for s in store.list_subjects()}
        if not set(subject_ids) <= known:
            raise ValueError("Mon khong ton tai")
        chunks = [r for r in chunks if set(subject_ids).intersection(r["subject_ids"])]
    if version_ids is not None:
        allowed = {v["version_id"] for v in snapshot["versions"]}
        if not set(version_ids) <= allowed:
            raise ValueError("Tai lieu khong con trong kho dang dung")
        chunks = [r for r in chunks if r["version_id"] in set(version_ids)]
    if page_range is not None:
        chunks = [r for r in chunks if page_range[0] <= r["page"] <= page_range[1]]
    return snapshot, chunks


def subjects(store):
    """Subjects that have at least one active document."""
    return [
        dict(subject_id=r["subject_id"], name=r["name"], documents=r["active_documents"])
        for r in store.coverage()
        if r["active_documents"]
    ]


def documents(store, subject_id=None):
    snapshot, chunks = scoped_chunks(store, subject_ids=[subject_id] if subject_id else None)
    if snapshot is None:
        return []
    methods = store.review_methods()
    grouped = defaultdict(list)
    for row in chunks:
        grouped[row["version_id"]].append(row)
    out = []
    for version_id, rows in grouped.items():
        first = rows[0]
        pages = sorted({r["page"] for r in rows})
        out.append(
            dict(
                version_id=version_id,
                document_id=first["document_id"],
                version_sha256=first["version"],
                file=first["file"],
                title=Path(first["file"]).stem.replace("_", " "),
                subject_ids=first["subject_ids"],
                source_path=first["source_path"],
                pages=pages,
                page_count=max(pages),
                chunks=len(rows),
                review=methods.get(version_id, "unknown"),
            )
        )
    return sorted(out, key=lambda d: d["title"].lower())


def page_chunks(store, version_id, page):
    _, chunks = scoped_chunks(store, version_ids=[version_id], page_range=(page, page))
    return sorted(chunks, key=lambda r: (r.get("char_start") or 0, r["chunk_id"]))


def source_status(store, version_id):
    """'active', 'replaced' (another version of the document is active), 'withdrawn', 'inactive'."""
    snapshot = store.get_snapshot()
    active = {v["version_id"]: v["document_id"] for v in snapshot["versions"]} if snapshot else {}
    if version_id in active:
        return "active"
    try:
        document_id = store.get_version(version_id)["document_id"]
    except ValueError:
        return "inactive"
    if store.connection.execute(
        "SELECT 1 FROM document_withdrawals WHERE document_id=?", (document_id,)
    ).fetchone():
        return "withdrawn"
    if document_id in active.values():
        return "replaced"
    return "inactive"


def active_version_ids(store):
    snapshot = store.get_snapshot()
    return {v["version_id"] for v in snapshot["versions"]} if snapshot else set()


SOURCE_STATUS_LABELS = {
    "active": "Đang dùng",
    "replaced": "Đã có phiên bản mới",
    "withdrawn": "Đã rút khỏi kho",
    "inactive": "Không còn hoạt động",
}


def quarantine(chunks):
    """Drops whole documents whose extracted text is legacy-encoded (TCVN3): generators must
    not quote garbled text. Returns (kept chunks, sorted file names dropped)."""
    texts = defaultdict(list)
    for row in chunks:
        texts[row["version_id"]].append(row["text"])
    bad = {v for v, parts in texts.items() if legacy_encoded("\n".join(parts))}
    files = sorted({r["file"] for r in chunks if r["version_id"] in bad})
    return [r for r in chunks if r["version_id"] not in bad], files
