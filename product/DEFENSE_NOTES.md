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

## P2 — Luyện tập

**Đã xây dựng:** sinh đề (offline cloze có nhãn; live qua `generation.live_json`, cần 3 điều kiện mới chạy), kiểm tra 3 tầng, câu hỏi lưu bất biến, chấm phía server, chat → quiz từ evidence đã lưu (không truy xuất lại).

**Quy tắc:** một câu chỉ được lưu khi quote nằm nguyên văn trong chunk nguồn, đúng trang, thuộc phiên bản đang hoạt động. Thiếu câu thì báo thiếu kèm lý do loại, không hạ chuẩn. Nộp lại cùng `submission_token` thì trả về bài cũ.

**Câu hỏi:** *Validator có thay người duyệt được không?* — Không. Distractor vô lý bị loại 0/10, đảo phủ định chỉ gắn cờ (quality report §2).

## P3 — Ôn tập

**Quy tắc:** câu đúng ngay lần đầu trong bài không vào hàng đợi. Câu sai vào hộp 1. Đúng thì lên hộp, sai thì về hộp 1, khoảng cách 1/2/4/8/16 ngày. `event_key` duy nhất nên Streamlit rerun không cộng lịch hai lần. Nguồn bị rút thì mục đó được liệt kê nhưng không bao giờ đến hạn.

## P4 — Chất lượng

**Bằng chứng:** mutation report, lô 17 tài liệu chọn bằng manifest cố định, AppTest kiểm trang không chứa đáp án trước khi nộp. Ảnh chụp thật phát hiện câu hỏi sinh từ footer slide; đã thêm `quiz.boilerplate` (câu lặp trên ≥3 trang bị loại) kèm test.

**Câu hỏi:** *167/170 là độ chính xác?* — Không. Đó là số câu qua validator. Công cụ tự xem 10 câu mẫu thì chỉ khoảng 4 câu có giá trị học tập.

**Cải thiện generator (cloze-v3).** Tách lô phát triển (13 tài liệu, `dev_manifest.json`) khỏi lô đánh giá (17 tài liệu). Chỉ khuyết thuật ngữ Latin hoặc cụm tiếng Việt 2 âm tiết lặp lại và không cắt ngang từ (so tần suất cặp âm tiết liền kề). Bỏ câu trích dẫn, hàng bảng, câu cụt. Distractor cùng loại, không gần trùng. Lô đánh giá: v1 167/170 (~4/10 tốt) → v2 65/170 (7/17 tài liệu) → v3 118/170 (14/17 tài liệu, tự xem ~13/20 tốt).

**Câu hỏi:** *Sao số câu giảm mà lại tốt hơn?* — Vì generator không còn hạ chuẩn để đủ số câu. Thiếu thì báo thiếu. Lô đánh giá đã chạy ba lần, điều này được ghi rõ trong báo cáo.

## P5 — Mở rộng

Tóm tắt duyệt hết các chunk của khoảng trang theo thứ tự (khác top-k của hỏi đáp), mỗi ý có số trang. Kết quả thiếu thì không cache. Thẻ ghi nhớ có trích dẫn nguyên văn và tự vào hàng đợi ôn. Dashboard chỉ hiện token, không quy ra tiền vì chưa có bảng giá.

## P7–P10 (06/12)

**P7 Live AI.** Quiz, tóm tắt, thẻ có đường live qua `generation.live_json`, chỉ chạy khi đủ 3 điều kiện (cờ trong PRODUCT_BUDGET, biến môi trường, key). Câu live qua tầng ngữ nghĩa `mcq-proxy-v2` (đáp án đúng, duy nhất, distractor hợp lý). Lỗi provider ⇒ `semantic_unavailable`, câu bị loại. Live không ra kết quả ⇒ fallback offline có nhãn. Tất cả kiểm bằng fake provider; chưa chạy provider thật (D1).

**Câu hỏi:** *Trần ngân sách có thật sự chặn?* — Đặt trước trước mỗi lần gửi, tính cả yêu cầu đang bay ở phiên khác, có trần ngày và trần tổng. Không tuyệt đối: yêu cầu đã gửi thì không thu hồi được.

**P8 Holdout.** Chốt mọi phiên bản và rubric ở commit 6ccbea5, rồi mới chạy. 11 tài liệu không trùng dev/đánh giá. Offline: 57/110 câu, citation 57/57. Không chỉnh rồi chạy lại trên holdout này.

**Câu hỏi:** *Sao không tự chấm 57 câu?* — Agent tự chấm không phải người duyệt độc lập; rubric ghi rõ HUMAN_REVIEW_PENDING.

**P9 Vòng học.** Tiến độ liệt kê khoảng trang đúng dưới 70%, nút *Luyện lại phần này* tạo đề đúng khoảng đó. Thẻ thống kê riêng. Kiểm tra UI thật phát hiện đề luyện lại thiếu câu nhưng không báo, đã sửa.

**P10 Độ tin cậy.** Escape markdown; cách ly TCVN3; `distractor_near_copy` (giữ dấu `.`/`,` để "4,2 ms" ≠ "42 ms"); luật "lạc đề" bị bỏ vì loại nhầm 5/10; migration giữ khoá EXCLUSIVE trước khi backup (trước đó có khe mất dữ liệu nếu phiên khác ghi sau backup).
