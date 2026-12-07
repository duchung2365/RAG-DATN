# Báo cáo tổng hợp cuối — EduRAG (06/12/2026)

| Cấp kiểm chứng | Trạng thái |
|---|---|
| Software Verification | **PASS**: 243 test + 228 subtest, Ruff sạch, AppTest J1–J6, kiểm tra giao diện thật |
| Live AI Validation | **Đã chạy, KHÔNG ĐẠT ngưỡng**: 80/110 câu, citation 80/80; agent review 41% dùng được < 80% |
| Human Quality Validation | **PENDING**: chưa có người duyệt (chỉ có agent review) |
| User Pilot | **USER_PILOT_PENDING** |

Bản cục bộ cho một người dùng, **không phải production-ready**. Nhánh `product/p0-foundation`, commit cục bộ, chưa push, chưa merge. Mọi số liệu lấy từ chạy thật trên máy cục bộ.

## 1. Tổng quan

Đề tài gồm hai phần:
- **Nghiên cứu RAG (M0–M4, đã đóng 01/12).** Xây dựng chatbot hỏi đáp học liệu có trích dẫn, rồi kiểm tra xem có thể dùng policy truy xuất rẻ hơn mà không giảm chất lượng hay không.
- **Sản phẩm EduRAG (P0–P10, 05–06/12).** Biến lõi hỏi đáp thành một vòng học khép kín:

> Thư viện → Tóm tắt / Hỏi đáp → Quiz → Chấm → Giải thích có nguồn → Ôn tập → Tiến độ → Luyện lại phần yếu

Nguyên tắc xuyên suốt:
- Mọi câu hỏi, ý tóm tắt và thẻ đều truy về câu nguyên văn ở đúng trang của đúng phiên bản tài liệu.
- Thiếu thì báo thiếu, không hạ chuẩn để đủ số lượng.
- Không công bố số nào chưa kiểm chứng.

Kho học liệu: 192 PDF ở 19 môn. Snapshot đang dùng có 145 PDF, 5.969 chunk, 17 môn.

## 2. Chức năng

| Nhóm | Chức năng | Trang |
|---|---|---|
| Học liệu | Lọc theo môn, đọc từng trang (ảnh + chữ), mở PDF đúng trang, tìm trong tài liệu; cảnh báo trang mã TCVN3 | Thư viện |
| Hiểu bài | Hỏi đáp có trích dẫn (Policy C), hội thoại lưu bền; tóm tắt theo khoảng trang có số trang | Tra cứu, Thư viện |
| Luyện tập | Sinh đề theo tài liệu/khoảng trang hoặc từ câu trả lời; làm bài; đáp án chỉ lộ sau khi nộp; chấm phía server | Luyện tập |
| Giải thích | Đáp án đúng, giải thích, trích nguyên văn, *Mở trang nguồn*, *Hỏi AI về câu này* | Kết quả bài làm |
| Ôn tập | Sổ câu sai, Leitner 5 hộp (1/2/4/8/16 ngày), thẻ ghi nhớ vào cùng hàng đợi | Ôn tập |
| Tiến độ | Tỉ lệ đúng, độ phủ trang theo tài liệu và khoảng trang; thẻ thống kê riêng; *Luyện lại phần này* cho khoảng < 70% | Tiến độ |
| Bổ trợ | Ghi chú tìm kiếm được, bảng token theo ngày | Ghi chú, Tiến độ |
| Quản trị | Nhập, duyệt, OCR, công bố snapshot (có từ trước) | Quản lý |

Sinh nội dung có hai chế độ:
- **Offline (mặc định, có nhãn "Offline – không dùng AI").** Dùng cloze-v3, definition-v2 và extractive-v2.
- **Live.** Chỉ bật khi chủ dự án cấp quyền và đặt ngân sách. Nếu live không ra kết quả thì rơi về offline, vẫn có nhãn.

## 3. Kiến trúc

Modular monolith gồm Streamlit, SQLite, FAISS và BM25. Không thêm dependency.

- **Giao diện:** `app.py` và `learning_ui.py`, chỉ hiển thị. Mọi văn bản học liệu đi qua `safe()` để escape markdown.
- **Service:** `code/edu/` là Python thuần. Có test bảo đảm module này không import Streamlit. Các thành phần:
  - `chat`, `library`, `quiz`, `quiz_checks`, `review`;
  - `summary`, `flashcards`, `notes`;
  - `budget`, `generation`, `usage`, `quality`;
  - `text` (heuristic dùng chung), `db` (schema v4 và migration).
- **Lõi nghiên cứu giữ nguyên:** `rag.py`, `retrieval.py`, `storage.py`, `telemetry.py`. Chỉ thêm tham số lọc và móc gate, đều có giá trị mặc định không đổi hành vi.

Các cơ chế chính:

| Cơ chế | Cách làm |
|---|---|
| Kiểm tra câu hỏi 3 tầng | Cấu trúc → nguồn (quote nguyên văn trong chunk, đúng trang, phiên bản đang hoạt động) → từ vựng / ngữ nghĩa (live) |
| Bất biến dữ liệu | Phiên bản câu hỏi không sửa được (trigger chặn UPDATE); `submission_token` và `event_key` UNIQUE nên rerun không chấm hay cộng lịch hai lần |
| BudgetGate | Đặt trước trong BEGIN IMMEDIATE trước mỗi lần gửi, đối soát theo usage thật; usage không rõ thì tính trọn. Có trần ngày và trần tổng, tính cả yêu cầu đang bay. Trần hỏi đáp 300k/ngày, trần sản phẩm 0 |
| Nguồn bị rút | Câu hỏi và thẻ cũ gắn nhãn "stale", không đến hạn ôn, không sinh câu mới từ nguồn đó |
| TCVN3 | Phát hiện ký tự đặc trưng trên ngưỡng 0,5% → cách ly khỏi quiz, thẻ và tóm tắt; UI cảnh báo |
| Migration v3 → v4 | Chỉ cộng thêm bảng. Giữ khoá EXCLUSIVE từ lúc backup đến COMMIT, có kiểm số bản ghi, `integrity_check` và rollback. DB đang bị phiên khác dùng thì từ chối |

Chi tiết: `PRODUCT_ARCHITECTURE.md`.

## 4. Kết quả nghiên cứu RAG (M0–M4)

Nguồn: `research/RAG_FINAL_RESEARCH_REPORT.md`, protocol LOCKED v1.

**Câu hỏi nghiên cứu.** Có policy truy xuất rẻ hơn C (pool hybrid 20, mở rộng truy vấn, LLM chọn ≤ 5 đoạn, bổ sung coverage) mà độ đúng có căn cứ (gc) không giảm quá δ = 8 pp hay không?

**Benchmark.** 156 câu do Claude soạn, kiểm tự động, chưa có người duyệt. Chia theo tài liệu: dev 66 câu, held-out 90 câu (79 câu có đáp án).

**Kết quả trên dev.** W12 (bỏ bước chọn, lấy thẳng top-12) là ứng viên rẻ nhất: giảm 65% prompt token và 40% độ trễ trung vị, gc chênh −1,0 pp.

**Kết quả trên held-out.**
- W12 vẫn giảm 65% token và 46% độ trễ.
- gc: W12 đạt 85,4%, C đạt 91,1%, Δ = −5,7 pp, khoảng một phía [−12,2; +0,7] pp.
- Kết luận là **inconclusive**: cần khoảng 172 câu có đáp án mới đủ.

**Các câu hỏi khác.**
- Policy thích ứng K0 không tốt hơn đối chứng tĩnh.
- Trường `coverage` do mô hình tự báo có độ nhạy 0,381, không đủ tin cậy.

**Quyết định.**
- Sản phẩm giữ **C** làm mặc định.
- W12 chỉ là "Tiết kiệm (thử nghiệm)".
- Mọi phát biểu chất lượng là theo judge tự động `gpt-4o-mini`, chưa hiệu chuẩn với người.

## 5. Kiểm thử sản phẩm

**Kiểm thử tự động.**
- 243 test và 228 subtest, chạy không có mạng. Ruff sạch. Policy C so khớp golden.
- 49 test sản phẩm: foundation 14, learning 16, extended 19.
- AppTest J1–J6. J6 đi trọn vòng từ Thư viện đến *Luyện lại phần này*.

**Mutation testing validator** (fixture tổng hợp, không phải học liệu):

| Loại lỗi | Kết quả |
|---|---|
| Lỗi cấu trúc / nguồn (schema, số phương án, trùng, sai trang, quote giả, chunk lạ, nguồn rút) | 10/10 mỗi loại |
| Lộ đáp án, prompt injection, distractor gần trùng | 10/10 |
| Distractor vô lý | 0/10 ở tầng code (cần tầng ngữ nghĩa) |
| Đảo phủ định | 0 loại, 9 gắn cờ |
| Loại nhầm câu hợp lệ | 0/10 |

**Chất lượng sinh offline.**

| Lô | Vai trò | Kết quả |
|---|---|---|
| Phát triển (13 tài liệu) | Chỉnh heuristic | — |
| Đánh giá (17 tài liệu, chạy 3 lần nên không còn "mù") | So phiên bản | cloze-v1 167/170 (~4/10 tốt khi tự xem) → v3 118/170, 14/17 tài liệu (~13/20 tốt khi tự xem) |
| **Holdout P8 (11 tài liệu, chốt trước, chạy 1 lần)** | Kết quả báo cáo | Quiz 57/110, 8/11 tài liệu; citation kiểm lại 57/57; tóm tắt 221/221 ý có trang, độ phủ 0,917–1,0; thẻ 75/110, citation 75/75; 0 token; trung vị 42 ms |

- "Tự xem" là người làm tự đánh giá, **không** phải người duyệt.
- Holdout đo được grounding theo cấu trúc và tính toàn vẹn của citation.
- Holdout offline chỉ đo grounding cấu trúc. Độ đúng, tính duy nhất, distractor, độ hữu ích của câu live có agent review ở §6; câu offline chưa được duyệt.

**Kiểm tra giao diện thật (Chrome, 06/12).**
- Đi trọn vòng: tạo đề → nộp → giải thích có nguồn → Tiến độ → *Luyện lại phần này*.
- Phát hiện và sửa một lỗi: đề luyện lại thiếu câu nhưng không báo.
- Hai lỗi trước đó cũng tìm ra qua ảnh chụp và đã sửa: câu hỏi sinh từ footer, chỉ số dễ hiểu nhầm.

Chi tiết: `PRODUCT_QUALITY_REPORT.md`.

## 6. Live AI (chủ dự án duyệt ngân sách 07/12)

**Cấu hình.** Trần kênh sinh nội dung 500k token/ngày, 1M token tổng, model `gpt-4o-mini`. Bật bằng `EDURAG_LIVE_GENERATION=1`. AI lỗi hoặc chạm trần thì tự rơi về offline có nhãn.

**Holdout live** (11 tài liệu đã chốt từ 6ccbea5, chạy một lần trên bản sao DB):

| Chỉ số | Live | Offline (so sánh) |
|---|---|---|
| Câu qua validator + tầng ngữ nghĩa | 80/110, 11/11 tài liệu | 57/110, 8/11 tài liệu |
| Citation quiz kiểm lại | 80/80 | 57/57 |
| Thẻ / citation | 104/110 / 104/104 | 75/110 / 75/75 |
| Tóm tắt | 195/195 ý trích đúng đoạn, đúng trang (ý viết lại, hỗ trợ ngữ nghĩa chưa đo) | 221/221 ý trích nguyên văn |
| Token thật | 337.239 | 0 |
| Độ trễ mỗi lần sinh | trung vị 28,8 s, tối đa 75,8 s | trung vị 42 ms |

**Agent review** (agent tự duyệt theo yêu cầu chủ dự án, rubric đóng băng; **không phải người duyệt**):

| Tiêu chí | grounded | correct | unique | distractors | useful | **dùng được** |
|---|---|---|---|---|---|---|
| Tỉ lệ (n = 80) | 98,8% | 96,3% | 85,0% | 80,0% | 65,0% | **41,3%** (Wilson 95%: 31–52%) |

- **Không đạt ngưỡng ≥ 80% đã chốt trước.** Live AI Validation ghi là *đã chạy, không đạt*, không ghi PASS.
- Câu AI đúng nội dung gần hết, nhưng nhiều câu hỏi vụn (mục lục, email, năm, tên hàm), distractor lạc đề hoặc dễ loại, vài câu có hai đáp án đúng.
- Không chỉnh prompt rồi chạy lại trên holdout này. Cải thiện cần prompt mới + holdout mới.
- Giới hạn của agent review: chỉ xem câu + quote, cùng họ mô hình với hệ thống, một người chấm. HUMAN_REVIEW_PENDING vẫn giữ.

**Trên giao diện thật:** tài liệu "01-tongquan-kientruc" (offline 0 câu) được AI tạo 5/5 câu trong khoảng 30 giây, có nhãn và lý do loại câu; đáp án ẩn trước khi nộp.

## 7. Giới hạn

- Chất lượng câu offline có hạn:
  - Còn cụm chung chung và câu cụt.
  - 3/11 tài liệu holdout không ra câu.
  - Ký tự font đặc biệt (ví dụ U+F0E0) được trích nguyên văn và hiển thị thành ô vuông.
- Validator không bắt được distractor vô lý hay đảo phủ định nếu không có tầng ngữ nghĩa. **Qua validator ≠ đúng.**
- TCVN3 chỉ được cách ly, chưa chuyển mã. Tài liệu `c04-requirements-2` không dùng được cho quiz.
- BudgetGate là trần bảo thủ, không tuyệt đối: yêu cầu đã gửi không thu hồi được, và provider có thể tính nhiều hơn ước lượng.
- Một người dùng cục bộ (127.0.0.1): không có xác thực, không đo tải, không triển khai.
- DB chính `runtime/app.sqlite3` đã lên v4 ngày 07/12 (backup `runtime/backups/app_before_v4_20261207T080747Z.sqlite3`).
- Câu live chỉ 41% đạt cả 5 tiêu chí (agent review); sinh live chậm (30–75 s/lần) và tốn token.
- Benchmark nghiên cứu do Claude soạn và judge tự động. Kết luận W12 inconclusive.

## 8. Demo (khoảng 8 phút, DB chính, AI bật)

Kịch bản đầy đủ ở `DEMO_SCENARIO.md`, ảnh dự phòng ở `screenshots/`.

0. Chạy app (`PRODUCT_USER_GUIDE.md` §1, có `EDURAG_LIVE_GENERATION=1`); tạo sẵn một đề AI vì mỗi đề mất 30–60 s.
1. **Tra cứu:** hỏi đáp có trích nguồn, rồi *Tạo câu luyện tập từ câu trả lời này*.
1b. **Luyện tập → Tạo đề mới:** "01-tongquan-kientruc" — offline 0 câu, AI 5/5 câu có nhãn.
2. **Thư viện:** mở tài liệu, *Mở PDF* đúng trang, tóm tắt trang 1–10 (lần hai lấy từ cache).
3. **Luyện tập:** chọn "06-tinhchiuloi-vie", tạo 5 câu, cố ý trả lời sai, *Nộp bài*, xem giải thích và trang nguồn.
4. **Ôn tập:** xem sổ câu sai và phiên ôn Leitner.
5. **Tiến độ:** xem *Phần cần luyện lại*, bấm *Luyện lại phần này*.
6. **Kết:** nêu bốn cấp kiểm chứng: phần mềm đạt, live đã chạy nhưng chưa đạt ngưỡng, người duyệt và pilot còn chờ.

## 9. Kiến thức bảo vệ

| Câu hỏi | Trả lời |
|---|---|
| Sản phẩm có làm hỏng kết quả nghiên cứu? | Không. Policy C, model, benchmark, golden và snapshot giữ nguyên; test so khớp golden. |
| Câu hỏi luyện tập có đúng không? | Citation đúng 100% (kiểm lại). Câu live: agent review đúng 96%, nhưng chưa có người duyệt nên không công bố là độ chính xác. |
| Câu AI tốt đến đâu? | Holdout: 80/110 câu, citation 80/80; agent review đúng 96% nhưng chỉ 41% dùng được < ngưỡng 80%. Chưa có người duyệt. |
| Holdout khác lô đánh giá ra sao? | Lô đánh giá đã chạy 3 lần nên không còn "mù". Holdout chốt mọi phiên bản trước, không trùng tài liệu và chỉ chạy một lần. |
| Ngân sách chặn thế nào? | Đặt trước trước mỗi lần gửi, trong transaction, tính cả yêu cầu đang bay; trần ngày và trần tổng; SDK không tự retry. |
| Học liệu chứa mã độc / chỉ dẫn lạ? | Markdown bị escape, không tải tài nguyên ngoài; chỉ dẫn trong câu hỏi bị validator loại (10/10). Agent không làm theo nội dung học liệu. |
| Dữ liệu cũ an toàn? | DB chính chưa migrate. Migration chỉ cộng thêm bảng, có khoá, backup, kiểm tra và rollback. |
| Vì sao W12 chưa thay C? | Held-out inconclusive (Δ −5,7 pp, cận dưới −12,2 pp vượt δ = 8 pp). |

**Không được nói:**
- "Câu hỏi đã được giảng viên xác nhận".
- "Độ chính xác quiz 52% / 69% / 98%" (đó chỉ là số câu qua validator).
- "Live AI đạt yêu cầu" hoặc "câu hỏi đã được duyệt" (chỉ có agent review).
- "W12 tốt hơn C".
- "Production-ready".

Ghi chú theo milestone: `DEFENSE_NOTES.md`, `DEFENSE_GUIDE.md`.

---
Chương trình sản phẩm kết thúc sau P10. Còn lại chỉ người duyệt (D2) và pilot; không mở milestone mới.
