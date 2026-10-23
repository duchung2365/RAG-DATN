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


def main():
    st.set_page_config(page_title="Học liệu các môn đã học", layout="wide")
    settings = Settings.from_env()
    st.title("Học liệu các môn đã học")
    st.caption("Tra cứu bằng chứng theo môn, quản lý tài liệu và góp ý có kiểm chứng.")
    st.caption(
        "Kho phát triển mới xử lý phần chữ; hình, sơ đồ và công thức chưa được xác minh đầy đủ."
    )
    with Storage(settings.database) as store:
        subjects = store.list_subjects()
        labels = {s["subject_id"]: s["name"] for s in subjects}
        ask, manage, feedback = st.tabs(["Tra cứu và hỏi đáp", "Môn và tài liệu", "Phản hồi"])
        with ask:
            selected = st.multiselect("Phạm vi môn học", list(labels), format_func=labels.get)
            st.caption("Để trống để tra cứu tất cả môn có tài liệu đang hoạt động.")
            snapshot = store.get_snapshot()
            if snapshot:
                st.caption(
                    f"Kho đang tra cứu: {snapshot['config']['documents']} tài liệu, {snapshot['config']['chunks']} đoạn."
                )
            else:
                st.info("Chưa có tài liệu được công bố để tra cứu.")
            methods = (
                ["bm25", "dense", "hybrid"]
                if snapshot and snapshot["config"]["dense"]
                else ["bm25"]
            )
            method = st.selectbox("Cách tìm kiếm", methods)
            if len(methods) == 1:
                st.caption("Kho hiện tìm bằng từ khóa. Tìm theo ngữ nghĩa cần chỉ mục tương ứng.")
            generate = st.checkbox(
                "Sinh câu trả lời bằng DeepSeek",
                value=False,
                help="Gửi câu hỏi và đoạn tài liệu tới API, có phí dịch vụ.",
            )
            if generate and not has_key("deepseek"):
                st.info("Cần đặt DEEPSEEK_API_KEY trong môi trường khởi chạy để sinh câu trả lời.")
            question = st.text_area("Câu hỏi")
            if st.button("Tìm trong học liệu", type="primary", disabled=not question.strip()):
                with st.spinner("Đang tìm bằng chứng…"):
                    st.session_state["result"] = answer_question(
                        store, question, selected or None, method, generate, settings
                    )
            result = st.session_state.get("result")
            if result:
                st.write(result["answer"])
                st.caption(f"Trạng thái: {result['status']} · {result['latency_ms']} ms")
                for row in result["evidence"]:
                    with st.expander(
                        f"[{row['evidence_id']}] {row['file']} — trang PDF {row['page']}"
                    ):
                        st.text(row["text"])
                        source = Path(row["source_path"])
                        if source.is_file():
                            server = source_server(str(settings.database.parent / "sources"))
                            st.link_button(
                                "Mở đúng trang PDF",
                                f"http://127.0.0.1:{server.server_port}/{row['version']}.pdf#page={row['page']}",
                            )
                            st.download_button(
                                "Tải PDF nguồn",
                                source.read_bytes(),
                                file_name=Path(row["file"]).name,
                                mime="application/pdf",
                                key=f"source-{result['run_id']}-{row['evidence_id']}",
                            )
                            st.caption(f"Trang PDF {row['page']} · vùng {row['region']}")
                        else:
                            st.warning("Nguồn của lượt hỏi này hiện không còn khả dụng.")
        with manage:
            st.subheader("Độ phủ tài liệu")
            st.dataframe(store.coverage(), hide_index=True, width="stretch")
            with st.expander("Đăng ký môn học"):
                with st.form("subject"):
                    name = st.text_input("Tên môn")
                    code = st.text_input("Mã học phần (nếu có)")
                    if st.form_submit_button("Thêm môn"):
                        try:
                            store.add_subject(name, course_code=code or None)
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
                if st.button("Nhập danh mục từ các thư mục học liệu hiện có"):
                    register_catalogue(store)
                    st.rerun()
            with st.expander("Nạp PDF từ kho học liệu"):
                sources = sorted((ROOT / "datamonhoc").rglob("*.pdf"))
                if sources and labels:
                    source = st.selectbox(
                        "Tài liệu",
                        sources,
                        format_func=lambda p: p.relative_to(ROOT / "datamonhoc").as_posix(),
                    )
                    target_subjects = st.multiselect(
                        "Gắn tài liệu với các môn", list(labels), format_func=labels.get
                    )
                    layout = st.selectbox("Bố cục", ["page-text", "slides-2x2"])
                    if st.button("Nạp và đưa vào chờ kiểm tra", disabled=not target_subjects):
                        try:
                            info = ingest_one(store, source, target_subjects, layout)
                            st.success(
                                "Đã xử lý. Kiểm tra và duyệt phiên bản bên dưới trước khi công bố."
                            )
                            st.json(info["summary"])
                        except (ValueError, OSError, RuntimeError) as error:
                            st.error(str(error))
            versions = store.list_versions()
            st.dataframe(
                [
                    dict(
                        version_id=v["version_id"],
                        file=Path(v["source_path"]).name,
                        status=v["status"],
                    )
                    for v in versions
                ],
                hide_index=True,
                width="stretch",
            )
            eligible = [v for v in versions if v["status"] in ("needs_review", "processed")]
            if eligible:
                choice = st.selectbox(
                    "Phiên bản cần kiểm tra",
                    eligible,
                    format_func=lambda v: (
                        f"{Path(v['source_path']).name} · {v['version_id'][:8]} · {v['status']}"
                    ),
                )
                artifact = store.artifact_for(choice["version_id"])
                st.json(json.loads((artifact / "summary.json").read_text(encoding="utf-8")))
                if st.button("Kiểm tra nguồn và offset"):
                    st.json(validate_artifact(artifact))
                with st.expander("Xem mẫu nội dung trước khi duyệt"):
                    with (artifact / "chunks.jsonl").open(encoding="utf-8") as stream:
                        for _, line in zip(range(3), stream):
                            row = json.loads(line)
                            st.caption(f"Trang {row['page']}, vùng {row['region']}")
                            st.text(row["text"])
                review_reason = st.text_input("Nhận xét kiểm tra / lý do duyệt")
                if st.button("Duyệt phiên bản", disabled=not review_reason.strip()):
                    try:
                        store.review_version(choice["version_id"], True, review_reason)
                        st.success("Đã duyệt; cần công bố để đưa vào tra cứu.")
                    except (ValueError, OSError) as error:
                        st.error(str(error))
                dense = st.checkbox(
                    "Tạo embedding cho snapshot mới (gửi nội dung tới OpenAI, có phí)"
                )
                if st.button("Công bố phiên bản đã duyệt"):
                    try:
                        published = publish_corpus(store, [choice["version_id"]], with_dense=dense)
                        st.success(f"Đã công bố {published['config']['documents']} tài liệu.")
                    except (ValueError, RuntimeError, OSError) as error:
                        st.error(str(error))
            active = store.get_snapshot()
            if active and active["versions"]:
                with st.expander("Rút tài liệu khỏi tra cứu"):
                    docs = {
                        r["document_id"]: store.get_version(r["version_id"])
                        for r in active["versions"]
                    }
                    doc = st.selectbox(
                        "Tài liệu đang hoạt động",
                        list(docs),
                        format_func=lambda d: Path(docs[d]["source_path"]).name,
                    )
                    removal_reason = st.text_input("Lý do rút tài liệu")
                    if st.button(
                        "Rút khỏi các lượt tra cứu mới", disabled=not removal_reason.strip()
                    ):
                        try:
                            publish_corpus(store, remove_document=doc, reason=removal_reason)
                            st.success(
                                "Đã rút khỏi snapshot mới. Bản nguồn cũ được giữ cho lịch sử trích dẫn."
                            )
                        except (ValueError, RuntimeError, OSError) as error:
                            st.error(str(error))
        with feedback:
            result = st.session_state.get("result")
            if result:
                with st.form("feedback"):
                    kind = st.selectbox(
                        "Loại góp ý",
                        [
                            "helpful",
                            "wrong_answer",
                            "missing_source",
                            "citation",
                            "scope",
                            "missing_document",
                            "other",
                        ],
                    )
                    comment = st.text_area("Nội dung góp ý")
                    evidence = st.text_input("Bằng chứng sửa: tài liệu, trang, nội dung")
                    if st.form_submit_button("Gửi góp ý"):
                        try:
                            store.submit_feedback(result["run_id"], kind, comment, evidence)
                            st.success("Đã lưu góp ý chờ duyệt.")
                        except ValueError as error:
                            st.error(str(error))
            else:
                st.info("Thực hiện một lượt tra cứu trước khi gửi góp ý.")
            st.caption(
                "Góp ý chưa duyệt không thay đổi học liệu hoặc câu trả lời. Màn hình duyệt dùng trên máy cục bộ."
            )
            pending = [f for f in store.list_feedback() if f["status"] == "pending"]
            if pending:
                item = st.selectbox(
                    "Góp ý chờ duyệt",
                    pending,
                    format_func=lambda f: f"{f['category']}: {f['comment'][:80]}",
                )
                st.write(item["evidence"])
                decision = st.radio("Quyết định", ["Chấp nhận", "Từ chối"])
                reason = st.text_input("Lý do quyết định")
                if st.button("Lưu quyết định", disabled=not reason.strip()):
                    try:
                        store.review_feedback(item["feedback_id"], decision == "Chấp nhận", reason)
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))
            st.dataframe(store.list_feedback(), hide_index=True, width="stretch")


if __name__ == "__main__":
    main()
