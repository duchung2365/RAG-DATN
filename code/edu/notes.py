"""Study notes: the learner's own notes, saved AI answers and saved summaries, with sources."""

import json
import uuid

from edu.db import LOCAL_USER

KINDS = {
    "manual": "Ghi chú của tôi",
    "ai_answer": "Câu trả lời AI đã lưu",
    "summary": "Tóm tắt đã lưu",
}


def add(store, kind, title, body, sources=()):
    if kind not in KINDS or not title.strip() or not body.strip():
        raise ValueError("Ghi chu can loai hop le, tieu de va noi dung")
    note_id = uuid.uuid4().hex
    with store.connection:
        store.connection.execute(
            "INSERT INTO notes(note_id,user_id,kind,title,body,source_json) VALUES(?,?,?,?,?,?)",
            (
                note_id,
                LOCAL_USER,
                kind,
                title.strip()[:200],
                body.strip(),
                json.dumps(list(sources), ensure_ascii=False),
            ),
        )
    return note_id


def from_answer(store, question, result):
    """Save one answered chat turn with the pages it cited."""
    if result.get("status") != "answered":
        raise ValueError("Chi luu cau tra loi da duoc tra loi co nguon")
    sources = [
        dict(file=r["file"], page=r["page"], version_sha256=r["version"], chunk_id=r["chunk_id"])
        for r in result.get("citations") or result.get("evidence") or []
    ]
    return add(store, "ai_answer", question, result["answer"], sources)


def list_notes(store, query=""):
    rows = store.connection.execute(
        "SELECT * FROM notes WHERE user_id=? ORDER BY created_at DESC, rowid DESC", (LOCAL_USER,)
    ).fetchall()
    needle = query.strip().casefold()
    return [
        dict(r, sources=json.loads(r["source_json"]))
        for r in rows
        if not needle or needle in (r["title"] + " " + r["body"]).casefold()
    ]


def delete(store, note_id):
    with store.connection:
        return store.connection.execute(
            "DELETE FROM notes WHERE note_id=? AND user_id=?", (note_id, LOCAL_USER)
        ).rowcount
