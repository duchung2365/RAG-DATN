# Kiến trúc sản phẩm EduRAG

Modular monolith, chạy cục bộ (Streamlit, bind 127.0.0.1), một file SQLite. Không thêm dependency mới.

```
app.py (Tra cứu, Quản lý, Nghiên cứu, điều hướng)      learning_ui.py (Thư viện, Luyện tập, Ôn tập, Tiến độ, Ghi chú)
        │                                                   │   chỉ hiển thị; không có quy tắc nghiệp vụ
        └──────────────────────┬────────────────────────────┘
                               ▼
code/edu/  (thuần Python, có test bảo đảm không import streamlit)
  chat.py        hỏi đáp → rag.answer_question (Policy C, instrument=True) / W12; lưu hội thoại
  budget.py      BudgetGate: đặt trước (BEGIN IMMEDIATE) → đối soát usage thật; kênh qa / product
  library.py     môn → tài liệu → trang; trạng thái nguồn; scoped_chunks (lọc version/trang/chunk)
  generation.py  cổng gọi AI cho sinh nội dung: cần cờ PRODUCT_BUDGET + EDURAG_LIVE_GENERATION=1 + key
  quiz_checks.py kiểm tra 3 tầng: cấu trúc · nguồn (quote nguyên văn trong chunk, đúng trang, nguồn còn hoạt động) · từ vựng
  quiz.py        sinh (offline cloze / live), lưu bất biến, chấm phía server, chat → quiz
  review.py      Leitner 5 hộp (1/2/4/8/16 ngày), hàng đợi, sổ câu sai, tiến độ
  summary.py     tóm tắt theo khoảng trang (duyệt hết chunk theo thứ tự, theo lô), cache theo phiên bản
  flashcards.py  thẻ thuật ngữ có trích dẫn nguyên văn → vào hàng đợi ôn
  notes.py       ghi chú tự viết / câu trả lời AI / tóm tắt, kèm nguồn
  usage.py       số liệu ngân sách theo ngày và ledger theo lượt hỏi
  quality.py     báo cáo mutation + lô đánh giá offline
  db.py          schema v4 (chỉ cộng thêm) + migrate/copy/restore
                               ▼
lõi RAG giữ nguyên: rag.py · retrieval.py (thêm tham số lọc mặc định None) · telemetry.py (thêm móc gate) · storage.py
```

## Dữ liệu (schema v4, cộng thêm vào v3)

| Nhóm | Bảng | Điểm chính |
|---|---|---|
| Hội thoại | conversations, messages | lưu nguyên kết quả (result_json) + run_id; tải lại sau khi khởi động lại |
| Luyện tập | quiz_sets, quiz_items, quiz_item_versions, attempts, attempt_answers | phiên bản câu hỏi bất biến (trigger chặn UPDATE); `submission_token` UNIQUE ⇒ nộp lại không chấm hai lần |
| Ôn tập | review_state, review_events, flashcards | `event_key` UNIQUE ⇒ rerun không cộng lịch hai lần; "stale" suy ra từ snapshot đang dùng, không lưu |
| Nội dung | summaries, notes | cache tóm tắt theo khóa sha256(phiên bản, trang, snapshot, generator, schema) |
| Chi phí | usage_daily | reserved + settled theo ngày/kênh, đếm usage không rõ và số lần bị chặn |
| Khác | users (local), audit_log | một người dùng cục bộ |

## Bất biến được kiểm bằng test

- Policy C mặc định, đầu ra không đổi khi bật ledger/gate (golden `c_golden.json`).
- Đáp án và giải thích không có trong trang trước khi nộp (`quiz.items(reveal=False)`; AppTest kiểm nội dung trang).
- Câu hỏi chỉ được lưu khi quote nằm nguyên văn trong chunk nguồn đúng trang, thuộc phiên bản đang hoạt động.
- Lọc phạm vi xảy ra trước xếp hạng; hai tài liệu cùng môn không lẫn nhau (bm25/hybrid/dense).
- DB v3 không tự nâng cấp khi mở; migration một transaction, có kiểm số bản ghi và rollback.
- Không có lời gọi mạng trong test (conftest chặn socket).
