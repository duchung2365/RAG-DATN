"""Flashcards (term -> definition) from a document page range, each with a verbatim quote."""

import json
import re
import uuid

from edu import generation, library, review
from edu import quiz_checks as checks
from edu.db import LOCAL_USER
from edu.text import clean_line, stratified, technical, usable

SCHEMA_VERSION = "card-v1"
PROMPT_VERSION = "card-live-v1"
OFFLINE = dict(
    kind="offline_definition",
    version="definition-v2",
    model=None,
    label="Offline – không dùng AI (câu dạng “X là …”, “X: …”)",
)
DEFINITION = re.compile(
    r"^(?P<term>[^\s:.,;][^:.;]{1,58}?)\s*(?:\s(?:là|is|are|refers to|được gọi là)\s|:\s|\s[–-]\s)"
    r"(?P<definition>.{12,220})$",
    re.IGNORECASE,
)
NOISE = re.compile(r"https?://|www\.|@\w|\?")
LIVE_SYSTEM = (
    "Bạn tạo thẻ ghi nhớ thuật ngữ từ MỘT đoạn bài giảng. "
    + generation.DATA_RULE
    + ' Trả JSON {"cards":[{"term":str,"definition":str,"quote":str}]}, tối đa 2 thẻ; '
    'quote chép NGUYÊN VĂN câu chứa định nghĩa. Không có định nghĩa thì trả {"cards":[]}.'
)


HEADING = re.compile(r"(chương|chapter|bài|lecture|part|phần|section|week|tuần|slide)\b", re.I)
OPENERS = set("đây this that it these those there we you in use have write nếu khi ta giả".split())
TERM_CHARS = re.compile(r"[\w\s\-+#./()]+")


def offline_cards(chunks, seed=0):
    for row in stratified(chunks, seed):
        for line in re.split(r"\n+|(?<=[.!?])\s+|\s*[•▪●]\s*", row["text"]):
            line = clean_line(line).rstrip(" -")
            match = DEFINITION.match(line)
            if not match:
                continue
            term = match["term"].strip()
            if (
                len(term.split()) > 6
                or term.isdigit()
                or NOISE.search(line)
                or checks.fold(term) in {"source", "nguon", "email", "link", "ref"}
                or not usable(line)  # headings, citations, copyright lines, fragments
                or len(match["definition"].split()) < 3
                or HEADING.match(term)  # "Chương 6: Tính chịu lỗi" is a title, not a term
                or term.split()[0].casefold() in OPENERS  # "Đây là…", "This work is…"
                or not TERM_CHARS.fullmatch(term)  # symbols such as "(u,v) ∈ E"
                or not re.search(r"[^\W\d_]{2}", term)
                # A lowercase start is a sentence fragment ("documents that"), unless technical.
                or (term[0].islower() and not technical(term.split()[0]))
            ):
                continue
            yield dict(
                term=term,
                definition=match["definition"].strip(),
                quote=line,
                chunk_id=row["chunk_id"],
            )


def live_cards(store, settings, chunks, seed=0, client=None):
    for row in stratified(chunks, seed):
        try:
            payload, _ = generation.live_json(
                store, settings, LIVE_SYSTEM, generation.tag(row), 400, client
            )
        except (RuntimeError, ValueError):
            continue
        for card in payload.get("cards", [])[:2] if isinstance(payload, dict) else []:
            if isinstance(card, dict):
                yield dict(card, chunk_id=row["chunk_id"])


def valid(card, chunk):
    return (
        chunk is not None
        and all(
            isinstance(card.get(k), str) and card[k].strip()
            for k in ("term", "definition", "quote")
        )
        and checks.normalize(card["quote"]) in checks.normalize(chunk["text"])
        and not checks.INJECTION.search(card["term"] + " " + card["definition"])
    )


def create(store, settings, version_id, page_range, n=10, live=None, client=None, seed=0):
    """Returns (deck name or None, report). Cards enter review box 1 at once."""
    snapshot, chunks = library.scoped_chunks(store, version_ids=[version_id], page_range=page_range)
    chunks, quarantined = library.quarantine(chunks)
    if quarantined:
        return None, dict(
            requested=n,
            accepted=0,
            reason="Tài liệu dùng mã chữ cũ (TCVN3), chữ trích ra bị lỗi nên không dùng để sinh nội dung: "
            + ", ".join(quarantined),
        )
    if not chunks:
        return None, dict(requested=n, accepted=0, reason="Phạm vi đã chọn không có nội dung.")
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
    by_id = {r["chunk_id"]: r for r in chunks}
    source = (
        live_cards(store, settings, chunks, seed, client) if live else offline_cards(chunks, seed)
    )
    accepted, seen, rejected = [], set(), 0
    for card in source:
        key = checks.normalize(card.get("term", ""))
        if key in seen or not valid(card, by_id.get(card.get("chunk_id"))):
            rejected += 1
            continue
        seen.add(key)
        accepted.append(card)
        if len(accepted) >= n:
            break
    report = dict(requested=n, accepted=len(accepted), rejected=rejected, generator=generator)
    if len(accepted) < n:
        report["reason"] = f"Chỉ tìm được {len(accepted)}/{n} thẻ có định nghĩa rõ trong tài liệu."
    if live and not accepted:  # live produced nothing usable: labelled offline fallback
        deck, fallback = create(store, settings, version_id, page_range, n, live=False, seed=seed)
        return deck, dict(fallback, live_attempt=report)
    if not accepted:
        return None, report
    file = by_id[accepted[0]["chunk_id"]]["file"]
    deck = f"{file} · tr. {page_range[0]}–{page_range[1]}"
    with store.connection:
        for card in accepted:
            chunk = by_id[card["chunk_id"]]
            card_id = uuid.uuid4().hex
            card["card_id"] = card_id
            store.connection.execute(
                """INSERT INTO flashcards(card_id,user_id,deck,term,definition,snapshot_id,
                version_id,version_sha256,document_id,source_file,page,chunk_id,char_start,
                char_end,quote,schema_version,generator_json)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    card_id,
                    LOCAL_USER,
                    deck,
                    card["term"],
                    card["definition"],
                    snapshot["snapshot_id"],
                    chunk["version_id"],
                    chunk["version"],
                    chunk["document_id"],
                    chunk["file"],
                    chunk["page"],
                    chunk["chunk_id"],
                    chunk.get("char_start"),
                    chunk.get("char_end"),
                    card["quote"],
                    SCHEMA_VERSION,
                    json.dumps(generator, ensure_ascii=False),
                ),
            )
    for card in accepted:
        review.add_card(store, card["card_id"])
    return deck, report


def decks(store):
    return [
        dict(r)
        for r in store.connection.execute(
            "SELECT deck, COUNT(*) AS cards, MIN(created_at) AS created_at FROM flashcards "
            "WHERE user_id=? GROUP BY deck ORDER BY created_at DESC",
            (LOCAL_USER,),
        )
    ]


def cards(store, deck):
    active = library.active_version_ids(store)
    return [
        dict(r, stale=r["version_id"] not in active)
        for r in store.connection.execute(
            "SELECT * FROM flashcards WHERE user_id=? AND deck=? ORDER BY page, rowid",
            (LOCAL_USER, deck),
        )
    ]
