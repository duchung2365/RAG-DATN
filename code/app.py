"""Local Streamlit application; business logic lives in the shared modules."""

import base64
import json
import hashlib
import math
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
import re
import threading
import time
import uuid

import altair as alt
import pandas as pd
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
    st.markdown(
        """<style>
        [data-testid="stAppDeployButton"], [data-testid="stSkillsNudgeAnchor"],
        [data-testid="stStatusWidget"], footer {
            display: none !important;
        }
        /* Streamlit dims everything while a script reruns; keep the page steady instead. */
        [data-stale="true"], .stale-element { opacity: 1 !important; transition: none !important; }
        html { scroll-behavior: smooth; }
        .stApp button { transition: background-color .18s ease, border-color .18s ease,
            color .18s ease, box-shadow .18s ease, transform .18s ease; }
        .stApp { color: #292b44;
            font-family: "Segoe UI", Arial, sans-serif;
            background: radial-gradient(ellipse at 86% 8%, #d9e6ff 0, transparent 48%),
                        radial-gradient(ellipse at 24% 70%, #e1dcfa 0, transparent 52%),
                        linear-gradient(135deg, #f4f5ff, #edf3fc 55%, #f4effb);
            background-attachment: fixed; }
        .stApp h1, .stApp h2, .stApp h3, .stApp h4,
        .stApp input, .stApp textarea, .stApp button,
        .stApp [data-testid="stMarkdownContainer"],
        .stApp [data-testid="stWidgetLabel"], .stApp [data-baseweb="select"],
        .stApp [data-testid="stMetric"] {
            font-family: "Segoe UI", Arial, sans-serif !important;
            letter-spacing: normal;
        }
        [data-testid="stHeader"] { background: transparent; }
        [data-testid="stMainBlockContainer"] { max-width: 1320px; padding: 1.8rem 3rem 4rem; }
        [data-testid="stSidebar"] { background: #f4f5ffad; border-right: 1px solid #ffffffb3;
            backdrop-filter: blur(24px); }
        [data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: 1rem; }
        [data-testid="stSidebar"] [data-testid="stRadio"] { margin-top: .6rem; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label {
            padding: .8rem 1rem; border-radius: 12px; margin-bottom: .5rem; width: 100%;
            color: #5c617f; border: 1px solid transparent;
            transition: background-color .18s ease, border-color .18s ease, color .18s ease;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background: #ffffffb3; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
            background: #e3e4ff; border: 1px solid #d1d4ff; color: #4b46c7;
        }
        [data-testid="stSidebar"] hr { border-color: #dfe2f0; }
        .brand { font-size: 1.35rem; font-weight: 600; color: #31314f; padding: .4rem 0; }
        .brand-mark { display: inline-grid; place-items: center; width: 34px; height: 36px;
            border-radius: 11px; background: linear-gradient(145deg, #8aaaff, #6856df);
            color: white; margin-right: .5rem; box-shadow: 0 5px 16px #695ce32b; }
        .library-summary { background: #ffffff99; border: 1px solid #ffffff; border-radius: 15px;
            padding: 1rem; margin-top: .6rem; font-size: .82rem; color: #676d8a; line-height: 2; }
        .library-summary strong { color: #46477b; font-weight: 650; }
        h1 { font-size: 2.15rem !important; color: #30304f; line-height: 1.4;
            font-weight: 600 !important; }
        h2, h3 { font-weight: 600 !important; }
        .section-label { font-weight: 650; font-size: 1.02rem; color: #41425f; margin-bottom: .25rem; }
        .hero-orb { position: relative; width: 76px; height: 76px; border-radius: 25px; margin: 2.4rem auto 1.2rem;
            background: radial-gradient(circle at 25% 20%, #f1f8ff, transparent 50%),
                        conic-gradient(from 130deg, #6974ec, #b6b5f6, #d6e8ff, #9a8de8, #6974ec);
            box-shadow: inset 0 0 18px #ffffffb3, 0 10px 38px #8180e83d; transform: rotate(-8deg); }
        .hero-orb::after { content: '✦'; position: absolute; inset: 0; display: grid; place-items: center;
            color: white; font-size: 3.2rem; text-shadow: 0 3px 12px #7a78b945; transform: rotate(8deg); }
        .st-key-hero h1 { text-align: center; }
        .st-key-hero { animation: fade-in .35s ease-out both; }
        .suggestion-label { text-align: center; color: #6c6f8e; font-size: .9rem; margin: .8rem 0; }
        [data-testid="stMetric"] { background: #ffffff8c; border: 1px solid #ffffffdb;
            border-radius: 18px; padding: 1rem 1.15rem; box-shadow: 0 7px 24px #6965b008; }
        [data-testid="stMetricLabel"] { color: #7c809b; font-size: .8rem; }
        [data-testid="stMetricValue"] { color: #55538c; font-size: 1.85rem; font-weight: 650; }
        [data-testid="stForm"], [data-testid="stExpander"], [data-testid="stVerticalBlockBorderWrapper"] {
            background: #ffffff9e; border-color: #ffffffd9; border-radius: 18px;
            backdrop-filter: blur(16px); box-shadow: 0 8px 30px #625f9b06; }
        [data-testid="stForm"] { padding: 1.4rem; }
        .st-key-search_workspace { max-width: 850px; margin: 0 auto; }
        .st-key-chat_tools { width: fit-content; margin: 0 auto 1.2rem; padding: .3rem 1rem;
            background: #ffffffb3; border: 1px solid #ffffffe6; border-radius: 999px;
            box-shadow: 0 4px 16px #6a6ea60d; }
        .st-key-chat_tools label { min-height: unset; }
        /* Fixed input bar: fade into the page instead of a flat strip with a hard edge. */
        [data-testid="stBottom"], [data-testid="stBottom"] > div { background: transparent !important; }
        [data-testid="stBottom"] > div { background: linear-gradient(180deg, #f1f2fd00 0, #f1f2fdeb 38%) !important; }
        [data-testid="stBottomBlockContainer"] { max-width: 900px; padding-top: 1.4rem; padding-bottom: 1.2rem; }
        [data-testid="stChatInput"] { border-radius: 26px; background: #ffffff;
            border: 1px solid #dddbf0; box-shadow: 0 6px 24px #6a6ea614;
            transition: border-color .2s ease, box-shadow .2s ease; }
        [data-testid="stChatInput"]:focus-within { border-color: #c3bdf2;
            box-shadow: 0 0 0 4px #7367db14, 0 8px 28px #6a6ea61f; }
        /* One soft ring on the rounded box: no inner square frame, no second outline. */
        [data-testid="stChatInput"] > div, [data-testid="stChatInput"] > div > div {
            background: transparent !important; border: 0 !important; box-shadow: none !important;
            outline: none !important; border-radius: inherit; }
        [data-testid="stChatInput"] textarea, [data-testid="stChatInput"] textarea:focus,
        [data-testid="stChatInput"] textarea:focus-visible {
            font-family: "Segoe UI", Arial, sans-serif; font-size: 1rem; line-height: 1.6;
            background: transparent !important; outline: none !important; box-shadow: none !important; }
        [data-testid="stChatInputSubmitButton"] { border-radius: 50%; }
        [data-testid="stChatInputSubmitButton"]:not(:disabled) {
            background: linear-gradient(135deg, #7d78ee, #6254d9); color: white; }
        [data-testid="stChatInputSubmitButton"]:not(:disabled):hover { transform: scale(1.06); }
        @keyframes fade-in { from { opacity: 0; } to { opacity: 1; } }
        @keyframes message-in { from { opacity: 0; transform: translateY(8px); }
            to { opacity: 1; transform: none; } }
        [data-testid="stChatMessage"] { background: transparent; padding: .9rem 0;
            animation: message-in .3s ease-out both; }
        /* Question as a right-aligned bubble without an avatar, answer with a calm brand mark. */
        [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
            width: fit-content; max-width: 78%; margin: .6rem 0 .2rem auto;
            background: #e6e4f8; border-radius: 20px 20px 6px 20px; padding: .7rem 1.1rem; }
        [data-testid="stChatMessageAvatarUser"] { display: none; }
        [data-testid="stChatMessageAvatarAssistant"] { background: linear-gradient(145deg, #8aaaff, #6856df);
            color: white; border-radius: 10px; }
        .source-label { font-size: .85rem; color: #7c809b; margin: .7rem 0 .45rem; }
        .source-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
            gap: .75rem; margin-bottom: .5rem; }
        .source-card { display: flex; flex-direction: column; overflow: hidden;
            text-decoration: none !important; color: inherit !important; background: #ffffffd9;
            border: 1px solid #e6e5f5; border-radius: 14px; box-shadow: 0 4px 14px #6a6ea60f;
            transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }
        a.source-card:hover { transform: translateY(-3px); border-color: #c9c4f2;
            box-shadow: 0 10px 26px #6a6ea626; }
        .source-card img { display: block; width: 100%; aspect-ratio: 4 / 3; object-fit: contain;
            background: #fff; border-bottom: 1px solid #eeedf8; }
        .source-card.missing > span:first-child { display: grid; place-items: center; aspect-ratio: 4 / 3;
            font-size: .8rem; color: #9a9cb5; background: #f6f6fb; }
        .source-meta { display: flex; flex-direction: column; gap: .1rem; padding: .45rem .65rem .55rem; }
        .source-page { font-weight: 600; font-size: .85rem; color: #4b46c7; }
        .source-file { font-size: .75rem; color: #7c809b; white-space: nowrap; overflow: hidden;
            text-overflow: ellipsis; }
        .source-badge { width: fit-content; margin-top: .25rem; padding: .05rem .5rem; border-radius: 999px;
            font-size: .7rem; color: #8a5a00; background: #fff1cf; }
        .search-only { color: #6c6f8e; padding: .15rem 0 .35rem; }
        .st-key-search_workspace [class*="st-key-ask-ai-"] [data-testid="stButton"] button { min-height: unset; width: fit-content;
            padding: .45rem 1.1rem; border-radius: 999px; justify-content: center; color: white;
            background: linear-gradient(115deg, #7975eb, #6254d9); border: 1px solid #7970e4;
            box-shadow: 0 4px 12px #7468da24; }
        .st-key-search_workspace [class*="st-key-ask-ai-"] [data-testid="stButton"] button:hover {
            background: linear-gradient(115deg, #8581f0, #6a5de0); border-color: #7970e4; }
        .thinking { display: flex; align-items: center; gap: .3rem; color: #7c809b; padding: .35rem 0; }
        .thinking span { width: 7px; height: 7px; border-radius: 50%; background: #8f88e6;
            animation: thinking 1.2s ease-in-out infinite; }
        .thinking span:nth-child(2) { animation-delay: .15s; }
        .thinking span:nth-child(3) { animation-delay: .3s; }
        .thinking em { font-style: normal; margin-left: .5rem; font-size: .95rem; }
        @keyframes thinking { 0%, 80%, 100% { opacity: .3; transform: translateY(0); }
            40% { opacity: 1; transform: translateY(-4px); } }
        /* Conversation list: quiet rows, the open one tinted rather than a solid button. */
        [class*="st-key-history_"] button { justify-content: flex-start; text-align: left;
            background: transparent; border: 1px solid transparent; color: #4f5375;
            box-shadow: none; min-height: 2.4rem; border-radius: 11px; font-weight: 450; }
        [class*="st-key-history_"] button:hover { background: #ffffffb3; border-color: #e3e4f5; }
        [class*="st-key-history_"] [data-testid="stBaseButton-primary"] {
            background: #e3e4ff; border-color: #d1d4ff; color: #4b46c7; }
        .st-key-search_workspace [data-testid="stChatMessage"] button { min-height: unset; }
        .st-key-search_workspace { padding-bottom: 2rem; }
        .st-key-search_workspace [data-testid="stForm"] { border: 1px solid #fff; border-radius: 23px;
            background: #ffffffbd; box-shadow: 0 16px 54px #6a6ea617; padding: 1.2rem 1.3rem; }
        .st-key-search_workspace [data-testid="stTextArea"] textarea {
            background: transparent; border: 0; box-shadow: none; padding: .9rem .3rem; font-size: 1.05rem; }
        .st-key-search_workspace [data-testid="stTextArea"] > div { background: transparent; border-color: transparent; }
        .st-key-search_workspace [data-testid="stButton"] button { text-align: left; justify-content: flex-start;
            min-height: 88px; border: 1px solid #ffffffd9; background: #ffffff85; border-radius: 16px;
            padding: 1rem; color: #5c6087; box-shadow: 0 5px 18px #7b76b607; }
        .st-key-search_workspace [data-testid="stButton"] button:hover {
            background: #ffffffe0; border-color: #bcb8ed; transform: translateY(-2px); }
        .st-key-search_workspace [data-testid="stExpander"] { background: transparent; box-shadow: none; border: 0; }
        [data-testid="stExpander"] details { border-color: #e2e1f3; border-radius: 14px; }
        [data-testid="stExpander"] summary { padding: .8rem 1rem; border-radius: 14px;
            transition: background-color .18s ease; }
        [data-testid="stExpander"] summary:hover, [data-testid="stExpander"] summary:focus {
            background: #f4f3ff; }
        [data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input {
            font-size: .96rem; line-height: 1.6; }
        [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
            background: linear-gradient(115deg, #7975eb, #6254d9); border: 1px solid #7970e4;
            color: white; border-radius: 11px; font-weight: 600; min-height: 2.7rem;
            box-shadow: 0 4px 12px #7468da24; }
        button:disabled { box-shadow: none !important; opacity: .5; }
        button:focus-visible, textarea:focus-visible, input:focus-visible { outline: 2px solid #7367db !important; outline-offset: 3px; }
        [data-testid="stTabs"] [role="tablist"] { gap: 1.4rem; border-bottom: 1px solid #d8dbee; }
        [data-testid="stTabs"] [role="tab"] { color: #727590; font-weight: 550; padding-bottom: 1rem; }
        [data-testid="stTabs"] [aria-selected="true"] { color: #6254d9; }
        [data-testid="stDataFrame"] { border-radius: 16px; overflow: hidden; }
        [data-testid="stAlert"] { border-radius: 14px; }
        @media (prefers-reduced-motion: reduce) {
            .stApp *, .stApp *::before, .stApp *::after { animation: none !important; transition: none !important; }
            html { scroll-behavior: auto; }
        }
        @media (prefers-reduced-transparency: reduce) {
            [data-testid="stSidebar"], [data-testid="stForm"], [data-testid="stExpander"] { background: #f7f8ff; backdrop-filter: none; }
        }
        @media (max-width: 760px) {
            [data-testid="stMainBlockContainer"] { padding: 1.4rem 1rem 2rem; }
            h1 { font-size: 1.9rem !important; }
            .hero-orb { margin-top: 1rem; width: 60px; height: 60px; border-radius: 20px; }
            [data-testid="stMetric"] { padding: .75rem; }
            [data-testid="stMetricValue"] { font-size: 1.5rem; }
        }
        </style>""",
        unsafe_allow_html=True,
    )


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
    for column, (label, value) in zip(st.columns(len(stats)), stats):
        column.metric(label, f"{value:,}".replace(",", "."))
    st.write("")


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
    store, settings, result, stream=False, question=None, can_generate=False, answer_mode=None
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
                args=(question,),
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


def render_search(store, settings, subjects, hero):
    snapshot = store.get_snapshot()
    active_subjects = {r["subject_id"] for r in store.coverage() if r["active_documents"]}
    labels = {s["subject_id"]: s["name"] for s in subjects if s["subject_id"] in active_subjects}
    ready = bool(snapshot and snapshot["config"]["chunks"])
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
                "Nghiên cứu held-out chưa kết luận được chất lượng ngang Chuẩn và độ trễ p95 cao hơn; "
                "xem trang Nghiên cứu."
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
    with st.sidebar:
        st.button("Cuộc trò chuyện mới", on_click=new_chat, use_container_width=True)
        # Other pages may preset subjects; drop any that are no longer searchable.
        if "search_subjects" in st.session_state:
            st.session_state["search_subjects"] = [
                s for s in st.session_state["search_subjects"] if s in labels
            ]
        selected = st.multiselect(
            "Môn học",
            list(labels),
            format_func=labels.get,
            placeholder="Tất cả môn có tài liệu",
            key="search_subjects",
        )
        # Filled at the end of the run, so a new question shows up without a second rerun.
        history_slot = st.container()
        documents = len(snapshot["versions"]) if snapshot else 0
        chunks = snapshot["config"].get("chunks", 0) if snapshot else 0
        st.markdown(
            '<div class="library-summary"><strong>Kho học liệu của bạn</strong><br>'
            f"{len(active_subjects)} môn học · {documents} tài liệu<br>"
            f"{chunks:,} đoạn nội dung đang tra cứu</div>".replace(",", "."),
            unsafe_allow_html=True,
        )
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
                )
                learning_ui.turn_actions(
                    store,
                    settings,
                    turn["question"],
                    turn["result"],
                    turn.get("message_id") or f"{chat_id}_{n}",
                )
        suggestions = st.empty()
        if not turns and ready:
            examples = [
                "Thuật toán Dijkstra cần điều kiện gì?",
                "Khóa chính và khóa ngoại khác nhau thế nào?",
                "Compiler và interpreter khác nhau thế nào?",
            ]
            with suggestions.container():
                for column, example in zip(st.columns(3), examples):
                    column.button(
                        example,
                        on_click=select_search_example,
                        args=(example,),
                        use_container_width=True,
                    )
    if not ready:
        st.info("Chưa có tài liệu sẵn sàng. Bạn có thể thêm và duyệt ở mục Quản lý.")
    typed = st.chat_input("Nhắn tin…", key="chat_prompt", disabled=not ready)
    queued = st.session_state.pop("queued_question", None)
    # Only a queued question from "Hỏi AI về trang này" carries a document scope.
    versions = st.session_state.pop("queued_versions", None)
    question, versions = (typed, None) if typed else (queued, versions)
    if question and question.strip():
        question = question.strip()
        # Answer in place: the question appears at once and the page is not rebuilt afterwards.
        hero.empty()
        suggestions.empty()
        scope = sorted(selected)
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
                )
        if persist:
            chat.save_turn(store, chat_id, question, scope, mode_label, result)
        else:
            turns.append(
                dict(question=question, result=result, scope=scope, answer_mode=mode_label)
            )
            conversations[chat_id] = conversations.pop(chat_id)
        st.session_state["result"] = result
    if persist:
        history = [(r["conversation_id"], r["title"]) for r in chat.list_conversations(store)]
    else:
        history = [
            (key, rows[0]["question"])
            for key, rows in reversed(list(conversations.items()))
            if rows
        ]
    if history:
        with history_slot:
            st.caption("Cuộc trò chuyện")
            for key, title in history[:20]:
                st.button(
                    title[:45],
                    key=f"history_{key}",
                    on_click=select_chat,
                    args=(key,),
                    use_container_width=True,
                    type="primary" if key == chat_id else "secondary",
                )


def ask_with_ai(question):
    """Re-ask a search-only turn with AI on, as a new turn of the same conversation."""
    st.session_state["chat_ai_enabled"] = True
    st.session_state["queued_question"] = question


def select_search_example(question):
    st.session_state["chat_prompt"] = question


def select_chat(chat_id):
    st.session_state["active_chat"] = chat_id
    st.session_state["chat_prompt"] = ""
    st.session_state.pop("result", None)


def new_chat():
    select_chat(uuid.uuid4().hex)


def render_add_document(store, labels):
    with st.expander("Thêm tài liệu", expanded=True):
        sources = sorted((ROOT / "datamonhoc").rglob("*.pdf"))
        if not sources or not labels:
            st.info("Cần có môn học và PDF trong kho để thêm tài liệu.")
        else:
            source = st.selectbox(
                "Tệp PDF",
                sources,
                format_func=lambda p: p.relative_to(ROOT / "datamonhoc").as_posix(),
            )
            selected = st.multiselect("Môn của tài liệu", list(labels), format_func=labels.get)
            layouts = {
                "page-text": "Một trang hoặc một slide",
                "slides-2x2": "Bốn slide trên một trang",
            }
            layout = st.selectbox("Bố cục tài liệu", list(layouts), format_func=layouts.get)
            auto_ocr = st.checkbox("Tự đọc chữ trong ảnh bằng OCR", value=True)
            if st.button("Thêm vào kho chờ kiểm tra", disabled=not selected):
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
        ["Kho học liệu", "Nhập tài liệu", "Duyệt & OCR", "Góp ý"]
    )
    with library:
        st.subheader("Tổng quan theo môn")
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
        st.subheader("Danh sách tài liệu")
        subject_filter, status_filter, name_filter = st.columns([1, 1, 1.5])
        with subject_filter:
            selected = st.selectbox(
                "Lọc theo môn", [None, *labels], format_func=lambda s: labels.get(s, "Tất cả môn")
            )
        with status_filter:
            status = st.selectbox(
                "Trạng thái tài liệu",
                [None, *STATUS_LABELS],
                format_func=lambda value: STATUS_LABELS.get(value, "Tất cả trạng thái"),
            )
        with name_filter:
            keyword = st.text_input("Tìm theo tên tài liệu", placeholder="Tên tệp PDF…")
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


# Research results page: reads saved JSON only, never calls an API.
RESEARCH_SCREENING = ROOT / "experiments" / "m3_screening.json"
RESEARCH_HELDOUT = ROOT / "experiments" / "m4_analysis.json"
CHART_INK = "#292b44"
CHART_MUTED = "#6b6f86"
CHART_MARK = "#257de0"  # categorical slot 1 of the dataviz reference palette

POLICY_INFO = [
    (
        "C",
        "Chuẩn (đang dùng)",
        "Tìm → AI viết thêm 2 cách hỏi → AI chọn ≤5 đoạn → AI kiểm tra đủ chưa, thiếu thì tìm thêm",
    ),
    ("L", "Bỏ kiểm tra", "Như C nhưng bỏ bước kiểm tra đủ thông tin"),
    ("W12", "Tiết kiệm", "Tìm → AI viết thêm 2 cách hỏi → lấy luôn 12 đoạn đầu, không chọn lọc"),
    (
        "K0_L / K0_W",
        "Thích ứng",
        "Trả lời nhanh trước; chỉ làm kỹ (như L hoặc W12) khi AI tự báo thiếu thông tin",
    ),
    ("F", "Nhanh nhất", "Lấy thẳng 5 đoạn đầu rồi trả lời (khối dựng của K0)"),
]


def load_result(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def as_percent(value):
    return None if value is None else round(value * 100, 1)


def metric_rows(entries):
    """entries: [(name, summary dict)] -> display frame."""
    rows = []
    for name, s in entries:
        rows.append(
            {
                "Cách": name,
                "Đúng có căn cứ (%)": as_percent(s["gc"]),
                "Sai / không căn cứ (%)": as_percent(s["wrong_ungrounded_all"]),
                "Từ chối nhầm (%)": as_percent(s["false_abstention"]),
                "Token mỗi câu": round(s["prompt_tokens_mean"]),
                # Replayed policies (K0) have no measured latency.
                "Thời gian trung vị (giây)": (
                    "—" if s.get("latency_p50") is None else round(s["latency_p50"] / 1000, 1)
                ),
            }
        )
    return pd.DataFrame(rows)


def interval_chart(rows, delta):
    """Difference from C with its one-sided 95% bounds; the -delta rule is the allowed loss."""
    frame = pd.DataFrame(rows)
    base = alt.Chart(frame).encode(
        y=alt.Y(
            "label:N", sort=None, title=None, axis=alt.Axis(labelColor=CHART_INK, labelLimit=260)
        )
    )
    tooltip = [
        alt.Tooltip("label:N", title="Phép so"),
        alt.Tooltip("diff:Q", title="Chênh lệch (điểm %)", format="+.1f"),
        alt.Tooltip("lb:Q", title="Cận dưới", format="+.1f"),
        alt.Tooltip("ub:Q", title="Cận trên", format="+.1f"),
        alt.Tooltip("verdict:N", title="Kết quả"),
    ]
    bars = base.mark_rule(strokeWidth=2, color=CHART_MARK).encode(
        x=alt.X(
            "lb:Q",
            title="Chênh lệch so với C (điểm phần trăm)",
            axis=alt.Axis(gridColor="#e6e8f0", labelColor=CHART_MUTED, titleColor=CHART_MUTED),
        ),
        x2="ub:Q",
        tooltip=tooltip,
    )
    points = base.mark_point(
        filled=True, size=90, color=CHART_MARK, stroke="white", strokeWidth=2
    ).encode(x="diff:Q", tooltip=tooltip)
    zero = (
        alt.Chart(pd.DataFrame({"x": [0]}))
        .mark_rule(color=CHART_MUTED, strokeWidth=1)
        .encode(x="x:Q")
    )
    limit = pd.DataFrame({"x": [-delta * 100], "text": [f"mức mất cho phép −{delta * 100:.0f}"]})
    rule = (
        alt.Chart(limit)
        .mark_rule(color=CHART_INK, strokeDash=[4, 4], strokeWidth=1)
        .encode(x="x:Q")
    )
    label = (
        alt.Chart(limit)
        .mark_text(align="left", dx=4, dy=-6, color=CHART_INK, fontSize=11)
        .encode(x="x:Q", y=alt.value(0), text="text:N")
    )
    return (zero + rule + label + bars + points).properties(height=46 * len(rows) + 30)


def cost_chart(entries):
    """Token cost against grounded correctness on dev; one series, so names are direct labels."""
    frame = pd.DataFrame(
        [
            {
                "Cách": n,
                "Token mỗi câu": s["prompt_tokens_mean"],
                "Đúng có căn cứ (%)": s["gc"] * 100,
            }
            for n, s in entries
        ]
    )
    base = alt.Chart(frame).encode(
        x=alt.X(
            "Token mỗi câu:Q",
            scale=alt.Scale(zero=True),
            axis=alt.Axis(gridColor="#e6e8f0", labelColor=CHART_MUTED, titleColor=CHART_MUTED),
        ),
        y=alt.Y(
            "Đúng có căn cứ (%):Q",
            scale=alt.Scale(zero=False, padding=12),
            axis=alt.Axis(gridColor="#e6e8f0", labelColor=CHART_MUTED, titleColor=CHART_MUTED),
        ),
        tooltip=[
            "Cách:N",
            alt.Tooltip("Token mỗi câu:Q", format=",.0f"),
            alt.Tooltip("Đúng có căn cứ (%):Q", format=".1f"),
        ],
    )
    dots = base.mark_point(filled=True, size=110, color=CHART_MARK, stroke="white", strokeWidth=2)
    names = base.mark_text(align="left", dx=9, dy=-7, color=CHART_INK, fontSize=12).encode(
        text="Cách:N"
    )
    return (dots + names).properties(height=280)


def signed(fraction):
    """A proportion as signed percentage points with a Vietnamese decimal comma."""
    return f"{fraction * 100:+.1f}".replace(".", ",")


def ni_verdict(lb, ub, delta):
    if lb > -delta:
        return "không kém hơn quá ngưỡng"
    if ub < -delta:
        return "kém hơn quá ngưỡng"
    return "chưa kết luận được"


def render_research():
    st.title("Kết quả nghiên cứu")
    screening, heldout = load_result(RESEARCH_SCREENING), load_result(RESEARCH_HELDOUT)
    if not screening:
        st.info("Chưa có kết quả nghiên cứu (thiếu experiments/m3_screening.json).")
        return
    delta = screening["delta"]
    st.markdown(
        "Câu hỏi: chatbot có thể **tìm tài liệu bớt kỹ hơn** để rẻ và nhanh hơn mà vẫn trả lời "
        f"đúng gần bằng cách hiện tại (C) không? Mức mất chất lượng tối đa chấp nhận: "
        f"**{delta * 100:.0f} điểm phần trăm**. Chất lượng do mô hình `gpt-4o-mini` chấm tự động, "
        "chưa đối chiếu với người chấm."
    )
    with st.expander("Các cách tìm tài liệu được so sánh", expanded=True):
        st.dataframe(
            pd.DataFrame(POLICY_INFO, columns=["Mã", "Tên gọi", "Cách làm"]),
            hide_index=True,
            use_container_width=True,
        )

    if heldout:
        ref, cand, boot = heldout["reference"], heldout["summary"], heldout["bootstrap"]
        name = heldout["candidate"]
        st.subheader(f"Kết quả trên bộ câu hỏi giữ riêng: {name} so với C")
        cols = st.columns(4)
        cols[0].metric(
            "Token mỗi câu",
            f"{cand['prompt_tokens_mean']:,.0f}".replace(",", "."),
            f"{(cand['prompt_tokens_mean'] / ref['prompt_tokens_mean'] - 1) * 100:+.0f}% so với C",
            delta_color="inverse",
        )
        cols[1].metric(
            "Thời gian trung vị",
            f"{cand['latency_p50'] / 1000:.1f} giây".replace(".", ","),
            f"{(cand['latency_p50'] / ref['latency_p50'] - 1) * 100:+.0f}% so với C",
            delta_color="inverse",
        )
        cols[2].metric(
            "Đúng có căn cứ",
            f"{cand['gc'] * 100:.1f}%".replace(".", ","),
            f"{boot['mean_difference'] * 100:+.1f} điểm so với C".replace(".", ","),
        )
        cols[3].metric("Câu trả lời sai / bịa", f"{cand['wrong_ungrounded_all'] * 100:.0f}%")
        outcome = ni_verdict(boot["lb5"], boot["ub95"], delta)
        st.warning(
            f"**Kết luận: {outcome}.** Chênh lệch {signed(boot['mean_difference'])} điểm, "
            f"khoảng [{signed(boot['lb5'])}; {signed(boot['ub95'])}] trên "
            f"{boot['n_questions']} câu ({boot['n_clusters']} cụm). Khoảng này cắt qua mức "
            f"−{delta * 100:.0f}, nên chưa nói được {name} giữ chất lượng ngang C, cũng chưa nói được "
            f"là kém hơn. Cần khoảng {math.ceil(6.19 * heldout['p_d'] / delta**2)} câu. "
            "Ứng dụng vẫn dùng C làm mặc định."
        )
        st.dataframe(
            metric_rows([("C", ref), (name, cand)]), hide_index=True, use_container_width=True
        )

    st.subheader("Chênh lệch chất lượng so với C")
    st.caption(
        "Chấm tròn là chênh lệch đo được; vạch là khoảng tin cậy một phía 95%. "
        "Cả vạch nằm bên phải đường đứt nét thì mới được coi là không kém hơn quá ngưỡng."
    )
    rows = []
    for key in ("L", "W12", "K0_L", "K0_W"):
        boot = screening["candidates"].get(key, {}).get("bootstrap")
        if boot:
            rows.append(
                dict(
                    label=f"{key} · bộ luyện tập",
                    diff=boot["mean_difference"] * 100,
                    lb=boot["lb5"] * 100,
                    ub=boot["ub95"] * 100,
                    verdict=ni_verdict(boot["lb5"], boot["ub95"], delta),
                )
            )
    if heldout:
        boot = heldout["bootstrap"]
        rows.append(
            dict(
                label=f"{heldout['candidate']} · bộ giữ riêng",
                diff=boot["mean_difference"] * 100,
                lb=boot["lb5"] * 100,
                ub=boot["ub95"] * 100,
                verdict=ni_verdict(boot["lb5"], boot["ub95"], delta),
            )
        )
    st.altair_chart(interval_chart(rows, delta), use_container_width=True)

    st.subheader("Chi phí và chất lượng trên bộ luyện tập")
    entries = [("C", screening["reference"])] + [
        (key, value["summary"]) for key, value in screening["candidates"].items()
    ]
    st.altair_chart(cost_chart(entries), use_container_width=True)
    status = {
        key: ("qua, được chọn" if key == screening["selected"] else "qua")
        if value["status"] == "pass"
        else "không qua"
        for key, value in screening["candidates"].items()
    }
    table = metric_rows(entries)
    table["Sàng lọc"] = [status.get(n, "đối chứng") for n, _ in entries]
    st.dataframe(table, hide_index=True, use_container_width=True)
    k0 = (screening["candidates"].get("K0_L") or {}).get("k0")
    if k0:
        st.caption(
            "K0 không qua vì tín hiệu AI tự báo thiếu thông tin không đáng tin: chỉ phát hiện được "
            f"{k0['sensitivity'] * 100:.0f}% trường hợp thiếu bằng chứng (yêu cầu ≥ 80%)."
        )
    st.caption("Chi tiết: research/RAG_FINAL_RESEARCH_REPORT.md.")


LEARNING_PAGES = {
    "Thư viện": learning_ui.render_library,
    "Luyện tập": learning_ui.render_practice,
    "Ôn tập": learning_ui.render_review,
    "Tiến độ": learning_ui.render_progress,
    "Ghi chú": learning_ui.render_notes,
}
PAGES = ["Tra cứu", *LEARNING_PAGES, "Quản lý", "Nghiên cứu"]


def main():
    st.set_page_config(
        page_title="Tra cứu học liệu",
        page_icon="📚",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_interface_style()
    settings = Settings.from_env()
    with st.sidebar:
        st.markdown(
            '<div class="brand"><span class="brand-mark">▥</span> Học liệu</div>',
            unsafe_allow_html=True,
        )
        st.divider()
        page = st.radio(
            "Trang",
            PAGES,
            label_visibility="collapsed",
            key="page",
        )
    with Storage(settings.database) as store:
        subjects = store.list_subjects()
        if page == "Tra cứu":
            turns = st.session_state.get("conversations", {}).get(
                st.session_state.get("active_chat"), []
            )
            # The welcome block only exists before the first question of a conversation.
            hero = st.empty()
            if not turns:
                with hero.container(key="hero"):
                    st.markdown(
                        '<div class="hero-orb" aria-hidden="true"></div>', unsafe_allow_html=True
                    )
                    st.title("Tra cứu học liệu")
            render_search(store, settings, subjects, hero)
        elif page in LEARNING_PAGES:
            tools = SimpleNamespace(
                source_server=source_server, page_thumbnail=page_thumbnail, origin_note=origin_note
            )
            LEARNING_PAGES[page](store, settings, tools)
        elif page == "Quản lý":
            st.title("Quản lý học liệu")
            render_management(store, subjects)
        else:
            render_research()


if __name__ == "__main__":
    main()
