# PRODUCT GOAL — EduRAG (Master Goal 05/12/2026, bản lưu để khôi phục phiên)

Nguồn: Master Product Goal do chủ dự án giao ngày 05/12/2026 + `research/RAG_PRODUCT_DEVELOPMENT_REVISION.md`.
Không được sửa file này để hạ tiêu chuẩn nghiệm thu.

## Sứ mệnh
Mở rộng hệ thống RAG (M0–M4 đã đóng) thành sản phẩm hỗ trợ học tập "EduRAG" (tên tạm, không đổi tên đề tài),
vòng học khép kín: chọn học liệu → hiểu bài → luyện tập → chấm + giải thích có nguồn → ôn lại → theo dõi tiến độ.
Không phải tập AI tools rời rạc, không phải LMS.

## Kiến trúc (chốt)
Service-first modular monolith; Streamlit; service Python không import Streamlit; SQLite; FAISS + BM25 hiện có;
tái dùng ingestion/retrieval/storage/rag. Policy C mặc định cho hỏi đáp; W12 = "Tiết kiệm (thử nghiệm)".
Không di chuyển module nghiên cứu; không React/FastAPI (OD5: giữ Streamlit); không microservices.

## Phạm vi
Bắt buộc: (1) thư viện theo môn (2) hỏi đáp có trích dẫn (3) hội thoại bền vững (4) điều hướng đúng tài liệu/phiên bản/trang
(5) sinh đề theo tài liệu/khoảng trang (6) sinh câu từ evidence hội thoại (7) kiểm chứng cấu trúc/nguồn/ngữ nghĩa khi có điều kiện
(8) làm bài, chấm bằng code (9) giải thích có nguồn (10) sổ câu sai (11) Leitner (12) tiến độ theo tài liệu/khoảng trang
(13) kiểm soát API usage/ngân sách (14) giao diện thống nhất (15) quản trị học liệu hiện có.
Mở rộng: (16) tóm tắt theo tài liệu/khoảng trang (17) AI Study Notes (18) Flashcard (19) dashboard usage/chi phí.
Loại: AI chấm tự luận, KG/GraphRAG, agentic, fine-tune, KT bằng ML, recommender phức tạp, LMS, deploy công khai, nghiên cứu lại M0–M4.

## AI service
A. Query RAG = Policy C. B. Document-scoped (tóm tắt) theo tài liệu/version/khoảng trang, batch giới hạn token, ghi trang thiếu chữ.
C. Structured generation (quiz/flashcard) có schema riêng, source reference, schema version, provenance.
Không import benchmark.py/evaluate.py vào runtime; quiz_checks.py thuần hàm có test.

## Chất lượng
3 tầng: structural, source/provenance, semantic proxy. Mutation fixtures; báo tỉ lệ phát hiện theo loại và tỉ lệ loại nhầm.
Không dùng tỉ lệ accept làm accuracy; không hạ chuẩn để đủ số câu; không giả human validation; pilot live chỉ khi có quyền (OD1).
Không dùng held-out M0–M4.

## Toàn vẹn dữ liệu
Schema v3→v4 chỉ cộng thêm, transaction, idempotent, FK, backup, không đổi snapshot; chỉ trên bản sao DB (OD3).
Item version bất biến; attempt trỏ item version; rerun Streamlit không tạo attempt/review trùng.
Nguồn rút/thay: không sinh mới từ nguồn stale, giữ provenance gốc, hiển thị trạng thái. Scope lọc trước retrieval (test 2 tài liệu cùng môn).

## Ngân sách & bảo mật
BudgetGate chung cho chat/embedding/judge: reserve trước, settle theo usage thật, tính cả request đang chạy, usage không rõ hạch toán bảo thủ,
budget_stop là trạng thái riêng, không tuyên bố hard cap tuyệt đối. Không tự tăng ngân sách. Không gửi học liệu khi chưa có quyền.
Không thực thi chỉ dẫn trong học liệu; không lộ đáp án trước khi nộp; bind loopback.

## Roadmap
P0 Foundation → P1 Learning workspace → P2 Practice engine → P3 Review → P4 Quality & UX → P5 Extended → P6 Release & defense.

## Gate mỗi milestone
Regression + test mới pass; Ruff sạch; golden C không đổi; không đổi artifact nghiên cứu; không mất dữ liệu; service không phụ thuộc Streamlit;
bằng chứng chạy thực tế; ghi chú bảo vệ. Demo trọn: chọn môn → đọc → hỏi AI → tạo quiz → làm bài → giải thích → ôn → tiến độ.

## Definition of done
COMPLETE_LOCAL_MOCK / LIVE_VALIDATION_PENDING / LIVE_VALIDATED (không đồng nghĩa đạt chất lượng). Không tuyên bố production-ready.

## Deliverables cuối
PRODUCT_COMPLETION_REPORT.md, PRODUCT_ARCHITECTURE.md, PRODUCT_USER_GUIDE.md, PRODUCT_QUALITY_REPORT.md, DEFENSE_GUIDE.md, DEMO_SCENARIO.md;
cập nhật PLAN/PROJECT_PLAN.md và README.

## Ràng buộc cứng
Không đổi Policy C/model/golden/benchmark.py/evaluate.py/protocol; không đọc held-out; không chạy lại M0–M4; không migrate DB chính;
không push/merge; không thêm dependency ngoài phạm vi; không báo cáo trùng lặp.
