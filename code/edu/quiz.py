"""Quiz service: scoped chunk selection, generation, validation, immutable storage, grading.

Generation never reuses QA top-k: it walks the chunks of the chosen document/page range
(or the evidence saved with one chat turn), spreading picks across pages.
"""

from collections import Counter, defaultdict
import json
import random
import re
import uuid

from edu import generation, library, review
from edu import quiz_checks as checks
from edu.db import LOCAL_USER

OFFLINE = dict(
    kind="offline_cloze",
    version="cloze-v3",
    model=None,
    label="Offline – không dùng AI (điền từ còn thiếu từ câu gốc)",
)
LIVE_PROMPT_VERSION = "mcq-live-v1"
LIVE_SYSTEM = (
    "Bạn soạn câu hỏi trắc nghiệm tiếng Việt cho sinh viên từ MỘT đoạn tài liệu. "
    + generation.DATA_RULE
    + ' Trả JSON {"items":[{"question":str,"options":[4 str],"answer_index":0-3,'
    '"explanation":str,"quote":str}]}. quote là câu chép NGUYÊN VĂN từ tài liệu chứng minh '
    "đáp án. Đúng một lựa chọn đúng; ba lựa chọn sai phải hợp lý nhưng sai theo tài liệu; không "
    "lộ đáp án trong câu hỏi; không hỏi về số trang, tên file, giảng viên. Nếu đoạn không đủ nội "
    'dung, trả {"items":[]}.'
)
SEMANTIC_PROMPT_VERSION = "mcq-proxy-v1"
SEMANTIC_SYSTEM = (
    "Bạn kiểm tra một câu trắc nghiệm so với đoạn tài liệu. "
    + generation.DATA_RULE
    + ' Trả JSON {"supported":bool,"single_correct":bool,"ambiguous":bool,"note":str}: '
    "supported = đáp án được đánh dấu đúng theo tài liệu; single_correct = không lựa chọn nào khác "
    "cũng đúng; ambiguous = câu hỏi có thể hiểu nhiều cách."
)
MIN_PAGE_CHARS = 40
TERM = re.compile(r"[A-Za-zÀ-ỹ][\w\-+#]*[\w+#]|[A-Za-zÀ-ỹ]")


def _terms(text):
    out = []
    for word in TERM.findall(text):
        folded = checks.fold(word)
        if len(word) >= 4 and folded not in checks.STOPWORDS and not word.isdigit():
            out.append(word)
    return out


def _technical(term):
    return any(c.isdigit() or c in "-+#" for c in term) or any(c.isupper() for c in term[1:])


LATIN = re.compile(r"[A-Za-z][A-Za-z0-9\-+#]*")  # no Vietnamese syllables: they are word fragments
NOISE = re.compile(
    r"\.{4,}|…\s*…|\?\s*$|https?://|www\.|[{};=]|//|\bedition\b|\bprentice\b|\bwiley\b|\bpress\b|"
    r"nhà xuất bản|\bnxb\b|\bisbn\b|et al\.|\(\d{4}\)|slides? (is |are )?based on|"
    r"copyright|©|all rights reserved|licensed under",
    re.IGNORECASE,
)
# A plain-ASCII word shaped like one Vietnamese syllable (onset + vowels + coda), e.g. "nhau".
VIET_SYLLABLE = re.compile(
    r"(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(ng|nh|ch|[cmnpt])?",
    re.IGNORECASE,
)
FUNCTION_WORDS = set(
    "into they them their there that this these those with from have been will also when then "
    "than some such each which other only over more most used using same thing what where "
    "your yours first second called sent next size another many make made like just very well "
    "include includes including based following example examples page slide slides".split()
)
DANGLING = set(
    "the a an of to and or in on for with by that is are as at from into than early "
    "của và các là có cho với hệ ít những một này nên khi".split()
)


def _usable(sentence):
    """A self-contained prose line: no heading, citation, table of contents, code or fragment."""
    letters = [c for c in sentence if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters) > 0.6 * len(letters):
        return False
    if NOISE.search(sentence) or sentence.rstrip()[-1] in "-,(/&":
        return False
    words = sentence.split()
    if sum(any(c.isdigit() for c in w) for w in words) > 0.3 * len(words):
        return False  # a table row, not a sentence
    return sentence.rstrip(" .!?:;").split()[-1].casefold() not in DANGLING


def _near(a, b):
    """Same word up to punctuation/case, or one is a prefix of the other (CortexM, Cortex-M)."""
    a, b = (re.sub(r"[^0-9a-z]", "", w.casefold()) for w in (a, b))
    return a.startswith(b) or b.startswith(a)


def _kind(word):
    case = "upper" if word.isupper() else "title" if word[0].isupper() else "lower"
    return case, _technical(word)


LEADING_MARKS = re.compile(r"^[\s-❑§•▪●➢►–-]+")  # PDF symbol-font bullets


def clean_line(text):
    """Collapse whitespace and drop leading bullet glyphs; the result stays a verbatim
    substring of the chunk after quiz_checks.normalize."""
    return LEADING_MARKS.sub("", re.sub(r"\s+", " ", text)).strip()


def _sentences(text):
    parts = re.split(r"(?<=[.!?;:])\s+|\n+|\s*[•▪●]\s*", text)
    return [line for line in map(clean_line, parts) if 40 <= len(line) <= 260]


def _shape(sentence):
    return re.sub(r"\d+", "#", checks.fold(sentence))


def boilerplate(chunks, min_pages=3):
    """Sentence shapes (digits ignored) repeated on >= min_pages pages: slide headers/footers."""
    pages = defaultdict(set)
    for row in chunks:
        for sentence in _sentences(row["text"]):
            pages[_shape(sentence)].add((row["version_id"], row["page"]))
    return {shape for shape, seen in pages.items() if len(seen) >= min_pages}


def stratified(chunks, seed):
    """Round-robin over pages (in page order), shuffled within a page: spreads the quiz."""
    rng = random.Random(seed)
    pages = defaultdict(list)
    for row in chunks:
        pages[(row["version_id"], row["page"])].append(row)
    queues = [pages[key] for key in sorted(pages)]
    for queue in queues:
        rng.shuffle(queue)
    while any(queues):
        for queue in queues:
            if queue:
                yield queue.pop()


VI_STOP = set(
    "của và các là có được cho với những một trong này khi thì để đã sẽ không cũng như theo từ "
    "đến ra vào nào tại bởi nên hay hoặc nhiều mỗi rất đó đây ta chúng người cần phải sau trước "
    "trên dưới giữa về lại vẫn còn thể bằng nếu mà hai ba gì nhau tất cả việc cách sự".split()
)
WORD = re.compile(r"[^\W\d_]+")


def _vi_phrases(sentence):
    """Two-syllable Vietnamese candidates (e.g. "điều khiển"): lowercase syllables, at least
    one diacritic, no function word. Vietnamese writes spaces between syllables, not words, so
    a single syllable is never a term; cohesion() later drops pairs that cut a word."""
    words = WORD.findall(sentence)
    out = []
    for first, second in zip(words, words[1:]):
        phrase = f"{first} {second}"
        if (
            first.islower()
            and second.islower()
            and min(len(first), len(second)) >= 2
            and not phrase.isascii()
            and first not in VI_STOP
            and second not in VI_STOP
            and phrase in sentence
        ):
            out.append(phrase)
    return out


def _cohesive_phrases(texts):
    """Pairs (a, b) seen more often than any pair (b, c) after them or (z, a) before them:
    "chế độ" survives, the cut "ở chế" / "phép biến" (of "biến đổi") does not."""
    pairs = Counter()
    for text in texts:
        words = [w.casefold() for w in WORD.findall(text)]
        pairs.update(zip(words, words[1:]))
    starts, ends = defaultdict(int), defaultdict(int)
    for (a, b), n in pairs.items():
        starts[a] = max(starts[a], n)
        ends[b] = max(ends[b], n)
    return {f"{a} {b}" for (a, b), n in pairs.items() if n >= starts[b] and n >= ends[a]}


def offline_items(chunks, seed=0, context=None):
    """Extractive cloze items: blank one topical term of a usable source sentence.

    The answer is a Latin-script term (technical-looking or recurring in the document) or a
    recurring two-syllable Vietnamese term; single Vietnamese syllables are never blanked.
    Distractors are terms of the same kind from usable prose of the same scope.
    context: the wider chunks (e.g. whole documents of a chat turn's evidence) that define the
    vocabulary, recurring terms and headers; questions still come only from `chunks`.
    """
    context = context or chunks
    rng = random.Random(seed)
    repeated = boilerplate(context)

    def usable(sentence):
        return len(sentence.split()) >= 8 and _shape(sentence) not in repeated and _usable(sentence)

    # Recurrence counts the whole text (a term is topical if the document repeats it); the
    # distractor vocabulary comes only from usable prose (never citations, headers or tables).
    df, forms = Counter(), {}
    for row in context:
        df.update({t.casefold() for t in _terms(row["text"]) if LATIN.fullmatch(t)})
        df.update({p for s in _sentences(row["text"]) for p in _vi_phrases(s)})
        for sentence in filter(usable, _sentences(row["text"])):
            for t in _terms(sentence):
                if LATIN.fullmatch(t):
                    forms.setdefault(t.casefold(), t)
            for phrase in _vi_phrases(sentence):
                forms.setdefault(phrase, phrase)

    def kind(term):
        return ("vi2", False) if " " in term else _kind(term)

    cohesive = _cohesive_phrases(s for row in context for s in _sentences(row["text"]))

    def topical(term):
        if " " in term:
            return df[term] >= 3 and term.casefold() in cohesive
        if term.casefold() in FUNCTION_WORDS or VIET_SYLLABLE.fullmatch(term) or len(term) < 4:
            return False
        return _technical(term) or df[term.casefold()] >= 2

    def near(a, b):
        if " " in a:  # Vietnamese phrases: no shared syllable ("điều khiển" / "điều kiện")
            return bool(set(a.split()) & set(b.split()))
        return _near(a, b)

    vocabulary = sorted(w for w in forms.values() if topical(w))
    used = set()  # one question per answer term: no three blanks of the same word
    for row in stratified(chunks, seed):
        for sentence in _sentences(row["text"]):
            if not usable(sentence):
                continue  # too little context, a slide header/footer, or not prose
            body = sentence.split(" ", 1)[1]  # never blank the first word
            latin = [t for t in _terms(body) if LATIN.fullmatch(t)]
            candidates = [
                t
                for t in latin + _vi_phrases(body)
                if sentence.count(t) == 1 and topical(t) and t.casefold() not in used
            ]
            if not candidates:
                continue
            # Technical terms first, then Latin terms, then what the document repeats most.
            term = min(
                candidates,
                key=lambda t: (not _technical(t), " " in t, -df[t.casefold()], -len(t), t),
            )
            pool = [
                w
                for w in vocabulary
                if w.casefold() not in sentence.casefold()
                and abs(len(w) - len(term)) <= max(4, len(term) // 2)
                and not near(w, term)
                and kind(w) == kind(term)
            ]
            distractors = []
            for w in rng.sample(pool, len(pool)):
                if not any(near(w, d) for d in distractors):
                    distractors.append(w)
                if len(distractors) == 3:
                    break
            if len(distractors) < 3:
                continue
            options = [term, *distractors]
            rng.shuffle(options)
            used.add(term.casefold())
            blanked = sentence.replace(term, "_____", 1)
            yield dict(
                question=f"Điền vào chỗ trống trong câu trích từ tài liệu: «{blanked}»",
                options=options,
                answer_index=options.index(term),
                explanation=f"Câu gốc ở trang {row['page']}: «{sentence}». Từ còn thiếu là “{term}”.",
                quote=sentence,
                chunk_id=row["chunk_id"],
                page=row["page"],
            )
            break


def live_items(store, settings, chunks, seed=0, client=None):
    for row in stratified(chunks, seed):
        try:
            payload, meta = generation.live_json(
                store, settings, LIVE_SYSTEM, generation.tag(row), 700, client
            )
        except (RuntimeError, ValueError):
            continue  # one failed chunk is skipped and reported via the shortfall
        for item in payload.get("items", [])[:1] if isinstance(payload, dict) else []:
            if isinstance(item, dict):
                yield dict(item, chunk_id=row["chunk_id"], page=row["page"], model=meta["model"])


def semantic_review(store, settings, item, chunk, client=None):
    """Automatic proxy (LLM), not a human check: returns (passed, issues)."""
    body = json.dumps(
        {k: item[k] for k in ("question", "options", "answer_index")}, ensure_ascii=False
    )
    payload, _ = generation.live_json(
        store,
        settings,
        SEMANTIC_SYSTEM,
        f"{generation.tag(chunk)}\n<cau_hoi>{body}</cau_hoi>",
        250,
        client,
    )
    issues = []
    if payload.get("supported") is not True:
        issues.append("semantic_unsupported")
    if payload.get("single_correct") is not True:
        issues.append("semantic_multiple_correct")
    if payload.get("ambiguous") is not False:
        issues.append("semantic_ambiguous")
    return not issues, issues


def missing_pages(chunks, versions, page_range=None):
    """Pages of the chosen documents that have no usable text (never silently skipped)."""
    text = defaultdict(int)
    for row in chunks:
        text[(row["version_id"], row["page"])] += len(row["text"].strip())
    out = []
    for doc in versions:
        first, last = page_range or (1, doc["page_count"])
        for page in range(first, min(last, doc["page_count"]) + 1):
            if text[(doc["version_id"], page)] < MIN_PAGE_CHARS:
                out.append(dict(file=doc["file"], page=page))
    return out


def generate(
    store,
    settings,
    n,
    *,
    version_ids=None,
    page_range=None,
    chunk_ids=None,
    subject_ids=None,
    title=None,
    origin="document",
    seed=None,
    client=None,
    live=None,
):
    """Create one quiz. Returns (quiz_id or None, report). Fewer items when not enough pass."""
    if not 1 <= n <= 30:
        raise ValueError("So cau phai tu 1 den 30")
    snapshot, chunks = library.scoped_chunks(
        store, subject_ids=subject_ids, version_ids=version_ids, page_range=page_range
    )
    context = None
    if chunk_ids is not None:
        picked = [r for r in chunks if r["chunk_id"] in set(chunk_ids)]
        versions = {r["version_id"] for r in picked}
        context = [r for r in chunks if r["version_id"] in versions]  # distractor vocabulary
        chunks = picked
    if snapshot is None or not chunks:
        return None, dict(requested=n, accepted=0, reason="Phạm vi đã chọn không có nội dung.")
    by_id = {r["chunk_id"]: r for r in chunks}
    active = library.active_version_ids(store)
    live = generation.live_allowed(settings) if live is None else live
    seed = random.randrange(10**6) if seed is None else seed
    generator = (
        dict(
            kind="live",
            version=LIVE_PROMPT_VERSION,
            model=settings.model,
            semantic=SEMANTIC_PROMPT_VERSION,
            label=f"AI ({settings.model})",
        )
        if live
        else dict(OFFLINE)
    )
    generator.update(validator=checks.VALIDATOR_VERSION, schema=checks.SCHEMA_VERSION, seed=seed)
    source = (
        live_items(store, settings, chunks, seed, client)
        if live
        else offline_items(chunks, seed, context)
    )
    accepted, rejected, tried = [], Counter(), 0
    for item in source:
        tried += 1
        chunk = by_id.get(item.get("chunk_id"))
        result = checks.check_item(item, chunk, active)
        if result["passed"] and checks.duplicate_of(item, accepted):
            result = dict(result, passed=False, errors=["duplicate_item"])
        status = "accepted_structural"
        if result["passed"] and live:
            ok, issues = semantic_review(store, settings, item, chunk, client)
            result = dict(result, passed=ok, errors=issues, semantic=SEMANTIC_PROMPT_VERSION)
            status = "reviewed_automatic"
        if not result["passed"]:
            rejected.update(result["errors"])
        else:
            accepted.append(dict(item, checks=result, status=status, chunk=chunk))
        if len(accepted) >= n or tried >= n * 6:
            break
    versions = [
        d for d in library.documents(store) if d["version_id"] in {r["version_id"] for r in chunks}
    ]
    report = dict(
        requested=n,
        accepted=len(accepted),
        tried=tried,
        rejected=dict(rejected),
        missing_pages=missing_pages(chunks, versions, page_range) if origin == "document" else [],
        generator=generator,
    )
    if len(accepted) < n:
        report["reason"] = (
            f"Chỉ tạo được {len(accepted)}/{n} câu đạt kiểm tra; không hạ tiêu chuẩn để đủ số câu."
        )
    if not accepted:
        return None, report
    scope = dict(
        version_ids=version_ids, page_range=page_range, chunk_ids=chunk_ids, subject_ids=subject_ids
    )
    title = title or f"Đề {len(accepted)} câu · {versions[0]['title'] if versions else ''}"
    return save(
        store, title, origin, scope, snapshot["snapshot_id"], generator, n, accepted, report
    ), report


def save(store, title, origin, scope, snapshot_id, generator, requested, items, report):
    quiz_id = uuid.uuid4().hex
    with store.connection:
        store.connection.execute(
            "INSERT INTO quiz_sets(quiz_id,user_id,title,origin,scope_json,snapshot_id,"
            "generator_json,requested_n,accepted_n,report_json) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                quiz_id,
                LOCAL_USER,
                title,
                origin,
                json.dumps(scope),
                snapshot_id,
                json.dumps(generator, ensure_ascii=False),
                requested,
                len(items),
                json.dumps(report, ensure_ascii=False),
            ),
        )
        for position, item in enumerate(items, 1):
            item_id, chunk = uuid.uuid4().hex, item["chunk"]
            store.connection.execute(
                "INSERT INTO quiz_items(item_id,quiz_id,position) VALUES(?,?,?)",
                (item_id, quiz_id, position),
            )
            store.connection.execute(
                """INSERT INTO quiz_item_versions(item_version_id,item_id,version_no,snapshot_id,
                version_id,version_sha256,document_id,source_file,page,chunk_id,char_start,char_end,
                quote,question,options_json,answer_index,explanation,status,checks_json,
                schema_version,generator_json) VALUES(?,?,1,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    uuid.uuid4().hex,
                    item_id,
                    snapshot_id,
                    chunk["version_id"],
                    chunk["version"],
                    chunk["document_id"],
                    chunk["file"],
                    chunk["page"],
                    chunk["chunk_id"],
                    chunk.get("char_start"),
                    chunk.get("char_end"),
                    item["quote"],
                    item["question"],
                    json.dumps(item["options"], ensure_ascii=False),
                    item["answer_index"],
                    item["explanation"],
                    item["status"],
                    json.dumps(item["checks"]),
                    checks.SCHEMA_VERSION,
                    json.dumps(generator, ensure_ascii=False),
                ),
            )
    return quiz_id


def from_turn(store, settings, result, n=5, title=None, **kwargs):
    """Quiz from the evidence stored with one chat answer (no new retrieval)."""
    evidence = result.get("evidence") or []
    if not evidence:
        return None, dict(requested=n, accepted=0, reason="Lượt hỏi này không có đoạn nguồn.")
    ids = [row["chunk_id"] for row in evidence]
    _, live_chunks = library.scoped_chunks(store)
    present = {r["chunk_id"] for r in live_chunks}.intersection(ids)
    if not present:
        return None, dict(
            requested=n,
            accepted=0,
            reason="Nguồn của lượt hỏi này không còn trong kho đang dùng nên không sinh câu mới.",
        )
    return generate(
        store,
        settings,
        n,
        chunk_ids=sorted(present),
        origin="chat",
        title=title or "Luyện tập từ câu hỏi đã hỏi",
        **kwargs,
    )


def list_quizzes(store, limit=50):
    return [
        dict(r, generator=json.loads(r["generator_json"]))
        for r in store.connection.execute(
            """SELECT q.*, (SELECT COUNT(*) FROM attempts a WHERE a.quiz_id=q.quiz_id) AS attempts,
            (SELECT MAX(score*1.0/total) FROM attempts a WHERE a.quiz_id=q.quiz_id) AS best
            FROM quiz_sets q WHERE user_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (LOCAL_USER, limit),
        )
    ]


def items(store, quiz_id, reveal=False):
    """Items of a quiz; answers and explanations only when reveal=True (after submission)."""
    active = library.active_version_ids(store)
    rows = store.connection.execute(
        """SELECT v.* FROM quiz_items i JOIN quiz_item_versions v USING(item_id)
        WHERE i.quiz_id=? AND v.version_no=(SELECT MAX(version_no) FROM quiz_item_versions
        WHERE item_id=i.item_id) ORDER BY i.position""",
        (quiz_id,),
    ).fetchall()
    return [item_view(r, active, reveal) for r in rows]


def item_view(r, active, reveal):
    item = dict(
        item_version_id=r["item_version_id"],
        question=r["question"],
        options=json.loads(r["options_json"]),
        page=r["page"],
        source_file=r["source_file"],
        version_sha256=r["version_sha256"],
        stale=r["version_id"] not in active,
    )
    if reveal:
        item.update(
            answer_index=r["answer_index"],
            explanation=r["explanation"],
            quote=r["quote"],
            version_id=r["version_id"],
            chunk_id=r["chunk_id"],
            status=r["status"],
        )
    return item


def submit(store, quiz_id, token, answers, now=None):
    """Grade on the server from stored answer_index. Same token twice -> same attempt, no writes."""
    existing = store.connection.execute(
        "SELECT attempt_id FROM attempts WHERE submission_token=?", (token,)
    ).fetchone()
    if existing:
        return existing["attempt_id"]
    rows = {
        r["item_version_id"]: r
        for r in store.connection.execute(
            """SELECT v.item_version_id, v.answer_index FROM quiz_items i
            JOIN quiz_item_versions v USING(item_id) WHERE i.quiz_id=?""",
            (quiz_id,),
        )
    }
    if not rows or not set(answers) <= set(rows):
        raise ValueError("Bai lam khong thuoc de nay")
    attempt_id = uuid.uuid4().hex
    graded = {
        vid: (answers.get(vid), int(answers.get(vid) == rows[vid]["answer_index"]))
        for vid in rows  # unanswered items count as wrong
    }
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        store.connection.execute(
            "INSERT INTO attempts(attempt_id,quiz_id,user_id,submission_token,score,total) "
            "VALUES(?,?,?,?,?,?)",
            (
                attempt_id,
                quiz_id,
                LOCAL_USER,
                token,
                sum(c for _, c in graded.values()),
                len(graded),
            ),
        )
        for vid, (chosen, correct) in graded.items():
            store.connection.execute(
                "INSERT INTO attempt_answers VALUES(?,?,?,?)", (attempt_id, vid, chosen, correct)
            )
            review.record(
                store,
                "quiz_item",
                vid,
                bool(correct),
                f"attempt:{attempt_id}:{vid}",
                now,
                from_quiz=True,
                commit=False,
            )
        store.connection.commit()
    except Exception:
        store.connection.rollback()
        raise
    return attempt_id


def attempt_result(store, attempt_id):
    attempt = store.connection.execute(
        "SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)
    ).fetchone()
    if attempt is None:
        raise ValueError("Bai lam khong ton tai")
    active = library.active_version_ids(store)
    rows = [
        dict(item_view(r, active, True), chosen=r["chosen_index"], correct=bool(r["correct"]))
        for r in store.connection.execute(
            """SELECT v.*, a.chosen_index, a.correct FROM attempt_answers a
            JOIN quiz_item_versions v USING(item_version_id) JOIN quiz_items i USING(item_id)
            WHERE a.attempt_id=? ORDER BY i.position""",
            (attempt_id,),
        )
    ]
    return dict(attempt, items=rows)
