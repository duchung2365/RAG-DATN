"""Leitner review (5 boxes), wrong-answer notebook and progress, without any model call.

Box intervals are fixed: 1, 2, 4, 8, 16 days. Correct moves up one box, wrong goes to box 1.
Every update is keyed by a unique event_key (INSERT OR IGNORE), so a Streamlit rerun or a
double click can never move an item twice. Times are UTC ISO strings.
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json

from edu import library
from edu.db import LOCAL_USER

INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}


def utcnow():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def next_box(box, correct):
    return min((box or 1) + 1, 5) if correct else 1


def record(store, kind, ref, correct, event_key, now=None, from_quiz=False, commit=True):
    """Apply one answer to the schedule; returns False if the event was already applied."""
    now = now or utcnow()
    con = store.connection
    state = con.execute(
        "SELECT box FROM review_state WHERE user_id=? AND item_kind=? AND item_ref=?",
        (LOCAL_USER, kind, ref),
    ).fetchone()
    if from_quiz and correct and state is None:
        return False  # a first correct quiz answer does not enter the review queue
    before = state["box"] if state else None
    after = next_box(before, correct) if before else (2 if correct else 1)

    def apply():
        inserted = con.execute(
            "INSERT OR IGNORE INTO review_events(event_key,user_id,item_kind,item_ref,correct,"
            "box_before,box_after,at) VALUES(?,?,?,?,?,?,?,?)",
            (event_key, LOCAL_USER, kind, ref, int(correct), before, after, iso(now)),
        ).rowcount
        if inserted:
            con.execute(
                "INSERT INTO review_state(user_id,item_kind,item_ref,box,due_at,updated_at) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,item_kind,item_ref) DO UPDATE SET "
                "box=excluded.box, due_at=excluded.due_at, updated_at=excluded.updated_at",
                (
                    LOCAL_USER,
                    kind,
                    ref,
                    after,
                    iso(now + timedelta(days=INTERVAL_DAYS[after])),
                    iso(now),
                ),
            )
        return bool(inserted)

    if not commit:
        return apply()
    with con:
        return apply()


def add_card(store, card_id, now=None):
    """Flashcards enter box 1, due now (a new card is studied first)."""
    now = now or utcnow()
    with store.connection:
        store.connection.execute(
            "INSERT OR IGNORE INTO review_state(user_id,item_kind,item_ref,box,due_at,updated_at)"
            " VALUES(?,?,?,?,?,?)",
            (LOCAL_USER, "flashcard", card_id, 1, iso(now), iso(now)),
        )


def queue(store, now=None, due_only=True, kind=None):
    """Review entries with their content; stale sources are listed but never due."""
    now = now or utcnow()
    active = library.active_version_ids(store)
    out = []
    rows = store.connection.execute(
        """SELECT s.*, v.question, v.options_json, v.answer_index, v.explanation, v.quote,
        v.page AS q_page, v.source_file AS q_file, v.version_id AS q_version,
        v.version_sha256 AS q_sha, f.term, f.definition, f.page AS f_page,
        f.source_file AS f_file, f.version_id AS f_version, f.version_sha256 AS f_sha,
        f.quote AS f_quote, f.deck
        FROM review_state s
        LEFT JOIN quiz_item_versions v ON s.item_kind='quiz_item' AND v.item_version_id=s.item_ref
        LEFT JOIN flashcards f ON s.item_kind='flashcard' AND f.card_id=s.item_ref
        WHERE s.user_id=? ORDER BY s.due_at, s.item_ref""",
        (LOCAL_USER,),
    ).fetchall()
    for r in rows:
        if kind and r["item_kind"] != kind:
            continue
        quiz = r["item_kind"] == "quiz_item"
        version = r["q_version"] if quiz else r["f_version"]
        entry = dict(
            kind=r["item_kind"],
            ref=r["item_ref"],
            box=r["box"],
            due_at=r["due_at"],
            due=r["due_at"] <= iso(now),
            stale=version not in active,
            page=r["q_page"] if quiz else r["f_page"],
            source_file=r["q_file"] if quiz else r["f_file"],
            version_sha256=r["q_sha"] if quiz else r["f_sha"],
        )
        if quiz:
            entry.update(
                question=r["question"],
                options=json.loads(r["options_json"]),
                answer_index=r["answer_index"],
                explanation=r["explanation"],
                quote=r["quote"],
            )
        else:
            entry.update(
                term=r["term"], definition=r["definition"], quote=r["f_quote"], deck=r["deck"]
            )
        if not due_only or (entry["due"] and not entry["stale"]):
            out.append(entry)
    return out


def wrong_notebook(store):
    """Every quiz item answered wrong at least once, with its current review box."""
    active = library.active_version_ids(store)
    rows = store.connection.execute(
        """SELECT v.item_version_id, v.question, v.options_json, v.answer_index, v.explanation,
        v.quote, v.page, v.source_file, v.version_id, v.version_sha256, q.title AS quiz_title,
        SUM(1-a.correct) AS wrong, COUNT(*) AS answered, MAX(t.submitted_at) AS last_at,
        s.box, s.due_at
        FROM attempt_answers a JOIN attempts t USING(attempt_id)
        JOIN quiz_item_versions v USING(item_version_id)
        JOIN quiz_sets q ON q.quiz_id=t.quiz_id
        LEFT JOIN review_state s ON s.item_kind='quiz_item' AND s.item_ref=v.item_version_id
        WHERE t.user_id=? GROUP BY v.item_version_id HAVING wrong > 0
        ORDER BY last_at DESC""",
        (LOCAL_USER,),
    ).fetchall()
    return [
        dict(r, options=json.loads(r["options_json"]), stale=r["version_id"] not in active)
        for r in rows
    ]


WEAK = 0.7  # a page range below this quiz accuracy is offered for re-practice


def progress(store, now=None, bucket=10):
    """Per document and page range, from real attempts and review states only. Flashcard
    reviews are counted per document too, kept apart from quiz results."""
    now = now or utcnow()
    docs = {d["version_id"]: d for d in library.documents(store)}
    per_doc = defaultdict(
        lambda: dict(
            answered=0,
            correct=0,
            pages=set(),
            buckets=defaultdict(lambda: [0, 0]),
            card_reviews=0,
            card_recalled=0,
        )
    )
    for r in store.connection.execute(
        """SELECT v.version_id, v.source_file, v.page, a.correct FROM attempt_answers a
        JOIN attempts t USING(attempt_id) JOIN quiz_item_versions v USING(item_version_id)
        WHERE t.user_id=?""",
        (LOCAL_USER,),
    ):
        entry = per_doc[r["version_id"]]
        entry["file"] = r["source_file"]
        entry["answered"] += 1
        entry["correct"] += r["correct"]
        entry["pages"].add(r["page"])
        start = (r["page"] - 1) // bucket * bucket + 1
        entry["buckets"][start][0] += 1
        entry["buckets"][start][1] += r["correct"]
    for r in store.connection.execute(
        """SELECT f.version_id, f.source_file, e.correct FROM review_events e
        JOIN flashcards f ON f.card_id=e.item_ref
        WHERE e.item_kind='flashcard' AND e.user_id=?""",
        (LOCAL_USER,),
    ):
        entry = per_doc[r["version_id"]]
        entry["file"] = r["source_file"]
        entry["card_reviews"] += 1
        entry["card_recalled"] += r["correct"]
    boxes = defaultdict(lambda: defaultdict(int))
    due = defaultdict(int)
    for item in queue(store, now, due_only=False, kind="quiz_item"):
        version = store.connection.execute(
            "SELECT version_id FROM quiz_item_versions WHERE item_version_id=?", (item["ref"],)
        ).fetchone()[0]
        boxes[version][item["box"]] += 1
        due[version] += item["due"] and not item["stale"]
    out = []
    for version_id, entry in per_doc.items():
        doc = docs.get(version_id)
        pages = doc["page_count"] if doc else None
        out.append(
            dict(
                version_id=version_id,
                file=entry["file"],
                title=doc["title"] if doc else entry["file"],
                active=doc is not None,
                answered=entry["answered"],
                correct=entry["correct"],
                accuracy=entry["correct"] / entry["answered"] if entry["answered"] else None,
                card_reviews=entry["card_reviews"],
                card_recalled=entry["card_recalled"],
                pages_practiced=len(entry["pages"]),
                page_count=pages,
                coverage=len(entry["pages"]) / pages if pages else None,
                boxes=dict(boxes[version_id]),
                due=due[version_id],
                ranges=[
                    dict(
                        first=start,
                        last=start + bucket - 1,
                        answered=a,
                        correct=c,
                        weak=doc is not None and c / a < WEAK,
                    )
                    for start, (a, c) in sorted(entry["buckets"].items())
                ],
            )
        )
    return sorted(out, key=lambda d: d["title"].lower())


def summary(store, now=None):
    now = now or utcnow()
    items = queue(store, now, due_only=False)
    totals = store.connection.execute(
        "SELECT COUNT(*), COALESCE(SUM(score),0), COALESCE(SUM(total),0) FROM attempts "
        "WHERE user_id=?",
        (LOCAL_USER,),
    ).fetchone()
    cards = store.connection.execute(
        "SELECT COUNT(*), COALESCE(SUM(correct),0) FROM review_events "
        "WHERE user_id=? AND item_kind='flashcard'",
        (LOCAL_USER,),
    ).fetchone()
    return dict(
        card_reviews=cards[0],
        card_recalled=cards[1],
        attempts=totals[0],
        correct=totals[1],
        answered=totals[2],
        in_review=len(items),
        due=sum(i["due"] and not i["stale"] for i in items),
        stale=sum(i["stale"] for i in items),
        boxes={b: sum(i["box"] == b for i in items) for b in range(1, 6)},
    )
