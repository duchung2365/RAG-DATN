"""Local Streamlit application; business logic lives in the shared modules."""

import base64
import json
import hashlib
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
import re
import threading
import time
import uuid

import streamlit as st

from config import ROOT, Settings, has_key
from ingestion import ingest_one, load_pymupdf, register_catalogue, validate_artifact
from edu import chat
from edu.budget import BudgetGate
from edu.db import is_v4
from retrieval import publish_corpus
from storage import Storage
import learning_ui


@st.cache_resource
def source_server(directory):
    """Serve only immutable PDF hashes on loopback, so citations can open a PDF page."""
    directory = Path(directory).resolve()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.split("?", 1)[0].lstrip("/")
            if not re.fullmatch(r"[0-9a-f]{64}\.pdf", name):
                self.send_error(404)
                return
            path = directory / name
            if not path.is_file() or path.is_symlink():
                self.send_error(404)
                return
            payload = path.read_bytes()
            if hashlib.sha256(payload).hexdigest() != name[:-4]:
                self.send_error(409, "Source checksum mismatch")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Disposition", "inline")
            self.send_header("Cache-Control", "private, no-cache")
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


STATUS_LABELS = {
    "registered": "Chưa xử lý",
    "processing": "Đang xử lý",
    "processed": "Đã duyệt",
    "needs_review": "Chờ kiểm tra",
    "failed": "Xử lý chưa thành công",
}
FEEDBACK_LABELS = {
    "helpful": "Hữu ích",
    "wrong_answer": "Nội dung chưa đúng",
    "missing_source": "Thiếu nguồn",
    "citation": "Sai nguồn trích dẫn",
    "scope": "Sai phạm vi môn",
    "missing_document": "Thiếu tài liệu",
    "other": "Góp ý khác",
}
# Answer modes shown in the UI. "Chuẩn" is the default reference path (C); "Tiết kiệm" is the
# research policy W12 (research/RAG_FINAL_RESEARCH_REPORT.md: cheaper, quality not proven equal).
ANSWER_MODES = chat.ANSWER_MODES
STEP_LABELS = {
    "rewrite": "Diễn giải câu hỏi theo các câu trước",
    "expand": "AI viết thêm 2 cách hỏi (tiếng Việt, tiếng Anh)",
    "retrieve_focus": "Tìm theo các cách hỏi và gộp kết quả",
    "select": "AI đọc và chọn tối đa 5 đoạn tốt nhất",
    "coverage": "AI kiểm tra đã đủ thông tin chưa",
    "retrieve_more": "Tìm bổ sung",
    "generate": "AI viết câu trả lời có trích dẫn",
    "repair": "AI viết lại vì trích dẫn chưa đạt",
    "verify": "AI kiểm tra lại câu trả lời",
}
# How a chunk's text came to exist. AI-written or AI-edited text must never look like
# verbatim lecture text, because citations point readers at it as the source.
ORIGIN_NOTES = {
    "assistant_diagram_description": (
        "warning",
        "Mô tả hình do AI biên soạn sau khi xem ảnh, không phải nguyên văn bài giảng.",
    ),
    "ocr_assistant_corrected": (
        "warning",
        "Chữ OCR đã được AI hiệu đính, có thể khác nguyên văn bài giảng.",
    ),
    "ocr_corrected": ("caption", "Chữ OCR đã được người duyệt sửa."),
    "ocr_reviewed": ("caption", "Chữ OCR đã được người duyệt xác nhận."),
    "ocr": ("caption", "Chữ nhận dạng bằng OCR, chưa hiệu đính."),
    "native_reviewed": ("caption", "Chữ gốc của PDF, đã đối chiếu với ảnh nguồn."),
}


def origin_note(origin):
    """Return (kind, text) for a non-native chunk origin, or None for plain PDF text."""
    if not origin or origin == "native":
        return None
    if origin in ORIGIN_NOTES:
        return ORIGIN_NOTES[origin]
    if "assistant" in origin:
        return "warning", "Nội dung có sự tham gia biên soạn của AI, không phải nguyên văn."
    return "caption", "Nội dung không lấy trực tiếp từ lớp chữ của PDF."


def status_label(version, methods):
    """Separate the automatic native-text gate from a person's acceptance."""
    if version["status"] == "processed":
        if methods.get(version["version_id"]) == "automatic":
            return "Đạt kiểm tra tự động"
        return "Đã kiểm tra thủ công"
    return STATUS_LABELS[version["status"]]


def apply_interface_style():
    st.html(Path(__file__).with_name("interface.css"))


def render_overview(store, coverage, management=False):
    active = store.get_snapshot()
    config = active["config"] if active else {}
    stats = [
        ("Môn có tài liệu", sum(bool(row["active_documents"]) for row in coverage)),
        ("Tài liệu đang tra cứu", len(active["versions"]) if active else 0),
        ("Đoạn nội dung", config.get("chunks", 0)),
    ]
    if management:
        # Count versions once: one document can belong to multiple subjects.
        stats.append(
            ("Chờ kiểm tra", sum(v["status"] == "needs_review" for v in store.list_versions()))
        )
    with st.container(key="management_metrics", horizontal=True):
        for label, value in stats:
            st.metric(label, f"{value:,}".replace(",", "."))


def render_feedback(store, result):
    with st.popover("Góp ý"):
        with st.form(f"feedback_{result['run_id']}"):
            kind = st.selectbox(
                "Loại góp ý", list(FEEDBACK_LABELS), format_func=FEEDBACK_LABELS.get
            )
            comment = st.text_area("Nội dung góp ý")
            evidence = st.text_input("Tài liệu, trang hoặc bằng chứng bổ sung (nếu có)")
            if st.form_submit_button("Gửi góp ý"):
                try:
                    store.submit_feedback(result["run_id"], kind, comment, evidence)
                    st.success("Đã nhận góp ý.")
                except ValueError:
                    st.warning("Bạn cần nhập nội dung góp ý.")


THINKING = (
    '<div class="thinking" role="status"><span></span><span></span><span></span>'
    "<em>Đang tìm trong tài liệu…</em></div>"
)


def word_stream(text, seconds=1.0):
    """Reveal an already validated answer word by word; it never streams unchecked model text."""
    words = re.findall(r"\S+\s*", text)
    delay = min(0.025, seconds / max(len(words), 1))
    for word in words:
        yield word
        time.sleep(delay)


def render_results(
    store,
    settings,
    result,
    stream=False,
    question=None,
    can_generate=False,
    answer_mode=None,
    scope=None,
):
    status = result["status"]
    if answer_mode:
        render_steps(result, answer_mode)
    if status == "service_error":
        st.error(result["answer"])
        return
    if status == "citation_rejected":
        st.warning(result["answer"] + " Bạn có thể hỏi lại hoặc mở các trang nguồn bên dưới.")
    if status in ("no_evidence", "insufficient_evidence"):
        st.info(result["answer"])
    elif status == "budget_stop":
        st.warning(result["answer"])
    elif status == "answered":
        if stream:
            st.write_stream(word_stream(result["answer"]))
        else:
            st.write(result["answer"])
    elif status == "retrieved":
        # Search-only turns must not look like an answer that went missing.
        st.markdown(
            '<div class="search-only">Trả lời bằng AI đang tắt nên chỉ hiện các trang liên quan, '
            "chưa có câu trả lời.</div>",
            unsafe_allow_html=True,
        )
        if can_generate and question:
            st.button(
                "Trả lời câu này bằng AI",
                key=f"ask-ai-{result['run_id']}",
                on_click=ask_with_ai,
                args=(question, scope),
                type="primary",
            )
    if not result["evidence"]:
        return
    render_source_pages(settings, result)
    with st.expander(f"Các đoạn tìm được · {len(result['evidence'])} đoạn"):
        for row in result["evidence"]:
            prefix = f"[{row['evidence_id']}] " if status == "answered" else ""
            st.markdown(f"**{prefix}{row['file']} · Trang {row['page']}**")
            note = origin_note(row.get("text_origin"))
            if note:
                (st.warning if note[0] == "warning" else st.caption)(note[1])
            st.text(row["text"])
            st.divider()
    render_feedback(store, result)


def step_tokens(step):
    usage = step.get("usage") or {}
    total = usage.get("total_tokens")
    if type(total) is int:
        return total
    return sum(
        v
        for k, v in usage.items()
        if k in ("prompt_tokens", "completion_tokens") and type(v) is int
    )


def render_steps(result, answer_mode):
    """How this answer was found: a one-line summary and the steps the pipeline recorded."""
    trace = result.get("trace")
    if not trace:
        return
    calls = [step for step in trace if "usage" in step]
    tokens = sum(step_tokens(step) for step in calls)
    seconds = (result.get("latency_ms") or 0) / 1000
    summary = f"Chế độ {answer_mode} · {len(calls)} lần gọi AI · {tokens:,} token".replace(",", ".")
    summary += f" · {seconds:.1f} giây".replace(".", ",")
    with st.expander(summary):
        for number, step in enumerate(trace, 1):
            stage = step.get("stage")
            parts = []
            if stage == "retrieve_focus":
                parts.append(f"{len(step.get('candidate_chunk_ids', []))} đoạn ứng viên")
            if stage == "select" and "selected" in step:
                parts.append(f"giữ {len(step['selected'])} đoạn")
            if stage == "retrieve_more":
                parts.append(f"thêm {len(step.get('new_chunk_ids', []))} đoạn mới")
            if "usage" in step:
                parts.append(f"{step_tokens(step):,} token".replace(",", "."))
            if step.get("latency_ms") is not None:
                parts.append(f"{step['latency_ms'] / 1000:.1f} giây".replace(".", ","))
            label = STEP_LABELS.get(stage, stage or "Bước khác")
            st.markdown(f"{number}. {label}" + (f" — {', '.join(parts)}" if parts else ""))
        st.caption(f"Đưa {len(result.get('evidence') or [])} đoạn cho AI đọc khi viết câu trả lời.")


@st.cache_data(max_entries=512, show_spinner=False)
def page_thumbnail(path, page, width=360):
    """Small JPEG of one source page; the path is content-addressed, so it never goes stale."""
    pymupdf = load_pymupdf()
    with pymupdf.open(path) as document:
        source = document[page - 1]
        zoom = width / source.rect.width
        pixmap = source.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pixmap.tobytes("jpeg", jpg_quality=75)


def render_source_pages(settings, result):
    """One small clickable page preview per cited page, opening the PDF at that page."""
    pages = {}
    # With an answer, preview only the pages it cites; every retrieved passage stays below.
    rows = result.get("citations") if result["status"] == "answered" else None
    for row in rows or result["evidence"]:
        entry = pages.setdefault((row["version"], row["page"]), dict(row=row, ids=[], ai=False))
        entry["ids"].append(row["evidence_id"])
        note = origin_note(row.get("text_origin"))
        entry["ai"] |= bool(note and note[0] == "warning")
    cards = []
    for entry in pages.values():
        row = entry["row"]
        name = escape(row["file"])
        ids = (
            " ".join(f"[{i}]" for i in entry["ids"]) + " " if result["status"] == "answered" else ""
        )
        badge = '<span class="source-badge">Có phần AI mô tả</span>' if entry["ai"] else ""
        meta = (
            f'<span class="source-meta"><span class="source-page">{ids}Trang {row["page"]}</span>'
            f'<span class="source-file" title="{name}">{name}</span>{badge}</span>'
        )
        source = Path(row["source_path"])
        try:
            image = base64.b64encode(page_thumbnail(str(source), row["page"])).decode()
        except Exception:  # A missing or unreadable file must not hide the answer.
            cards.append(
                f'<div class="source-card missing"><span>Không mở được tệp</span>{meta}</div>'
            )
            continue
        server = source_server(str(settings.database.parent / "sources"))
        href = f"http://127.0.0.1:{server.server_port}/{row['version']}.pdf#page={row['page']}"
        cards.append(
            f'<a class="source-card" href="{href}" target="_blank" rel="noopener" '
            f'title="Mở {name} tại trang {row["page"]}">'
            f'<img src="data:image/jpeg;base64,{image}" alt="Trang {row["page"]} của {name}">'
            f"{meta}</a>"
        )
    st.markdown(
        f'<div class="source-label">Nguồn · {len(pages)} trang</div>'
        f'<div class="source-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def render_notebooks(store):
    st.title("Sổ tay theo môn")
    rows = store.coverage()
    with st.container(key="notebook_filters", horizontal=True, vertical_alignment="bottom"):
        query = (
            st.text_input("Tìm môn học", placeholder="Tên hoặc mã học phần", width=420)
            .strip()
            .casefold()
        )
        st.button("Tất cả học liệu", icon=":material/forum:", on_click=open_notebook, args=("",))
    rows = [row for row in rows if query in f"{row['name']} {row['course_code'] or ''}".casefold()]
    if not rows:
        st.info("Không tìm thấy môn học." if query else "Thêm môn và tài liệu trong mục Quản lý.")
        return
    with st.container(key="notebook_cards", horizontal=True):
        for row in rows:
            with st.container(border=True, key=f"course_card_{row['subject_id']}"):
                st.markdown(f"**{learning_ui.safe(row['name'])}**")
                course_code = f"{row['course_code']} · " if row["course_code"] else ""
                st.caption(f"{course_code}{row['active_documents']} tài liệu đã công bố")
                st.button(
                    "Mở sổ tay",
                    key=f"notebook_{row['subject_id']}",
                    on_click=open_notebook,
                    args=(row["subject_id"],),
                    icon=":material/arrow_forward:",
                    width="stretch",
                )
                st.button(
                    "Bổ sung tài liệu",
                    key=f"add_doc_{row['subject_id']}",
                    on_click=learning_ui.goto,
                    args=("Quản lý",),
                    kwargs=dict(
                        management_tab="Nhập tài liệu", add_doc_subjects=[row["subject_id"]]
                    ),
                    icon=":material/upload_file:",
                    type="tertiary",
                    width="stretch",
                )


def open_notebook(subject):
    current = st.session_state.get("notebook_subject", "")
    chats = st.session_state.setdefault("notebook_chats", {})
    chats[current] = st.session_state.get("active_chat", uuid.uuid4().hex)
    learning_ui.goto("Tra cứu", notebook_subject=subject)
    select_chat(chats.get(subject, uuid.uuid4().hex))


def set_source_choice(subject, key=None):
    choices = st.session_state.setdefault("source_choices", {})
    choices[subject] = st.session_state[key] if key else []
    if key is None:
        st.session_state.pop(f"notebook_sources_{subject}", None)


def render_notebook_sources(store, snapshot, subject, labels):
    if subject:
        selected = [subject]
    else:
        previous = st.session_state.get("search_subjects", [])
        st.session_state["search_subjects"] = [key for key in previous if key in labels]
        selected = st.multiselect(
            "Lọc theo môn",
            list(labels),
            format_func=labels.get,
            placeholder="Tất cả môn có tài liệu",
            key="search_subjects",
        )

    docs = {}
    if snapshot:
        for version in snapshot["versions"]:
            subjects = store.document_subject_ids(version["document_id"])
            if not selected or set(selected).intersection(subjects):
                row = store.get_version(version["version_id"])
                docs[row["version_id"]] = Path(row["source_path"]).name
    docs = dict(sorted(docs.items(), key=lambda item: item[1].casefold()))
    st.caption(f"{len(docs)} tài liệu đã công bố")
    versions = None
    if docs:
        selection_key = f"notebook_sources_{subject}"
        choices = st.session_state.setdefault("source_choices", {})
        saved = choices.get(subject, [])
        st.session_state[selection_key] = [key for key in saved if key in docs]
        chosen = st.multiselect(
            "Giới hạn nguồn hỏi đáp",
            list(docs),
            format_func=docs.get,
            placeholder="Tất cả nguồn trong phạm vi môn",
            key=selection_key,
            on_change=set_source_choice,
            args=(subject, selection_key),
        )
        versions = chosen if saved else None
        if saved and not chosen:
            st.warning("Các nguồn đã chọn nằm ngoài phạm vi hiện tại. Hãy chọn lại nguồn.")
            st.button(
                "Dùng tất cả nguồn",
                on_click=set_source_choice,
                args=(subject,),
                width="stretch",
            )
        if not versions:
            with st.expander("Danh sách nguồn"):
                for name in docs.values():
                    st.text(name)
    st.button(
        "Mở thư viện",
        on_click=learning_ui.goto,
        args=("Thư viện",),
        kwargs=dict(lib_doc=None, lib_subject=subject or None),
        width="stretch",
    )
    return selected, versions, docs


def render_study_tools(store, subject, docs):
    if learning_ui.need_v4(store):
        return
    tool_labels = {"Luyện tập": "Đề luyện tập", "Ôn tập": "Ôn tập và thẻ", "Ghi chú": "Ghi chú"}
    if docs:
        source = st.selectbox(
            "Nguồn cho công cụ học",
            list(docs),
            format_func=docs.get,
            key=f"study_source_{subject}",
        )
        for label in ("Tóm tắt", "Thẻ ghi nhớ"):
            st.button(
                label,
                on_click=learning_ui.goto,
                args=("Thư viện",),
                kwargs=dict(lib_doc=source, lib_page=1, lib_subject=subject or None, lib_tab=label),
                width="stretch",
            )
        source_subjects = store.document_subject_ids(store.get_version(source)["document_id"])
        st.button(
            tool_labels.pop("Luyện tập"),
            on_click=learning_ui.goto,
            args=("Luyện tập",),
            kwargs=dict(
                practice_tab="new",
                new_subject=subject or source_subjects[0],
                new_doc=source,
                active_quiz=None,
                new_report=None,
            ),
            width="stretch",
        )
    for page, label in tool_labels.items():
        st.button(label, on_click=learning_ui.goto, args=(page,), width="stretch")


def render_search(store, settings, subjects):
    snapshot = store.get_snapshot()
    active_subjects = {r["subject_id"] for r in store.coverage() if r["active_documents"]}
    labels = {s["subject_id"]: s["name"] for s in subjects if s["subject_id"] in active_subjects}
    all_subjects = {s["subject_id"]: s["name"] for s in subjects}
    subject = st.session_state.get("notebook_subject", "")
    subject = subject if subject in all_subjects else ""
    st.title(learning_ui.safe(all_subjects[subject]) if subject else "Hỏi đáp học liệu")
    if subject:
        st.button("Tất cả học liệu", on_click=open_notebook, args=("",), icon=":material/forum:")
    with st.container(key="notebook_layout"):
        side, main = st.columns([1, 3], gap="medium")
        with side.container(key="notebook_sidebar"):
            st.button(
                "Cuộc trò chuyện mới", on_click=new_chat, width="stretch", icon=":material/add:"
            )
            with st.expander("Lịch sử trò chuyện", icon=":material/history:"):
                history_slot = st.container()
            with st.expander("Nguồn", icon=":material/folder_open:"):
                selected, source_versions, docs = render_notebook_sources(
                    store, snapshot, subject, labels
                )
            count = len(docs) if source_versions is None else len(source_versions)
            st.caption(f"{count} nguồn đang dùng để trả lời")
            with st.expander("Công cụ học", icon=":material/school:"):
                render_study_tools(
                    store,
                    subject,
                    {key: docs[key] for key in source_versions}
                    if source_versions is not None
                    else docs,
                )
        with main.container(border=True, key="notebook_chat"):
            render_notebook_chat(
                store, settings, snapshot, subject, selected, source_versions, docs, history_slot
            )


def render_notebook_chat(
    store, settings, snapshot, subject, selected, source_versions, docs, history_slot
):
    ready = bool(docs and snapshot and snapshot["config"]["chunks"] and source_versions != [])
    persist = is_v4(store)  # v3 databases keep the old in-session history
    conversations = st.session_state.setdefault("conversations", {})
    chat_id = st.session_state.setdefault("active_chat", uuid.uuid4().hex)
    turns = chat.load_turns(store, chat_id) if persist else conversations.setdefault(chat_id, [])
    generation_ready = has_key("openai" if settings.generation_provider == "openai" else "deepseek")
    dense_ready = bool(snapshot and snapshot["config"]["dense"] and has_key("openai"))
    with st.container(key="chat_tools", horizontal=True, vertical_alignment="center", gap="medium"):
        if not generation_ready:
            st.session_state["chat_ai_enabled"] = False
        enabled = st.toggle(
            "Trả lời bằng AI",
            value=generation_ready,
            disabled=not generation_ready,
            key="chat_ai_enabled",
            help=(
                "Tự tìm tài liệu, dùng câu hỏi trước và tổng hợp câu trả lời. Có thể phát sinh phí API."
                if generation_ready
                else f"Chưa có khóa {settings.generation_provider.title()} trong môi trường chạy ứng dụng."
            ),
        )
        mode_label = st.segmented_control(
            "Chế độ trả lời",
            list(ANSWER_MODES),
            default="Chuẩn",
            required=True,
            key="answer_mode",
            label_visibility="collapsed",
            disabled=not (enabled and generation_ready),
            help=(
                "Chuẩn: tìm kỹ, AI chọn và kiểm tra tài liệu (mặc định, Policy C). "
                "Tiết kiệm (thử nghiệm): lấy thẳng 12 đoạn đầu, ít lần gọi AI hơn, khoảng 1/3 token. "
                "Nghiên cứu held-out chưa kết luận được chất lượng ngang Chuẩn và độ trễ p95 cao hơn."
            ),
        )
    generate = bool(enabled and generation_ready)
    method = "hybrid" if generate and dense_ready else "bm25"
    mode_label = (mode_label or "Chuẩn") if generate else None
    if not generation_ready:
        st.caption(
            f"AI chưa sẵn sàng: thiếu khóa {settings.generation_provider.title()}. Hiện chỉ tìm tài liệu."
        )
    elif generate and persist:
        quota = BudgetGate(store, "qa").usage()
        st.caption(
            f"Ngân sách AI hôm nay: đã dùng {quota['used']:,} / {quota['cap']:,} token.".replace(
                ",", "."
            )
        )
    elif generate:
        st.caption("Cơ sở dữ liệu chưa nâng cấp v4: chưa có trần ngân sách theo ngày.")
    workspace = st.container(key="search_workspace")
    with workspace:
        for n, turn in enumerate(turns):
            with st.chat_message("user"):
                st.write(turn["question"])
            with st.chat_message("assistant"):
                render_results(
                    store,
                    settings,
                    turn["result"],
                    question=turn["question"],
                    can_generate=generation_ready,
                    answer_mode=turn.get("answer_mode"),
                    scope=turn.get("scope"),
                )
                learning_ui.turn_actions(
                    store,
                    settings,
                    turn["question"],
                    turn["result"],
                    f"{chat_id}_{n}",
                )
        suggestions = st.empty()
        if not turns and ready and not (subject or selected or source_versions):
            examples = [
                "Thuật toán Dijkstra cần điều kiện gì?",
                "Khóa chính và khóa ngoại khác nhau thế nào?",
                "Compiler và interpreter khác nhau thế nào?",
            ]
            with suggestions.container(key="chat_suggestions"):
                for example in examples:
                    st.button(
                        example,
                        on_click=select_search_example,
                        args=(example,),
                        use_container_width=True,
                    )
    if not ready:
        st.info("Chưa có nguồn trong phạm vi này. Đổi bộ lọc hoặc mở Quản lý để thêm tài liệu.")
    typed = st.chat_input("Hỏi về tài liệu…", key="chat_prompt", disabled=not ready)
    queued = st.session_state.pop("queued_question", None)
    versions = st.session_state.pop("queued_versions", None)
    retry_scope = st.session_state.pop("queued_scope", None)
    question = typed or queued
    if typed or versions is None:
        versions = source_versions
    if not typed and retry_scope is not None:
        selected = retry_scope["subjects"] if isinstance(retry_scope, dict) else retry_scope
        versions = retry_scope.get("versions") if isinstance(retry_scope, dict) else None
    active_versions = {row["version_id"] for row in snapshot["versions"]} if snapshot else set()
    valid_scope = not versions or set(versions) <= active_versions
    if question and not valid_scope:
        st.warning("Có nguồn đã rời kho học liệu. Chọn lại nguồn rồi gửi câu hỏi.")
    if ready and valid_scope and question and question.strip():
        question = question.strip()
        # Answer in place: the question appears at once and the page is not rebuilt afterwards.
        suggestions.empty()
        scope = sorted(selected)
        if subject or versions:
            scope = dict(notebook=subject, subjects=scope, versions=sorted(versions or []))
        with workspace:
            with st.chat_message("user"):
                st.write(question)
            with st.chat_message("assistant"):
                thinking = st.empty()
                thinking.markdown(THINKING, unsafe_allow_html=True)
                result = chat.ask(
                    store,
                    settings,
                    question,
                    selected or None,
                    generate,
                    method,
                    mode_label,
                    snapshot["snapshot_id"],
                    chat.recent_history(turns, scope, question),
                    version_ids=versions,
                )
                thinking.empty()
                render_results(
                    store,
                    settings,
                    result,
                    stream=True,
                    question=question,
                    can_generate=generation_ready,
                    answer_mode=mode_label,
                    scope=scope,
                )
        turn_index = len(turns)
        if persist:
            chat.save_turn(store, chat_id, question, scope, mode_label, result)
        else:
            turns.append(
                dict(question=question, result=result, scope=scope, answer_mode=mode_label)
            )
            conversations[chat_id] = conversations.pop(chat_id)
        st.session_state["result"] = result
        with workspace:
            learning_ui.turn_actions(store, settings, question, result, f"{chat_id}_{turn_index}")
    if persist:
        history = [
            (r["conversation_id"], r["title"])
            for r in chat.list_conversations(store, notebook_id=subject)
        ]
    else:
        history = [
            (key, rows[0]["question"])
            for key, rows in reversed(list(conversations.items()))
            if rows
            and (rows[0]["scope"].get("notebook", "") if isinstance(rows[0]["scope"], dict) else "")
            == subject
        ]
    if history:
        with history_slot:
            for key, title in history[:20]:
                st.button(
                    title[:45],
                    key=f"history_{key}",
                    on_click=select_chat,
                    args=(key,),
                    use_container_width=True,
                    type="primary" if key == chat_id else "secondary",
                )
    else:
        history_slot.caption("Chưa có cuộc trò chuyện.")


def ask_with_ai(question, scope):
    """Re-ask a search-only turn with AI on, as a new turn of the same conversation."""
    st.session_state["chat_ai_enabled"] = True
    st.session_state["queued_question"] = question
    st.session_state["queued_scope"] = scope


def select_search_example(question):
    st.session_state["chat_prompt"] = question


def select_chat(chat_id):
    st.session_state["active_chat"] = chat_id
    st.session_state["chat_prompt"] = ""
    st.session_state.pop("result", None)


def new_chat():
    select_chat(uuid.uuid4().hex)


def save_upload(store, upload):
    """Keep an uploaded PDF under runtime/uploads; datamonhoc/ stays read-only originals."""
    data = upload.getvalue()
    if not data.startswith(b"%PDF"):
        st.error("Tệp tải lên không phải PDF hợp lệ.")
        return None
    folder = store.path.parent / "uploads"
    folder.mkdir(exist_ok=True)
    name = Path(upload.name).name  # strip any client-sent directory parts
    path = folder / name
    if path.exists() and path.read_bytes() != data:
        path = folder / f"{hashlib.sha256(data).hexdigest()[:8]}_{name}"
    if not path.exists():
        path.write_bytes(data)
    return path


def render_add_document(store, labels):
    with st.expander("Thêm tài liệu", expanded=True):
        if not labels:
            st.info("Cần có môn học trước khi thêm tài liệu.")
        else:
            # A subject preset from "Bổ sung tài liệu" on a notebook card; drop stale ids.
            preset = [s for s in st.session_state.get("add_doc_subjects", []) if s in labels]
            st.session_state["add_doc_subjects"] = preset
            selected = st.multiselect(
                "Môn của tài liệu",
                list(labels),
                format_func=labels.get,
                key="add_doc_subjects",
                help="Chọn môn đã có để bổ sung tài liệu cho môn đó; có thể chọn nhiều môn.",
            )
            origin = st.radio(
                "Nguồn tệp", ["Tải lên từ máy", "Chọn trong kho có sẵn"], horizontal=True
            )
            source = None
            if origin == "Tải lên từ máy":
                upload = st.file_uploader("Tệp PDF", type=["pdf"])
                if upload is not None:
                    source = save_upload(store, upload)
            else:
                sources = sorted((ROOT / "datamonhoc").rglob("*.pdf"))
                source = st.selectbox(
                    "Tệp PDF",
                    sources,
                    format_func=lambda p: p.relative_to(ROOT / "datamonhoc").as_posix(),
                )
            layouts = {
                "page-text": "Một trang hoặc một slide",
                "slides-2x2": "Bốn slide trên một trang",
            }
            layout = st.selectbox("Bố cục tài liệu", list(layouts), format_func=layouts.get)
            auto_ocr = st.checkbox("Tự đọc chữ trong ảnh bằng OCR", value=True)
            if st.button("Thêm vào kho chờ kiểm tra", disabled=not (selected and source)):
                try:
                    with st.spinner("Đang đọc tài liệu và nhận dạng chữ nếu cần…"):
                        ingest_one(
                            store, source, selected, layout, ocr="auto" if auto_ocr else "off"
                        )
                    st.success("Đã xử lý tài liệu. Kiểm tra nội dung trước khi duyệt.")
                    st.rerun()
                except (ValueError, OSError, RuntimeError) as error:
                    st.error(str(error))
    with st.expander("Thêm môn học"):
        with st.form("subject"):
            name = st.text_input("Tên môn")
            code = st.text_input("Mã học phần (nếu có)")
            if st.form_submit_button("Thêm môn"):
                try:
                    store.add_subject(name, course_code=code or None)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        if st.button("Nhập danh mục từ thư mục học liệu"):
            register_catalogue(store)
            st.rerun()


def render_document_review(store, versions):
    eligible = [v for v in versions if v["status"] in ("needs_review", "processed")]
    if not eligible:
        st.info("Chưa có tài liệu đã xử lý. Thêm PDF tại mục Nhập tài liệu để bắt đầu.")
        return
    eligible.sort(key=lambda v: v["status"] != "needs_review")
    methods = store.review_methods()
    with st.expander("Kiểm tra và duyệt tài liệu", expanded=True):
        filter_column, keyword_column = st.columns([1, 2])
        with filter_column:
            review_filter = st.radio(
                "Hiển thị tài liệu",
                ["Chờ kiểm tra", "Tất cả"],
                index=0 if any(v["status"] == "needs_review" for v in eligible) else 1,
                horizontal=True,
                key="review_filter",
            )
        with keyword_column:
            keyword = st.text_input("Tìm tài liệu để duyệt", placeholder="Nhập một phần tên PDF…")
        eligible = [
            v
            for v in eligible
            if (review_filter == "Tất cả" or v["status"] == "needs_review")
            and keyword.casefold() in Path(v["source_path"]).name.casefold()
        ]
        if not eligible:
            st.info("Không có tài liệu phù hợp với bộ lọc.")
            return
        choice = st.selectbox(
            "Tài liệu cần kiểm tra",
            eligible,
            format_func=lambda v: f"{Path(v['source_path']).name} · {status_label(v, methods)}",
        )
        artifact = store.artifact_for(choice["version_id"])
        summary = json.loads((artifact / "summary.json").read_text(encoding="utf-8"))
        st.markdown(
            f'<div class="section-label">{escape(Path(choice["source_path"]).name)}</div>',
            unsafe_allow_html=True,
        )
        st.caption(f"{summary['pages']} trang · {summary['chunks']} đoạn nội dung")
        if choice["status"] == "needs_review" and not summary.get("reviewed_import"):
            if st.button("Đọc lại với OCR tự động"):
                try:
                    with st.spinner("Đang nhận dạng chữ…"):
                        ingest_one(
                            store,
                            Path(choice["immutable_path"]),
                            store.document_subject_ids(choice["document_id"]),
                            summary["layout"],
                        )
                    st.rerun()
                except (ValueError, RuntimeError, OSError) as error:
                    st.error(str(error))
        pending = 0
        if summary.get("ocr_enabled"):
            from ingestion import load_pymupdf, review_ocr_region

            with (artifact / "regions.jsonl").open(encoding="utf-8") as stream:
                ocr_rows = [
                    r
                    for line in stream
                    if (r := json.loads(line)).get("text_origin", "").startswith("ocr")
                    and r.get("version_id") == choice["version_id"]
                ]
            pending = sum(r.get("review_status") == "pending" for r in ocr_rows)
            resolved = sum(r.get("review_status") in ("accepted", "excluded") for r in ocr_rows)
            st.progress(
                resolved / max(len(ocr_rows), 1),
                text=f"{resolved}/{len(ocr_rows)} vùng đã được xác nhận hoặc loại",
            )
            st.info(
                f"OCR: {len(ocr_rows)} vùng, {pending} vùng cần đối chiếu. "
                "Bộ lọc chỉ gợi ý rủi ro; cần xem mẫu trước khi duyệt cả tài liệu."
            )
            show_all = st.checkbox("Xem cả vùng OCR chưa bị đánh dấu")
            queue = (
                ocr_rows
                if show_all
                else [r for r in ocr_rows if r.get("review_status") == "pending"]
            )
            if queue:
                row = st.selectbox(
                    "Vùng OCR cần xem",
                    queue,
                    format_func=lambda r: f"Trang {r['page']} · {r['text'][:65]}",
                )
                risk_labels = {
                    "short_text_or_diagram_labels": "chữ ngắn hoặc nhãn hình",
                    "code_or_mathematical_symbols": "mã hoặc ký hiệu toán",
                    "unrecognized_characters": "ký tự chưa nhận dạng được",
                    "diagram_table_or_vector_content": "sơ đồ, bảng hoặc nét vẽ",
                }
                st.caption(
                    "Dấu hiệu cần kiểm tra: "
                    + ", ".join(
                        risk_labels.get(item, item) for item in row.get("review_reasons", [])
                    )
                )
                source_column, edit_column = st.columns([1, 1], gap="large")
                with source_column:
                    st.markdown("**1. Đối chiếu ảnh nguồn**")
                    with load_pymupdf().open(row["source_path"]) as doc:
                        image = doc[row["page"] - 1].get_pixmap(
                            clip=load_pymupdf().Rect(row["bbox"]), dpi=160
                        )
                        st.image(image.tobytes("png"), caption=f"Nguồn trang {row['page']}")
                    st.caption("Chỉ giữ nội dung nhìn rõ; mã, dấu và nhãn hình cần khớp với nguồn.")
                with edit_column:
                    st.markdown("**2. Kiểm tra và lưu quyết định**")
                    edited = st.text_area(
                        "Chữ nhận dạng — sửa khi đối chiếu nguồn",
                        value=row["text"],
                        height=220,
                        key=f"ocr_text_{artifact.name}_{row['page']}_{row['region']}",
                    )
                    note = st.text_input(
                        "Ghi chú đối chiếu vùng OCR", key=f"ocr_note_{artifact.name}"
                    )
                    accept = st.button(
                        "Xác nhận chữ của vùng",
                        type="primary",
                        disabled=not note.strip() or not edited.strip(),
                        use_container_width=True,
                    )
                    exclude = st.button(
                        "Loại vùng khỏi tra cứu",
                        disabled=not note.strip(),
                        use_container_width=True,
                    )
                if accept or exclude:
                    try:
                        review_ocr_region(
                            store,
                            choice["version_id"],
                            row["page"],
                            row["region"],
                            edited,
                            note,
                            exclude,
                        )
                        st.rerun()
                    except (ValueError, OSError) as error:
                        st.error(str(error))
        with (artifact / "chunks.jsonl").open(encoding="utf-8") as stream:
            samples = [json.loads(line) for _, line in zip(range(3), stream)]
        if not samples:
            st.info("Chưa đọc được nội dung chữ. Tài liệu cần được kiểm tra lại.")
        with st.expander("Xem mẫu nội dung sau xử lý"):
            for row in samples:
                st.caption(f"Trang {row['page']}")
                st.text(row["text"])
        if st.button("Kiểm tra dữ liệu với nguồn"):
            check = validate_artifact(artifact)
            if check["errors"]:
                st.error("Dữ liệu chưa khớp nguồn. Cần xử lý lại trước khi duyệt.")
            else:
                st.success("Đường dẫn nguồn và vị trí các đoạn đều khớp.")
        st.divider()
        st.markdown("**3. Duyệt toàn bộ tài liệu**")
        if pending:
            st.caption(f"Cần xử lý {pending} vùng được đánh dấu trước khi duyệt.")
        else:
            st.caption(
                "Xem mẫu nội dung và ghi nhận xét trước khi duyệt. Tài liệu đã duyệt mới có thể đưa vào tra cứu."
            )
        reason = st.text_input("Nhận xét sau khi kiểm tra", key=f"document_reason_{artifact.name}")
        if st.button("Duyệt tài liệu", disabled=not reason.strip() or not samples or pending > 0):
            try:
                store.review_version(choice["version_id"], True, reason)
                st.rerun()
            except (ValueError, OSError) as error:
                st.error(str(error))
        approved = store.artifact_approved(choice["version_id"], artifact)
        if approved:
            active_dense = bool((store.get_snapshot() or {}).get("config", {}).get("dense"))
            dense = active_dense
            if has_key("openai"):
                dense = st.checkbox(
                    "Bổ sung tìm kiếm theo ý nghĩa",
                    value=active_dense,
                    help="Tạo chỉ mục mới bằng OpenAI; gửi nội dung tài liệu tới dịch vụ và có phí.",
                )
            elif active_dense:
                st.warning(
                    "Cần cấu hình khóa OpenAI để cập nhật chỉ mục tìm kiếm theo ý nghĩa đang dùng."
                )
            if st.button(
                "Đưa vào tra cứu", type="primary", disabled=active_dense and not has_key("openai")
            ):
                try:
                    publish_corpus(store, [choice["version_id"]], with_dense=dense)
                    st.success("Đã đưa tài liệu vào kho tra cứu.")
                    st.rerun()
                except (ValueError, RuntimeError, OSError) as error:
                    st.error(str(error))


def render_feedback_review(store):
    with st.expander("Xem và duyệt góp ý"):
        items = store.list_feedback()
        pending = [f for f in items if f["status"] == "pending"]
        if not items:
            st.caption("Chưa có góp ý.")
        elif not pending:
            st.caption("Không có góp ý đang chờ duyệt.")
        if pending:
            item = st.selectbox(
                "Góp ý chờ duyệt",
                pending,
                format_func=lambda f: (
                    f"{FEEDBACK_LABELS.get(f['category'], 'Góp ý')}: {f['comment'][:80]}"
                ),
            )
            st.write(item["comment"])
            if item["evidence"]:
                st.write(item["evidence"])
            decision = st.radio("Quyết định", ["Chấp nhận", "Từ chối"], key="feedback_decision")
            reason = st.text_input("Lý do quyết định")
            if st.button("Lưu quyết định", disabled=not reason.strip()):
                try:
                    store.review_feedback(item["feedback_id"], decision == "Chấp nhận", reason)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        if items:
            status = {"pending": "Chờ duyệt", "accepted": "Đã chấp nhận", "rejected": "Đã từ chối"}
            st.dataframe(
                [{"Góp ý": f["comment"], "Trạng thái": status[f["status"]]} for f in items],
                hide_index=True,
                width="stretch",
            )


def render_management(store, subjects):
    labels = {s["subject_id"]: s["name"] for s in subjects}
    coverage = store.coverage()
    render_overview(store, coverage, management=True)
    versions = store.list_versions()
    library, upload, review, feedback = st.tabs(
        ["Kho học liệu", "Nhập tài liệu", "Duyệt & OCR", "Góp ý"],
        key="management_tab",
        on_change="rerun",
    )
    with library:
        st.subheader("Danh sách tài liệu")
        with st.container(key="management_filters", horizontal=True):
            keyword = st.text_input("Tìm theo tên tài liệu", placeholder="Tên tệp PDF…")
            selected = st.selectbox(
                "Lọc theo môn", [None, *labels], format_func=lambda s: labels.get(s, "Tất cả môn")
            )
            status = st.selectbox(
                "Trạng thái tài liệu",
                [None, *STATUS_LABELS],
                format_func=lambda value: STATUS_LABELS.get(value, "Tất cả trạng thái"),
            )
        memberships = {
            v["document_id"]: store.document_subject_ids(v["document_id"]) for v in versions
        }
        filtered = [
            v
            for v in versions
            if (selected is None or selected in memberships[v["document_id"]])
            and (status is None or v["status"] == status)
            and keyword.casefold() in Path(v["source_path"]).name.casefold()
        ]
        active = store.get_snapshot()
        active_ids = {v["version_id"] for v in active["versions"]} if active else set()
        methods = store.review_methods()
        st.caption(f"Hiển thị {len(filtered)}/{len(versions)} tài liệu")
        if filtered:
            st.dataframe(
                [
                    {
                        "Tài liệu": Path(v["source_path"]).name,
                        "Môn học": ", ".join(
                            labels.get(s, s) for s in memberships[v["document_id"]]
                        ),
                        "Trạng thái": status_label(v, methods),
                        "Tra cứu": "Đang sử dụng"
                        if v["version_id"] in active_ids
                        else "Chưa công bố",
                    }
                    for v in filtered
                ],
                hide_index=True,
                width="stretch",
                height=350,
            )
        else:
            st.info("Không có tài liệu khớp bộ lọc. Thử đổi môn, trạng thái hoặc tên tìm kiếm.")
        with st.expander("Tổng quan theo môn", icon=":material/bar_chart:"):
            st.dataframe(
                [
                    {
                        "Môn học": r["name"],
                        "Tài liệu": r["documents"],
                        "Đang tra cứu": r["active_documents"],
                        "Chờ kiểm tra": r["needs_review"],
                    }
                    for r in coverage
                ],
                hide_index=True,
                width="stretch",
                height=280,
            )
        if active and active["versions"]:
            with st.expander("Rút tài liệu khỏi tra cứu"):
                docs = {
                    r["document_id"]: store.get_version(r["version_id"]) for r in active["versions"]
                }
                doc = st.selectbox(
                    "Tài liệu đang tra cứu",
                    list(docs),
                    format_func=lambda d: Path(docs[d]["source_path"]).name,
                )
                reason = st.text_input("Lý do rút tài liệu")
                needs_key = bool(active["config"].get("dense")) and not has_key("openai")
                st.caption(
                    "Tài liệu sẽ ngừng xuất hiện trong lượt tra cứu mới; nguồn và lịch sử được giữ lại."
                )
                if needs_key:
                    st.warning(
                        "Cần khóa OpenAI để cập nhật chỉ mục tìm kiếm theo ý nghĩa đang dùng."
                    )
                if st.button("Rút khỏi tra cứu", disabled=not reason.strip() or needs_key):
                    try:
                        publish_corpus(
                            store,
                            remove_document=doc,
                            reason=reason,
                            with_dense=bool(active["config"].get("dense")),
                        )
                        st.rerun()
                    except (ValueError, RuntimeError, OSError) as error:
                        st.error(str(error))
    with upload:
        st.subheader("Bổ sung học liệu")
        render_add_document(store, labels)
    with review:
        st.subheader("Hàng đợi kiểm tra")
        render_document_review(store, versions)
    with feedback:
        st.subheader("Góp ý từ người học")
        render_feedback_review(store)


LEARNING_PAGES = {
    "Thư viện": learning_ui.render_library,
    "Luyện tập": learning_ui.render_practice,
    "Ôn tập": learning_ui.render_review,
    "Tiến độ": learning_ui.render_progress,
    "Ghi chú": learning_ui.render_notes,
}
PAGES = ["Tra cứu", "Sổ tay theo môn", *LEARNING_PAGES, "Quản lý"]
NAV_ICONS = {
    "Tra cứu": "forum",
    "Sổ tay theo môn": "menu_book",
    "Thư viện": "local_library",
    "Luyện tập": "quiz",
    "Ôn tập": "replay",
    "Tiến độ": "insights",
    "Ghi chú": "edit_note",
    "Quản lý": "settings",
}


def nav_label(page):
    name = "Hỏi đáp" if page == "Tra cứu" else page
    return f":material/{NAV_ICONS[page]}: {name}"


def set_navigation(compact):
    st.session_state["navigation_compact"] = compact


def render_navigation():
    compact = st.session_state.get("navigation_compact")
    state_class = {None: "nav-auto", True: "nav-compact", False: "nav-expanded"}[compact]
    with st.sidebar:
        with st.container(key="app_navigation"):
            st.markdown(
                f'<div class="brand {state_class}"><span class="brand-mark">E</span>'
                '<span class="brand-name">EduRAG<small>Sổ tay học liệu</small></span></div>',
                unsafe_allow_html=True,
            )
            st.button(
                "Thu gọn",
                icon=":material/left_panel_close:",
                help="Thu gọn thanh điều hướng",
                key="nav_close",
                on_click=set_navigation,
                args=(True,),
                width="content",
            )
            st.button(
                "Mở rộng",
                icon=":material/left_panel_open:",
                help="Mở rộng thanh điều hướng",
                key="nav_open",
                on_click=set_navigation,
                args=(False,),
                width="stretch",
            )
            return st.radio(
                "Trang",
                PAGES,
                format_func=nav_label,
                label_visibility="collapsed",
                key="page",
            )


def main():
    st.set_page_config(
        page_title="EduRAG · Sổ tay học liệu",
        page_icon="📚",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_interface_style()
    settings = Settings.from_env()
    page = render_navigation()
    with Storage(settings.database) as store:
        subjects = store.list_subjects()
        if page == "Tra cứu":
            render_search(store, settings, subjects)
        elif page == "Sổ tay theo môn":
            render_notebooks(store)
        elif page in LEARNING_PAGES:
            tools = SimpleNamespace(
                source_server=source_server, page_thumbnail=page_thumbnail, origin_note=origin_note
            )
            LEARNING_PAGES[page](store, settings, tools)
        else:
            st.title("Quản lý học liệu")
            render_management(store, subjects)


if __name__ == "__main__":
    main()
