"""Streamlit pages of the learning loop: Library, Practice, Review, Progress, Notes.

UI only: every rule (selection, grading, scheduling, budgets) lives in edu.*. Helpers that
app.py owns (PDF server, thumbnails) are passed in as `tools` to avoid importing app.py.
"""

from pathlib import Path
import re
import uuid

import pandas as pd
import streamlit as st

import retrieval
from edu import flashcards, library, notes, quiz, review, summary, usage
from edu.db import is_v4

REVIEW_LABELS = {"automatic": "Đạt kiểm tra tự động", "manual": "Đã kiểm tra thủ công"}
STATUS_BADGE = {
    "accepted_structural": ("Đạt kiểm tra cấu trúc và nguồn", "blue"),
    "reviewed_automatic": ("Đạt kiểm tra tự động (AI)", "green"),
}


# Streamlit renders Markdown (and :color[] / $LaTeX$ directives) in markdown, captions, labels.
MARKDOWN = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$=^:])")


# ---------- shared helpers ----------


def safe(text):
    """Text from course material or generators, shown literally: a PDF line such as
    ![x](http://host/t.png) never renders an image, link or directive (no external fetch)."""
    return MARKDOWN.sub(r"\\\1", str(text))


def goto(page, **state):
    """Callback: switch page and preset widget state for the next run."""
    st.session_state["page"] = page
    for key, value in state.items():
        st.session_state[key] = value


def ask_ai(question, subject_ids=()):
    """Open a new conversation on the Q&A page with this question queued."""
    goto(
        "Tra cứu",
        active_chat=uuid.uuid4().hex,
        queued_question=question,
        search_subjects=list(subject_ids),
        chat_prompt="",
    )


def pdf_href(tools, source_path, sha, page):
    server = tools.source_server(str(Path(source_path).parent))
    return f"http://127.0.0.1:{server.server_port}/{sha}.pdf#page={page}"


def source_path_for(sha, docs_by_sha):
    doc = docs_by_sha.get(sha)
    return doc["source_path"] if doc else None


def source_line(tools, file, page, sha, docs_by_sha, stale=False, key=""):
    cols = st.columns([4, 1.4])
    text = f"Nguồn: **{safe(file)}** · trang {page}"
    if stale:
        text += " · :orange[nguồn không còn hoạt động]"
    cols[0].markdown(text)
    path = source_path_for(sha, docs_by_sha)
    if path and Path(path).is_file():
        cols[1].link_button("Mở trang nguồn", pdf_href(tools, path, sha, page), width="stretch")


def need_v4(store):
    if is_v4(store):
        return False
    st.warning(
        "Cơ sở dữ liệu đang ở phiên bản 3. Chức năng học tập cần nâng cấp lên v4: "
        "`python -m edu.db migrate --db <đường dẫn DB>` (xem hướng dẫn migration)."
    )
    return True


def docs_index(store):
    docs = library.documents(store)
    return docs, {d["version_sha256"]: d for d in docs}


def subject_picker(store, key, allow_all=True):
    subjects = library.subjects(store)
    names = {s["subject_id"]: s["name"] for s in subjects}
    options = ([None] if allow_all else []) + list(names)
    return st.selectbox(
        "Môn học",
        options,
        key=key,
        format_func=lambda s: "Tất cả môn" if s is None else names[s],
    )


def document_picker(store, subject_id, key):
    docs = library.documents(store, subject_id)
    if not docs:
        st.info("Môn này chưa có tài liệu đang dùng.")
        return None
    ids = [d["version_id"] for d in docs]
    by_id = {d["version_id"]: d for d in docs}
    if st.session_state.get(key) not in ids:
        st.session_state[key] = ids[0]
    chosen = st.selectbox(
        "Tài liệu",
        ids,
        key=key,
        format_func=lambda v: f"{safe(by_id[v]['title'])} · {by_id[v]['page_count']} trang",
    )
    return by_id[chosen]


def page_range_picker(doc, key):
    last = doc["page_count"]
    if last <= 1:
        return (1, 1)
    value = st.session_state.get(key)
    if not value or value[1] > last:
        st.session_state[key] = (1, min(last, 20))
    return st.slider("Khoảng trang", 1, last, key=key)


def generator_caption(report_or_generator):
    generator = report_or_generator.get("generator", report_or_generator)
    if generator.get("kind") != "live":
        st.caption(
            f"⚙️ {generator.get('label')}. Chất lượng câu hỏi hạn chế; "
            "bản dùng AI cần chủ dự án cấp quyền gửi học liệu."
        )
    else:
        st.caption(f"🤖 {generator.get('label')} · kiểm tra tự động, chưa có người duyệt.")


# ---------- Q&A turn actions ----------
def turn_actions(store, settings, question, result, key):
    """Under an answered chat turn: practice from its evidence, or save it as a note."""
    if not is_v4(store) or not result.get("evidence"):
        return
    cols = st.columns(2)
    if cols[0].button("Tạo câu luyện tập từ câu trả lời này", key=f"turn_quiz_{key}"):
        with st.spinner("Đang tạo câu luyện tập từ các đoạn nguồn của câu trả lời…"):
            quiz_id, report = quiz.from_turn(
                store, settings, result, title=f"Luyện tập: {question[:60]}"
            )
        generator_caption(report)
        if quiz_id:
            st.success(f"Đã tạo {report['accepted']}/{report['requested']} câu đạt kiểm tra.")
            st.button(
                "Làm bài ngay",
                key=f"turn_take_{key}",
                on_click=goto,
                args=("Luyện tập",),
                kwargs=dict(active_quiz=quiz_id),
            )
        if report.get("reason"):
            st.info(report["reason"])
    if result.get("status") == "answered" and cols[1].button(
        "Lưu vào ghi chú", key=f"turn_note_{key}"
    ):
        notes.from_answer(store, question, result)
        st.success("Đã lưu vào Ghi chú.")


# ---------- Library ----------
def render_library(store, settings, tools):
    st.title("Thư viện học liệu")
    doc_id = st.session_state.get("lib_doc")
    docs, by_sha = docs_index(store)
    by_version = {d["version_id"]: d for d in docs}
    if doc_id in by_version:
        render_document(store, settings, tools, by_version[doc_id], by_sha)
        return
    if not docs:
        st.info("Chưa có tài liệu nào được công bố. Thêm và duyệt tài liệu ở trang Quản lý.")
        return
    left, right = st.columns([1, 2])
    with left:
        subject = subject_picker(store, "lib_subject")
    with right:
        query = st.text_input("Tìm tài liệu", key="lib_query", placeholder="Tên tài liệu…")
    shown = [
        d
        for d in library.documents(store, subject)
        if query.strip().casefold() in d["title"].casefold()
    ]
    st.caption(f"{len(shown)} tài liệu")
    for row_start in range(0, len(shown), 3):
        for column, doc in zip(st.columns(3), shown[row_start : row_start + 3]):
            with column.container(border=True):
                st.markdown(f"**{safe(doc['title'])}**")
                st.caption(
                    f"{doc['page_count']} trang · {doc['chunks']} đoạn · "
                    f"{REVIEW_LABELS.get(doc['review'], 'Chưa rõ cách duyệt')}"
                )
                st.button(
                    "Mở tài liệu",
                    key=f"open_{doc['version_id']}",
                    on_click=goto,
                    args=("Thư viện",),
                    kwargs=dict(lib_doc=doc["version_id"], lib_page=doc["pages"][0]),
                    width="stretch",
                )


def render_document(store, settings, tools, doc, by_sha):
    st.button("← Danh sách tài liệu", on_click=goto, args=("Thư viện",), kwargs=dict(lib_doc=None))
    st.subheader(safe(doc["title"]))
    if library.quarantine(library.scoped_chunks(store, version_ids=[doc["version_id"]])[1])[1]:
        st.warning(
            "Tài liệu dùng mã chữ cũ (TCVN3) nên chữ trích ra bị lỗi. Bạn vẫn đọc được PDF gốc, "
            "nhưng quiz, tóm tắt và thẻ ghi nhớ không dùng tài liệu này."
        )
    subjects = doc["subject_ids"]
    st.caption(
        f"{doc['file']} · {doc['page_count']} trang · phiên bản {doc['version_sha256'][:12]} · "
        f"{library.SOURCE_STATUS_LABELS[library.source_status(store, doc['version_id'])]}"
    )
    actions = st.columns(4)
    actions[0].button(
        "Tạo đề luyện tập",
        on_click=goto,
        args=("Luyện tập",),
        kwargs=dict(
            practice_tab="new",
            new_subject=subjects[0] if subjects else None,
            new_doc=doc["version_id"],
        ),
        width="stretch",
    )
    page = int(st.session_state.get("lib_page") or 1)
    page = min(max(page, 1), doc["page_count"])
    st.session_state["lib_page"] = page  # clamp before the number_input is created
    actions[1].button(
        "Hỏi AI về trang này",
        on_click=ask_ai,
        args=(f"Trang {page} của tài liệu {doc['title']} trình bày nội dung gì?", subjects),
        width="stretch",
    )
    if Path(doc["source_path"]).is_file():
        actions[2].link_button(
            "Mở PDF",
            pdf_href(tools, doc["source_path"], doc["version_sha256"], page),
            width="stretch",
        )
    read, summarize_tab, cards_tab, search_tab = st.tabs(
        ["Đọc", "Tóm tắt", "Thẻ ghi nhớ", "Tìm trong tài liệu"]
    )
    with read:
        nav = st.columns([1, 2, 1])
        nav[0].button(
            "‹ Trang trước",
            disabled=page <= 1,
            on_click=goto,
            args=("Thư viện",),
            kwargs=dict(lib_page=page - 1),
            width="stretch",
        )
        nav[1].number_input(
            "Trang", 1, doc["page_count"], key="lib_page", label_visibility="collapsed"
        )
        nav[2].button(
            "Trang sau ›",
            disabled=page >= doc["page_count"],
            on_click=goto,
            args=("Thư viện",),
            kwargs=dict(lib_page=page + 1),
            width="stretch",
        )
        image, text = st.columns([3, 2])
        with image:
            try:
                st.image(
                    tools.page_thumbnail(doc["source_path"], page, 900),
                    caption=f"Trang {page}",
                    width="stretch",
                )
            except Exception:
                st.info("Không mở được tệp PDF gốc của trang này.")
        with text:
            rows = library.page_chunks(store, doc["version_id"], page)
            if not rows:
                st.info("Trang này không có nội dung chữ trong kho (trang ảnh, bìa hoặc đã loại).")
            for row in rows:
                note = tools.origin_note(row.get("text_origin"))
                if note:
                    (st.warning if note[0] == "warning" else st.caption)(note[1])
                st.text(row["text"])
    with summarize_tab:
        render_summary_tool(store, settings, tools, doc)
    with cards_tab:
        render_card_tool(store, settings, doc)
    with search_tab:
        query = st.text_input("Tìm trong tài liệu này", key="lib_doc_query")
        if query.strip():
            rows = retrieval.retrieve(
                store, query, None, "bm25", 8, version_ids=[doc["version_id"]]
            )
            if not rows:
                st.info("Không tìm thấy đoạn nào khớp trong tài liệu này.")
            for n, row in enumerate(rows):
                with st.container(border=True):
                    st.markdown(f"**Trang {row['page']}**")
                    st.text(row["text"][:400])
                    st.button(
                        "Đến trang",
                        key=f"jump_{n}",
                        on_click=goto,
                        args=("Thư viện",),
                        kwargs=dict(lib_page=row["page"]),
                    )


def render_summary_tool(store, settings, tools, doc):
    pages = page_range_picker(doc, "sum_range")
    if st.button("Tóm tắt khoảng trang", key="sum_go", type="primary"):
        try:
            with st.spinner("Đang tóm tắt…"):
                content, hit = summary.summarize(store, settings, doc["version_id"], pages)
            st.session_state["sum_result"] = (content, hit)
        except ValueError as error:
            st.error(f"Không tóm tắt được: {error}")
    stored = st.session_state.get("sum_result")
    if not stored or stored[0]["version_id"] != doc["version_id"]:
        return
    content, hit = stored
    generator_caption(content)
    st.caption(
        f"Trang {content['pages'][0]}–{content['pages'][1]} · có chữ ở "
        f"{content['page_coverage']:.0%} số trang (đây là độ phủ trang, không phải độ đầy đủ)"
        + (" · lấy từ bộ nhớ đệm, không gọi API" if hit else "")
    )
    if content["missing_pages"]:
        st.caption(
            "Trang không có chữ để tóm tắt: " + ", ".join(map(str, content["missing_pages"]))
        )
    for section in content["sections"]:
        for point in section["points"]:
            cited = ", ".join(str(c["page"]) for c in point["citations"])
            st.markdown(f"- {safe(point['text'])} *(tr. {cited})*")
    if st.button("Lưu tóm tắt vào ghi chú", key="sum_save"):
        notes.add(
            store,
            "summary",
            f"Tóm tắt {doc['title']} tr. {content['pages'][0]}–{content['pages'][1]}",
            summary.as_markdown(content),
            [
                dict(
                    file=content["file"],
                    pages=content["pages"],
                    version_sha256=content["version_sha256"],
                )
            ],
        )
        st.success("Đã lưu vào Ghi chú.")


def render_card_tool(store, settings, doc):
    pages = page_range_picker(doc, "card_range")
    n = st.slider("Số thẻ tối đa", 3, 20, 8, key="card_n")
    if st.button("Tạo thẻ ghi nhớ", key="card_go", type="primary"):
        deck, report = flashcards.create(store, settings, doc["version_id"], pages, n)
        generator_caption(report)
        if deck:
            st.success(
                f"Đã tạo {report['accepted']} thẻ trong bộ “{deck}”. "
                "Thẻ mới đã vào hàng đợi Ôn tập."
            )
        if report.get("reason"):
            st.info(report["reason"])


# ---------- Practice ----------
def render_practice(store, settings, tools):
    st.title("Luyện tập")
    if need_v4(store):
        return
    docs, by_sha = docs_index(store)
    active = st.session_state.get("active_quiz")
    if active:
        render_quiz(store, settings, tools, active, by_sha)
        return
    if st.session_state.pop("practice_tab", None) == "new":
        st.session_state["practice_view"] = "Tạo đề mới"  # set before the widget exists
    tab = st.segmented_control(
        "Mục",
        ["Đề của tôi", "Tạo đề mới", "Thẻ ghi nhớ"],
        default="Đề của tôi",
        key="practice_view",
        label_visibility="collapsed",
    )
    if tab == "Tạo đề mới":
        render_new_quiz(store, settings)
    elif tab == "Thẻ ghi nhớ":
        render_decks(store)
    else:
        render_quiz_list(store)


def render_new_quiz(store, settings):
    with st.container(border=True):
        subject = subject_picker(store, "new_subject", allow_all=False)
        doc = document_picker(store, subject, "new_doc")
        if doc is None:
            return
        pages = page_range_picker(doc, "new_range")
        n = st.slider("Số câu", 3, 15, 5, key="new_n")
        if st.button("Tạo đề", type="primary", key="new_go"):
            with st.spinner("Đang tạo và kiểm tra câu hỏi…"):
                quiz_id, report = quiz.generate(
                    store, settings, n, version_ids=[doc["version_id"]], page_range=pages
                )
            st.session_state["new_report"] = (quiz_id, report)
    created = st.session_state.get("new_report")
    if created:
        quiz_id, report = created
        generator_caption(report)
        st.markdown(f"Đã tạo **{report['accepted']}/{report['requested']}** câu đạt kiểm tra.")
        if report.get("reason"):
            st.info(report["reason"])
        if report.get("rejected"):
            st.caption(
                "Câu bị loại theo lý do: "
                + ", ".join(f"{k} ×{v}" for k, v in report["rejected"].items())
            )
        if report.get("missing_pages"):
            st.caption(
                f"{len(report['missing_pages'])} trang trong phạm vi không có chữ "
                "nên không dùng để sinh câu."
            )
        if quiz_id:
            st.button(
                "Làm bài ngay",
                type="primary",
                on_click=goto,
                args=("Luyện tập",),
                kwargs=dict(active_quiz=quiz_id, new_report=None),
            )


def render_quiz_list(store):
    quizzes = quiz.list_quizzes(store)
    if not quizzes:
        st.info(
            "Chưa có đề nào. Chọn “Tạo đề mới”, hoặc mở một tài liệu trong Thư viện, "
            "hoặc tạo câu luyện tập từ một câu trả lời ở trang Hỏi đáp."
        )
        return
    for row in quizzes:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            left.markdown(f"**{safe(row['title'])}**")
            best = f" · điểm cao nhất {row['best']:.0%}" if row["best"] is not None else ""
            origin = "từ hội thoại" if row["origin"] == "chat" else "từ tài liệu"
            left.caption(
                f"{row['accepted_n']} câu · {origin} · {row['attempts']} lần làm{best} · "
                f"{row['generator'].get('label', '')}"
            )
            right.button(
                "Làm bài",
                key=f"take_{row['quiz_id']}",
                on_click=goto,
                args=("Luyện tập",),
                kwargs=dict(active_quiz=row["quiz_id"]),
                width="stretch",
            )


def render_quiz(store, settings, tools, quiz_id, by_sha):
    st.button("← Danh sách đề", on_click=goto, args=("Luyện tập",), kwargs=dict(active_quiz=None))
    title = store.connection.execute(
        "SELECT title FROM quiz_sets WHERE quiz_id=?", (quiz_id,)
    ).fetchone()
    if title is None:
        st.error("Đề không tồn tại.")
        return
    st.subheader(safe(title[0]))
    attempt_id = st.session_state.get(f"attempt_{quiz_id}")
    if attempt_id:
        render_attempt(store, tools, attempt_id, by_sha)
        st.button(
            "Làm lại đề này",
            on_click=goto,
            args=("Luyện tập",),
            kwargs={f"attempt_{quiz_id}": None},
        )
        return
    items = quiz.items(store, quiz_id)  # no answers in the page before submission
    token = st.session_state.setdefault(f"token_{quiz_id}", uuid.uuid4().hex)
    with st.form(f"quiz_{quiz_id}"):
        for n, item in enumerate(items, 1):
            st.markdown(f"**Câu {n}.** {safe(item['question'])}")
            if item["stale"]:
                st.caption(":orange[Nguồn của câu này không còn hoạt động.]")
            st.radio(
                "Chọn đáp án",
                range(len(item["options"])),
                index=None,
                format_func=lambda i, o=item["options"]: f"{'ABCD'[i]}. {safe(o[i])}",
                key=f"ans_{quiz_id}_{item['item_version_id']}",
                label_visibility="collapsed",
            )
        submitted = st.form_submit_button("Nộp bài", type="primary")
    if submitted:
        answers = {
            item["item_version_id"]: st.session_state.get(
                f"ans_{quiz_id}_{item['item_version_id']}"
            )
            for item in items
        }
        attempt_id = quiz.submit(store, quiz_id, token, answers)
        st.session_state[f"attempt_{quiz_id}"] = attempt_id
        st.session_state.pop(f"token_{quiz_id}", None)  # a retake gets a new token
        st.rerun()


def render_attempt(store, tools, attempt_id, by_sha):
    result = quiz.attempt_result(store, attempt_id)
    score, total = result["score"], result["total"]
    st.metric("Kết quả", f"{score}/{total}")
    if total:
        st.caption(f"Đúng {score / total:.0%} số câu. Câu bỏ trống được tính là sai.")
    for n, item in enumerate(result["items"], 1):
        with st.container(border=True):
            mark = "✅" if item["correct"] else "❌"
            st.markdown(f"{mark} **Câu {n}.** {safe(item['question'])}")
            for i, option in enumerate(item["options"]):
                tag = ""
                if i == item["answer_index"]:
                    tag = " — **đáp án đúng**"
                elif i == item["chosen"]:
                    tag = " — bạn chọn"
                st.markdown(f"{'ABCD'[i]}. {safe(option)}{tag}")
            if item["chosen"] is None:
                st.caption("Bạn chưa chọn đáp án cho câu này.")
            st.markdown(f"**Giải thích:** {safe(item['explanation'])}")
            st.caption(f"Trích nguyên văn: «{safe(item['quote'])}»")
            label, color = STATUS_BADGE.get(item["status"], (item["status"], "gray"))
            st.badge(label, color=color)
            source_line(
                tools,
                item["source_file"],
                item["page"],
                item["version_sha256"],
                by_sha,
                item["stale"],
            )
            subject_ids = by_sha.get(item["version_sha256"], {}).get("subject_ids", [])
            st.button(
                "Hỏi AI về câu này",
                key=f"askq_{attempt_id}_{n}",
                on_click=ask_ai,
                args=(f"Giải thích giúp tôi: {item['question']}", subject_ids),
            )


def render_decks(store):
    decks = flashcards.decks(store)
    if not decks:
        st.info("Chưa có bộ thẻ nào. Mở một tài liệu trong Thư viện → tab “Thẻ ghi nhớ”.")
        return
    for deck in decks:
        with st.expander(f"{safe(deck['deck'])} · {deck['cards']} thẻ"):
            for card in flashcards.cards(store, deck["deck"]):
                st.markdown(f"**{safe(card['term'])}** — {safe(card['definition'])}")
                st.caption(
                    f"Trang {card['page']}"
                    + (" · nguồn không còn hoạt động" if card["stale"] else "")
                )


# ---------- Review ----------
def render_review(store, settings, tools):
    st.title("Ôn tập")
    if need_v4(store):
        return
    docs, by_sha = docs_index(store)
    stats = review.summary(store)
    cols = st.columns(4)
    cols[0].metric("Đến hạn hôm nay", stats["due"])
    cols[1].metric("Đang theo dõi", stats["in_review"])
    cols[2].metric("Đã thuộc (hộp 4–5)", stats["boxes"][4] + stats["boxes"][5])
    cols[3].metric("Nguồn đã rút", stats["stale"])
    session, notebook = st.tabs(["Phiên ôn", "Sổ câu sai"])
    with session:
        render_review_session(store, tools, by_sha)
    with notebook:
        render_notebook(store, tools, by_sha)


def render_review_session(store, tools, by_sha):
    session_id = st.session_state.setdefault("review_session", uuid.uuid4().hex)
    done = st.session_state.setdefault("review_done", {})
    early = st.session_state.get("review_early", False)
    pending = [
        e
        for e in review.queue(store, due_only=not early)
        if not e["stale"] and e["ref"] not in done
    ]
    if not pending:
        st.info(
            "Không còn mục nào cần ôn lúc này. Câu sai và thẻ mới vào hàng đợi theo lịch "
            "1, 2, 4, 8, 16 ngày (hộp Leitner 1–5)."
        )
        if not early:
            st.button(
                "Ôn trước hạn", on_click=goto, args=("Ôn tập",), kwargs=dict(review_early=True)
            )
        if done:
            st.button(
                "Bắt đầu phiên mới",
                on_click=goto,
                args=("Ôn tập",),
                kwargs=dict(review_done={}, review_session=uuid.uuid4().hex, review_early=False),
            )
        return
    entry = pending[0]
    st.caption(
        f"Còn {len(pending)} mục · hộp {entry['box']} · "
        + ("câu hỏi" if entry["kind"] == "quiz_item" else "thẻ ghi nhớ")
    )
    key = f"review:{session_id}:{entry['kind']}:{entry['ref']}"
    with st.container(border=True):
        if entry["kind"] == "quiz_item":
            st.markdown(f"**{safe(entry['question'])}**")
            choice = st.radio(
                "Đáp án",
                range(4),
                index=None,
                key=f"rv_{entry['ref']}",
                format_func=lambda i, o=entry["options"]: f"{'ABCD'[i]}. {safe(o[i])}",
                label_visibility="collapsed",
            )
            if st.button("Kiểm tra", type="primary", disabled=choice is None, key=f"rvc_{key}"):
                correct = choice == entry["answer_index"]
                review.record(store, "quiz_item", entry["ref"], correct, key)
                done[entry["ref"]] = correct
                st.session_state["review_last"] = entry
                st.rerun()
        else:
            st.markdown(f"### {safe(entry['term'])}")
            if st.toggle("Lật thẻ", key=f"flip_{entry['ref']}"):
                st.markdown(safe(entry["definition"]))
                st.caption(f"«{safe(entry['quote'])}»")
                remembered, forgot = st.columns(2)
                for column, label, correct in (
                    (remembered, "Nhớ rồi", True),
                    (forgot, "Chưa nhớ", False),
                ):
                    if column.button(label, key=f"{label}_{key}", width="stretch"):
                        review.record(store, "flashcard", entry["ref"], correct, key)
                        done[entry["ref"]] = correct
                        st.rerun()
        source_line(tools, entry["source_file"], entry["page"], entry["version_sha256"], by_sha)
    last = st.session_state.get("review_last")
    if last and last["ref"] in done and last["kind"] == "quiz_item":
        verdict = "Đúng" if done[last["ref"]] else "Chưa đúng"
        st.markdown(
            f"**Câu trước: {verdict}.** Đáp án: {last['options'][last['answer_index']]}. "
            f"{last['explanation']}"
        )


def render_notebook(store, tools, by_sha):
    rows = review.wrong_notebook(store)
    if not rows:
        st.info("Chưa có câu sai nào. Sau khi nộp bài, câu trả lời sai sẽ được ghi vào đây.")
        return
    for n, row in enumerate(rows):
        box = f"hộp {row['box']}" if row["box"] else "chưa xếp lịch"
        due = f" · hạn ôn {row['due_at'][:10]}" if row["due_at"] else ""
        with st.expander(
            f"{row['question'][:110]} — sai {row['wrong']}/{row['answered']} lần · {box}{due}"
        ):
            st.markdown(f"**Đáp án đúng:** {safe(row['options'][row['answer_index']])}")
            st.markdown(f"**Giải thích:** {safe(row['explanation'])}")
            st.caption(f"«{safe(row['quote'])}» · đề: {safe(row['quiz_title'])}")
            source_line(
                tools, row["source_file"], row["page"], row["version_sha256"], by_sha, row["stale"]
            )
            subjects = by_sha.get(row["version_sha256"], {}).get("subject_ids", [])
            st.button(
                "Hỏi AI về câu này",
                key=f"nb_ask_{n}",
                on_click=ask_ai,
                args=(f"Giải thích giúp tôi: {row['question']}", subjects),
            )


# ---------- Progress ----------
def render_progress(store, settings, tools):
    st.title("Tiến độ học tập")
    if need_v4(store):
        return
    learning, cost = st.tabs(["Học tập", "Chi phí AI"])
    with learning:
        stats = review.summary(store)
        cols = st.columns(4)
        cols[0].metric("Lần làm bài", stats["attempts"])
        cols[1].metric("Câu đã trả lời", stats["answered"])
        cols[2].metric(
            "Tỉ lệ đúng",
            f"{stats['correct'] / stats['answered']:.0%}" if stats["answered"] else "—",
        )
        cols[3].metric("Đến hạn ôn", stats["due"])
        rows = review.progress(store)
        if not rows:
            st.info("Chưa có dữ liệu. Tiến độ được tính từ các bài bạn đã nộp, không dùng số mẫu.")
        else:
            table = pd.DataFrame(
                [
                    dict(
                        **{
                            "Tài liệu": r["title"]
                            + ("" if r["active"] else " (không còn hoạt động)")
                        },
                        **{
                            "Câu đã làm": r["answered"],
                            "Đúng": r["correct"],
                            "Tỉ lệ đúng": r["accuracy"],
                            "Trang đã luyện": r["pages_practiced"],
                            "Độ phủ trang": r["coverage"] or 0.0,
                            "Đến hạn ôn": r["due"],
                        },
                    )
                    for r in rows
                ]
            )
            st.dataframe(
                table,
                hide_index=True,
                width="stretch",
                column_config={
                    "Tỉ lệ đúng": st.column_config.ProgressColumn(
                        format="percent", min_value=0, max_value=1
                    ),
                    "Độ phủ trang": st.column_config.ProgressColumn(
                        format="percent", min_value=0, max_value=1
                    ),
                },
            )
            for r in rows:
                with st.expander(f"{safe(r['title'])} · theo khoảng trang"):
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Trang": f"{x['first']}–{x['last']}",
                                    "Đã làm": x["answered"],
                                    "Đúng": x["correct"],
                                }
                                for x in r["ranges"]
                            ]
                        ),
                        hide_index=True,
                        width="stretch",
                    )
    with cost:
        daily = usage.daily(store)
        st.caption(
            "Số token lấy từ sổ ngân sách (đặt trước + đối soát theo usage thật). "
            "Chưa có bảng giá nên không quy đổi ra tiền."
        )
        if not daily:
            st.info("Chưa có yêu cầu AI nào được ghi nhận qua cổng ngân sách.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Ngày (UTC)": d["date_utc"],
                            "Kênh": {"qa": "Hỏi đáp", "product": "Sinh nội dung"}.get(
                                d["channel"], d["channel"]
                            ),
                            "Đã dùng": d["used"],
                            "Trần": d["cap"],
                            "Yêu cầu": d["requests"],
                            "Không rõ usage": d["unknown_usage_count"],
                            "Bị chặn": d["stopped_count"],
                        }
                        for d in daily
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        runs = usage.runs(store)
        if runs:
            st.markdown("**Lượt hỏi đáp theo ngày**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Ngày": r["day"],
                            "Lượt": r["runs"],
                            "Có sổ token": r["with_ledger"],
                            "Token vào": r["chat_input"],
                            "Token ra": r["chat_output"],
                            "Embedding": r["embedding"],
                            "Thiếu usage": r["usage_missing"],
                        }
                        for r in runs
                    ]
                ),
                hide_index=True,
                width="stretch",
            )


# ---------- Notes ----------
def render_notes(store, settings, tools):
    st.title("Ghi chú")
    if need_v4(store):
        return
    with st.expander("Thêm ghi chú"):
        with st.form("note_form", clear_on_submit=True):
            title = st.text_input("Tiêu đề")
            body = st.text_area("Nội dung")
            if st.form_submit_button("Lưu"):
                try:
                    notes.add(store, "manual", title, body)
                    st.success("Đã lưu.")
                except ValueError:
                    st.warning("Cần nhập tiêu đề và nội dung.")
    query = st.text_input("Tìm ghi chú", key="note_query")
    rows = notes.list_notes(store, query)
    if not rows:
        st.info(
            "Chưa có ghi chú. Bạn có thể lưu câu trả lời AI ở trang Hỏi đáp hoặc lưu tóm tắt "
            "trong Thư viện."
        )
    for row in rows:
        with st.container(border=True):
            st.markdown(f"**{safe(row['title'])}**")
            st.caption(f"{notes.KINDS[row['kind']]} · {row['created_at'][:16]}")
            st.markdown(safe(row["body"]))
            if row["sources"]:
                st.caption(
                    "Nguồn: "
                    + "; ".join(
                        f"{s['file']} tr. {s.get('page') or '–'.join(map(str, s.get('pages', [])))}"
                        for s in row["sources"]
                    )
                )
            if st.button("Xóa", key=f"del_{row['note_id']}"):
                notes.delete(store, row["note_id"])
                st.rerun()
