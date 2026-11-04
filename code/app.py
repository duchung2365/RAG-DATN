"""Local Streamlit application; business logic lives in the shared modules."""

import json
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import threading

import streamlit as st

from config import ROOT, Settings, has_key
from ingestion import ingest_one, register_catalogue, validate_artifact
from rag import answer_question
from retrieval import publish_corpus
from storage import Storage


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


def render_feedback(store, result):
    with st.popover("Góp ý"):
        with st.form("feedback"):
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


def render_results(store, settings, result):
    status = result["status"]
    if status == "service_error":
        st.error(result["answer"])
        return
    if status in ("no_evidence", "insufficient_evidence"):
        st.info(result["answer"])
    elif status == "answered":
        st.write(result["answer"])
    if not result["evidence"]:
        return
    st.subheader("Kết quả")
    for index, row in enumerate(result["evidence"]):
        prefix = f"[{row['evidence_id']}] " if status == "answered" else ""
        title = f"{prefix}{row['file']} · Trang {row['page']}"
        with st.expander(title, expanded=index == 0):
            st.text(row["text"])
            source = Path(row["source_path"])
            if source.is_file():
                server = source_server(str(settings.database.parent / "sources"))
                st.link_button(
                    f"Mở PDF tại trang {row['page']}",
                    f"http://127.0.0.1:{server.server_port}/{row['version']}.pdf#page={row['page']}",
                    key=f"open-{result['run_id']}-{row['evidence_id']}",
                )
            else:
                st.warning("Tệp nguồn hiện không còn khả dụng.")
    render_feedback(store, result)


def render_search(store, settings, subjects):
    snapshot = store.get_snapshot()
    active_subjects = {r["subject_id"] for r in store.coverage() if r["active_documents"]}
    labels = {s["subject_id"]: s["name"] for s in subjects if s["subject_id"] in active_subjects}
    ready = bool(snapshot and snapshot["config"]["chunks"])
    method, generate = "bm25", False
    with st.form("search"):
        selected = st.multiselect(
            "Môn học",
            list(labels),
            format_func=labels.get,
            placeholder="Tất cả môn có tài liệu",
            key="search_subjects",
        )
        question = st.text_area(
            "Câu hỏi",
            placeholder="Ví dụ: Thuật toán Dijkstra cần điều kiện gì?",
            height=105,
            key="question",
        )
        dense_ready = bool(snapshot and snapshot["config"]["dense"])
        generation_ready = has_key(
            "openai" if settings.generation_provider == "openai" else "deepseek"
        )
        if dense_ready or generation_ready:
            with st.expander("Tùy chọn tìm kiếm"):
                if dense_ready:
                    names = {"bm25": "Theo từ khóa", "dense": "Theo ý nghĩa", "hybrid": "Kết hợp"}
                    method = st.selectbox("Cách tìm kiếm", list(names), format_func=names.get)
                if generation_ready:
                    generate = st.checkbox(
                        "Tổng hợp câu trả lời bằng AI",
                        help="Gửi câu hỏi và các đoạn tìm được tới dịch vụ AI, có phí sử dụng.",
                    )
        submitted = st.form_submit_button("Tìm kiếm", type="primary", disabled=not ready)
    if not ready:
        st.info("Chưa có tài liệu sẵn sàng. Bạn có thể thêm và duyệt ở mục Quản lý.")
    if submitted:
        if question.strip():
            with st.spinner("Đang tìm trong tài liệu…"):
                st.session_state["result"] = answer_question(
                    store,
                    question,
                    selected or None,
                    method,
                    generate,
                    settings,
                )
        else:
            st.warning("Nhập câu hỏi để bắt đầu tìm kiếm.")
    result = st.session_state.get("result")
    if result:
        render_results(store, settings, result)


def render_add_document(store, labels):
    with st.expander("Thêm tài liệu"):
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
            if st.button("Thêm vào kho chờ kiểm tra", disabled=not selected):
                try:
                    ingest_one(store, source, selected, layout)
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
        return
    with st.expander("Kiểm tra và duyệt tài liệu"):
        choice = st.selectbox(
            "Tài liệu cần kiểm tra",
            eligible,
            format_func=lambda v: f"{Path(v['source_path']).name} · {STATUS_LABELS[v['status']]}",
        )
        artifact = store.artifact_for(choice["version_id"])
        summary = json.loads((artifact / "summary.json").read_text(encoding="utf-8"))
        st.caption(f"{summary['pages']} trang · {summary['chunks']} đoạn nội dung")
        with (artifact / "chunks.jsonl").open(encoding="utf-8") as stream:
            samples = [json.loads(line) for _, line in zip(range(3), stream)]
        if not samples:
            st.info("Chưa đọc được nội dung chữ. Tài liệu cần được kiểm tra lại.")
        for row in samples:
            st.caption(f"Trang {row['page']}")
            st.text(row["text"])
        if st.button("Kiểm tra dữ liệu với nguồn"):
            check = validate_artifact(artifact)
            if check["errors"]:
                st.error("Dữ liệu chưa khớp nguồn. Cần xử lý lại trước khi duyệt.")
            else:
                st.success("Đường dẫn nguồn và vị trí các đoạn đều khớp.")
        reason = st.text_input("Nhận xét sau khi kiểm tra")
        if st.button("Duyệt tài liệu", disabled=not reason.strip() or not samples):
            try:
                store.review_version(choice["version_id"], True, reason)
                st.rerun()
            except (ValueError, OSError) as error:
                st.error(str(error))
        approved = store.artifact_approved(choice["version_id"], artifact)
        if approved:
            dense = False
            if has_key("openai"):
                dense = st.checkbox(
                    "Bổ sung tìm kiếm theo ý nghĩa",
                    help="Tạo chỉ mục mới bằng OpenAI; gửi nội dung tài liệu tới dịch vụ và có phí.",
                )
            if st.button("Đưa vào tra cứu", type="primary"):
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
    st.subheader("Kho tài liệu")
    coverage = store.coverage()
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
        height=300,
    )
    versions = store.list_versions()
    with st.expander("Danh sách tài liệu"):
        selected = st.selectbox(
            "Lọc theo môn", [None, *labels], format_func=lambda s: labels.get(s, "Tất cả môn")
        )
        filtered = [
            v
            for v in versions
            if selected is None or selected in store.document_subject_ids(v["document_id"])
        ]
        st.dataframe(
            [
                {"Tài liệu": Path(v["source_path"]).name, "Trạng thái": STATUS_LABELS[v["status"]]}
                for v in filtered
            ],
            hide_index=True,
            width="stretch",
            height=300,
        )
    render_add_document(store, labels)
    render_document_review(store, versions)
    active = store.get_snapshot()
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
            if st.button("Rút khỏi tra cứu", disabled=not reason.strip()):
                try:
                    publish_corpus(store, remove_document=doc, reason=reason)
                    st.rerun()
                except (ValueError, RuntimeError, OSError) as error:
                    st.error(str(error))
    render_feedback_review(store)


def main():
    st.set_page_config(page_title="Tra cứu học liệu", layout="centered")
    st.markdown(
        """<style>
        [data-testid="stAppDeployButton"], [data-testid="stToolbar"], #MainMenu, footer {
            display: none !important;
        }
        [data-testid="stMainBlockContainer"] { max-width: 980px; padding-top: 2rem; }
        </style>""",
        unsafe_allow_html=True,
    )
    settings = Settings.from_env()
    st.title("Tra cứu học liệu")
    page = st.radio(
        "Trang", ["Tra cứu", "Quản lý"], horizontal=True, label_visibility="collapsed", key="page"
    )
    with Storage(settings.database) as store:
        subjects = store.list_subjects()
        if page == "Tra cứu":
            render_search(store, settings, subjects)
        else:
            render_management(store, subjects)


if __name__ == "__main__":
    main()
