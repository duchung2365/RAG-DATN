# DEFENSE NOTES (mỗi milestone một mục ngắn)

## P0 — Nền tảng sản phẩm

**Đã xây dựng:** package `code/edu/` (service thuần Python), `BudgetGate` theo ngày, hội thoại lưu bền vững, nhãn W12 "Tiết kiệm (thử nghiệm)", bộ lọc phạm vi tài liệu/trang trong retrieval.

**Tại sao:** UI cũ gọi thẳng lõi RAG, không đo chi phí ở chế độ "Chuẩn" (chỉ 2/345 lượt có ledger) và không giới hạn chi phí theo ngày. Hội thoại mất khi tắt ứng dụng.

**Kiến trúc:** `app.py` (Streamlit) → `edu.chat.ask()` → `rag.answer_question(..., instrument=True)` (đúng đường Policy C, chỉ thêm ledger) → kết quả lưu `query_runs` (như cũ) + `messages` (mới). Mọi request có trả phí đi qua `telemetry.before_request(kind, estimate)`; khi có gate thì gate **đặt trước** (reserve) token ước lượng trong `BEGIN IMMEDIATE`, sau khi provider trả lời thì **đối soát** (settle) theo usage thật.

**Quy tắc chính:**
- Ước lượng chat = số ký tự prompt / 2 + `max_tokens` (bảo thủ). Embedding = đếm token chính xác bằng tiktoken.
- Đã dùng = settled + reserved (kể cả request đang chạy ở phiên khác) ⇒ hai phiên đồng thời không cùng lọt trần.
- Provider không trả usage ⇒ tính trọn phần đã đặt trước, tăng `unknown_usage_count` (không bao giờ tính là 0).
- Vượt trần ⇒ `BudgetExceeded` trước khi gửi; dịch vụ chat trả trạng thái riêng `budget_stop`, không phải "thiếu bằng chứng".
- Trần: hỏi đáp 300.000 token/ngày (OD-B); kênh sinh quiz/tóm tắt = 0 vì chưa có quyền (OD1).

**Source code quan trọng:** `code/edu/budget.py`, `code/telemetry.py` (`before_request`, `gated`, `record_call`), `code/edu/chat.py`, `code/retrieval.py` (`snapshot_chunks` có `version_ids/page_range/chunk_ids`).

**Câu hỏi có thể gặp:**
- *Bật ledger có làm câu trả lời khác đi không?* — Không. Test `test_instrumented_runs_match_golden_on_original_fields` và `test_gate_does_not_change_reference_answers` so với golden C cố định (`c_golden.json`) trên 8+ kịch bản.
- *Trần có tuyệt đối không?* — Không. Request đã gửi không thu hồi được và provider có thể tính nhiều hơn ước lượng; vì vậy gọi là trần "đặt trước bảo thủ", không phải hard cap. Retry tự động của SDK đã tắt (`max_retries=0`).
- *Vì sao không đổi Policy C?* — Nghiên cứu M4 cho W12 kết quả inconclusive (Δ gc −5,7 pp, p95 +8,8 s), nên C giữ mặc định; W12 chỉ là tùy chọn có nhãn thử nghiệm.

## P1 — Không gian học tập (nền dữ liệu)

**Đã xây dựng:** schema v4 (15 bảng mới, chỉ cộng thêm) + lệnh `python -m edu.db migrate`, lệnh `copy` tạo bản sao nhất quán; thư viện (môn → tài liệu → trang); trạng thái nguồn (đang dùng / có bản mới / đã rút).

**Quy tắc:** migration chỉ từ v3 đầy đủ, backup bằng sqlite backup API trước, một transaction, kiểm tra số bản ghi 12 bảng cũ + snapshot hoạt động + `foreign_key_check` trước khi COMMIT, `integrity_check` sau; chạy lần hai trả `already_v4`. DB v3 **không bao giờ** tự nâng cấp khi mở. Phiên bản câu hỏi luyện tập được khóa bằng trigger chặn UPDATE.

**Bằng chứng:** bản sao `runtime/product_demo/app.sqlite3` migrate thành công (19 môn, 192 tài liệu, 345 query_runs giữ nguyên; snapshot 6916b5ee…), hash DB chính trước/sau = `9b3d256a…8ffd`.

**Câu hỏi:** *Nếu migration hỏng giữa chừng?* — Transaction rollback (test giả lập số bản ghi thay đổi ⇒ DB vẫn v3, không có bảng mới); ngoài ra có file backup và `edu.db.restore_from`.
