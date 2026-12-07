# Báo cáo chất lượng EduRAG — cập nhật 06/12/2026 (P7–P10)

## 0. Bốn cấp kiểm chứng

| Cấp | Trạng thái | Căn cứ |
|---|---|---|
| Software Verification | **PASS** | 243 test + 228 subtest, Ruff sạch, AppTest J1–J6, kiểm tra UI thật trên Chrome (§4) |
| Live AI Validation | **ĐÃ CHẠY, KHÔNG ĐẠT NGƯỠNG** | D1 cấp 07/12. Holdout live: 80/110 câu, citation 80/80; agent review: 41% câu dùng được < ngưỡng 80% (§3c) |
| Human Quality Validation | **PENDING (D2)** | `reviewer_verdict` trống. Có agent review (không thay người duyệt) |
| User Pilot | **USER_PILOT_PENDING** | Không có người tham gia |

Không cấp nào chưa thực hiện được ghi PASS.

Mọi số liệu dưới đây lấy từ chạy thật ở máy cục bộ. Không có số nào do người duyệt xác nhận, và **tỉ lệ qua validator không phải độ chính xác**.

## 1. Kiểm thử tự động

- `pytest` (06/12): **243 passed, 228 subtests passed** (khoảng 90 giây, chặn mọi kết nối mạng). Ruff check sạch.
- Có 49 test sản phẩm (foundation 14, learning 16, extended 19). Mô tả dưới đây là mốc 05/12; phần thêm của P7–P10 ở cuối mục.
- Mốc 05/12 có 39 test sản phẩm:
  - `test_product_foundation.py` (13): schema/migration, BudgetGate, golden C, phạm vi, hội thoại.
  - `test_product_learning.py` (16): quiz, chấm, Leitner, stale, chat → quiz, live gate, footer lặp, không khuyết âm tiết tiếng Việt lẻ/trích dẫn/hàng bảng, distractor cùng loại, cụm tiếng Việt không cắt ngang từ.
  - `test_product_extended.py` (10): tóm tắt, thẻ (bỏ tiêu đề, câu cụt, ký hiệu), ghi chú, usage, và 5 hành trình AppTest.
- Các hành trình E2E bằng AppTest:
  - J1: mọi trang học tập hiển thị được trạng thái rỗng.
  - J2: Thư viện → đọc → tóm tắt → lưu ghi chú; lượt hỏi đáp đã lưu → tạo câu luyện tập.
  - J3: làm bài, đáp án không có trong trang trước khi nộp; nộp → kết quả → câu sai vào Ôn tập và Tiến độ.
  - J4: phiên ôn tập chấm câu đến hạn và thẻ đúng một lần (chạy lại trang không chấm lại); sổ câu sai → "Hỏi AI về câu này".
  - J5: Ghi chú: thêm, tìm, xóa.
- Toàn bộ bộ test cũ vẫn pass, Policy C so khớp golden.
- Thêm ở P7–P10:
  - Fake provider cho quiz, tóm tắt, thẻ: live thành công, lỗi provider, trần ngân sách, fallback offline.
  - Trần tổng mọi ngày (đồng hồ giả lập qua nhiều ngày).
  - Migration từ chối khi DB đang bị khoá, không để lại backup dở.
  - Escape markdown (ảnh/link trong học liệu không được render).
  - Cách ly TCVN3, stale source, citation kiểm lại.
  - J6: Thư viện → tóm tắt → quiz → nộp → ôn → Tiến độ → *Luyện lại phần này*; đề luyện lại thiếu câu thì phải báo.

## 2. Validator câu hỏi — mutation testing

Nguồn: `product/quality/mutation_report.json`. Fixture gồm 10 câu tổng hợp do công cụ tự viết (không phải học liệu, chưa người duyệt). Mỗi câu được làm hỏng theo từng kiểu lỗi.

| Kiểu lỗi | Tầng dự kiến bắt | Bị loại / 10 |
|---|---|---|
| schema, số phương án, phương án trùng, answer_index, quote không có trong chunk, chunk lạ, sai trang, nguồn không còn hoạt động | code | 10/10 mỗi loại |
| đáp án lộ trong câu hỏi, chèn chỉ dẫn (prompt injection) | code (một phần) | 10/10 |
| sai đơn vị | code (một phần) | 1/1 câu có đơn vị |
| đáp án sai nhưng quote thật | ngữ nghĩa | 10/10* |
| nhiều đáp án đúng | ngữ nghĩa (proxy) | 10/10* |
| distractor gần trùng đáp án (mới, quiz-checks-v2) | code (một phần) | 10/10 |
| đảo phủ định | ngữ nghĩa | 0 loại, 9 gắn cờ |
| distractor vô lý | ngữ nghĩa (yếu) | **0/10** ở tầng code; tầng ngữ nghĩa có `distractors_plausible` nhưng chưa chạy thật |

Câu hợp lệ bị loại nhầm: **0/10**.

\* Hai dòng có dấu sao trông mạnh hơn thực tế. Fixture chép đáp án nguyên văn từ quote, nên proxy từ vựng (độ phủ token) bắt được. Với câu diễn đạt lại, proxy này sẽ yếu hơn nhiều. Tầng ngữ nghĩa bằng LLM **chưa chạy** vì chưa có quyền OD1.

## 3. Lô đánh giá offline (tách lô phát triển / lô đánh giá)

**Quy trình.**
- Lô đánh giá (`quality/batch_manifest.json`): chọn trước bằng quy tắc cố định. Mỗi môn 1 tài liệu ≥10 trang, sha256 nhỏ nhất, loại trừ tài liệu dùng để chỉnh ("01 02 Introduction RDB"). 17 tài liệu, xét tối đa 40 trang đầu, mỗi tài liệu yêu cầu 10 câu và 10 thẻ.
- Lô phát triển (`quality/dev_manifest.json`): cùng quy tắc nhưng lấy tài liệu kế tiếp (offset=1), 13 tài liệu, không trùng lô đánh giá. Mọi lần chỉnh heuristic chỉ nhìn lô này.
- Chạy trên bản sao DB (đã migrate v4) trong thư mục tạm, không có API key.

**Trung thực về quy trình.** Lô đánh giá đã được chạy **ba lần**, mỗi lần sau một vòng chỉnh generator. Lần 2 cho thấy độ phủ tụt, và kết quả đó đã ảnh hưởng tới hướng chỉnh lần 3 (thêm cụm tiếng Việt). Vì vậy lô này không còn hoàn toàn "chưa nhìn thấy". Các chi tiết heuristic (danh sách hư từ, ngưỡng) vẫn chỉ chỉnh trên lô phát triển. Lỗi mới thấy ở lần 3 được ghi lại dưới đây, không sửa trên lô này.

| Phiên bản generator | Câu quiz qua validator | Tài liệu có ≥1 câu | Thẻ | Tự xem mẫu (người làm, không phải người duyệt) |
|---|---|---|---|---|
| cloze-v1 + lọc footer | 167/170 | 17/17 | 159/170 | ~4/10 câu có giá trị học tập |
| cloze-v2 (chỉ khuyết thuật ngữ Latin, lọc câu nhiễu) | 65/170 | 7/17 | 142/170 | câu tốt hơn nhưng tài liệu tiếng Việt gần như không có câu |
| **cloze-v3** (thêm cụm tiếng Việt 2 âm tiết bền vững, distractor cùng loại) | **118/170** | **14/17** | **142/170** | **~13/20** câu kiểm tra một khái niệm có nghĩa |

- Độ phủ trang của tóm tắt (trang có chữ): 0,875–1,0 (không đổi).
- Ba tài liệu không ra câu nào (bai 3 tín hiệu rời rạc, chap0, 01-tongquan-kientruc): hệ thống báo thiếu, không hạ chuẩn để bù.
- **Lỗi còn lại thấy ở lần 3:**
  - Cụm tiếng Việt quá chung ("thực hiện", "sử dụng", "thông tin") vẫn làm đáp án.
  - Còn cụm cắt ngang từ ("phòng quản") và câu cụt ("Does every function after being put into…").
  - Một tài liệu (c04-requirements-2) dùng font TCVN3 cũ nên văn bản trích ra bị vỡ ("häc kú", "®ã"). Đây là lỗi ở khâu trích PDF, không phải generator, cần xử lý ở ingest.
- **Kết luận:** generator offline đủ để demo trọn vòng học và cho câu dùng được ở nhiều tài liệu, nhưng khoảng 1/3 câu vẫn kém. Chưa đủ để dùng thật khi chưa có người duyệt. 118 câu xuất ra `offline_batch_items_for_review.json`, trường `reviewer_verdict` để trống. Công cụ không điền trường này.
- Tự xem mẫu: 20 câu ngẫu nhiên (seed 2026) do chính người làm đánh giá. Đây là tín hiệu thô, **không** phải độ chính xác hay duyệt độc lập.

## 3b. Holdout P8 (chốt trước, chạy một lần, offline)

**Quy trình.**
- Commit 6ccbea5 chốt trước khi chạy: generator cloze-v3 / definition-v2 / extractive-v2, validator quiz-checks-v2, prompt live mcq-live-v1, prompt ngữ nghĩa mcq-proxy-v2, rubric `quality/REVIEW_RUBRIC.md`, manifest `quality/holdout_manifest.json`.
- Manifest: 11 tài liệu, quy tắc offset=2. Không trùng lô phát triển hay lô đánh giá (so sha256, tên, document_id). Không có tài liệu TCVN3. Không dùng dữ liệu M0–M4.
- Chạy một lần trên bản sao DB, không có API key. Sau đó không chỉnh gì rồi chạy lại trên holdout này.

| Chỉ số | Kết quả |
|---|---|
| Câu quiz qua validator | 57/110; 8/11 tài liệu có ≥1 câu |
| Citation quiz kiểm lại (quote nguyên văn, đúng trang, nguồn còn hoạt động) | 57/57 |
| Ý tóm tắt có trích trang / kiểm lại | 221/221; độ phủ trang 0,917–1,0 |
| Thẻ / citation kiểm lại | 75/110 / 75/75 |
| Bị validator loại | 0 (generator offline chỉ xuất câu đã tự lọc, nên số này không nói gì về chất lượng) |
| Token sản phẩm | 0 |
| Độ trễ mỗi lần sinh | trung vị 42 ms, tối đa 92 ms |

- 3 tài liệu không ra câu: "Bai 1-Gioi-thieu-Truong-CNTTTT", "embedded system-2024.2-chap2", "Sumarry". Hệ thống báo thiếu, không hạ chuẩn.
- **Chưa đo được:** độ đúng, tính duy nhất của đáp án, chất lượng distractor, độ hữu ích. Các chỉ số này cần tầng ngữ nghĩa live (D1) hoặc người duyệt (D2). 57 câu đã xuất ra `quality/holdout_items_for_review.json`, `reviewer_verdict` trống.
- **Grounding** ở đây là grounding theo cấu trúc: quote có thật ở đúng trang. Đó không phải là bằng chứng đáp án đúng về ngữ nghĩa.
- Live trên holdout: đã chạy 07/12, xem §3c.

## 3c. Holdout live (D1 cấp 07/12, chạy một lần, phiên bản đã chốt từ 6ccbea5)

| Chỉ số (holdout 11 tài liệu, gpt-4o-mini, 07/12) | Kết quả |
|---|---|
| Câu quiz live qua validator + tầng ngữ nghĩa | 80/110; 11/11 tài liệu có câu (offline: 57/110, 8/11) |
| Citation quiz kiểm lại | 80/80 |
| Lý do loại nhiều nhất | answer_unsupported 75, quote_not_in_chunk 54, multiple_correct_suspect 16, distractor_near_copy 7, duplicate 7; tầng ngữ nghĩa loại thêm 4 |
| Tóm tắt live | 195/195 ý trích tới đoạn có thật, đúng trang, phiên bản đang hoạt động. Ý viết lại nên không khớp nguyên văn (harness báo 0/219 theo phép so nguyên văn — phép đo dành cho tóm tắt trích xuất). Hỗ trợ ngữ nghĩa chưa đo |
| Thẻ live / citation | 104/110 / 104/104 |
| Token thật | 337.239 (kênh product, trên bản sao DB) |
| Độ trễ | trung vị 28,8 s, tối đa 75,8 s cho mỗi lần sinh (quiz 28–76 s) |

**Agent review (không phải người duyệt).** Chủ dự án yêu cầu agent tự duyệt 80 câu live theo rubric đóng băng (`quality/holdout_live_agent_review.json`, `reviewer = agent:claude-opus-5.5`; `reviewer_verdict` vẫn trống cho người).

| Tiêu chí | Đạt | Wilson 95% |
|---|---|---|
| grounded | 79/80 (98,8%) | 0,93–1,00 |
| correct | 77/80 (96,3%) | 0,90–0,99 |
| unique | 68/80 (85,0%) | 0,76–0,91 |
| distractors | 64/80 (80,0%) | 0,70–0,87 |
| useful | 52/80 (65,0%) | 0,54–0,75 |
| **dùng được (cả 5)** | **33/80 (41,3%)** | **0,31–0,52** |

- **Không đạt ngưỡng ≥ 80% đã chốt trước.** Theo quy tắc, không chỉnh prompt rồi chạy lại trên holdout này.
- Lỗi chính: câu hỏi vụn (mục lục, email, năm, tên hàm trong case study), phương án sai lạc đề hoặc phủ định dễ loại, vài câu có hai đáp án đúng (Volley/Retrofit, I2C/SPI), 3 câu sai (ví dụ "mạch khuếch đại đảo dùng để tạo mạch ổn định").
- Giới hạn: agent chỉ xem câu, phương án và quote, không xem cả trang; cùng họ mô hình với hệ thống nên có thể thiên lệch; một người chấm, không có κ. **HUMAN_REVIEW_PENDING vẫn giữ.**

## 4. Kiểm tra trên giao diện thật

Đã chụp 7 màn hình ở `product/screenshots/`, ứng dụng chạy trên bản sao DB, bind 127.0.0.1, không có key.

Hai lỗi phát hiện qua ảnh chụp và đã sửa:
1. Câu hỏi sinh từ footer lặp trên mỗi slide. Đã thêm bộ lọc `quiz.boilerplate` và test.
2. Ô kết quả hiện "↑ 10%" màu xanh, dễ hiểu nhầm là đang tăng. Đã đổi thành dòng chú thích.

**Kiểm tra lại toàn vòng ngày 06/12 trên Chrome** (bản sao DB demo, 127.0.0.1, không có key):
- "01-tongquan-kientruc": báo "0/5 câu đạt kiểm tra", có nhãn offline.
- "06-tinhchiuloi-vie": 5/5 câu, trước khi nộp không lộ đáp án. Cố ý trả lời sai 4 câu rồi nộp. Mỗi câu có đáp án, giải thích, trích nguyên văn, trang nguồn, *Mở trang nguồn*.
- Tiến độ: 20%, thẻ thống kê riêng. "Phần cần luyện lại" liệt kê tr. 1–10 (1/2) và tr. 11–20 (0/3). *Luyện lại phần này* mở đề "Luyện lại · … · tr. 11–20".
- Lỗi phát hiện và đã sửa: đề luyện lại chỉ có 1/5 câu nhưng không báo. Đã thêm thông báo "Đã tạo k/5 câu…" và kiểm trong J6.
- Ghi nhận, không sửa (generator đã chốt): một câu chứa ký tự vùng riêng U+F0E0 (mũi tên font Wingdings trong PDF) được trích nguyên văn, hiển thị thành ô vuông.

## 5. Chưa kiểm chứng

- Chưa có người duyệt (D2) hay pilot người học (USER_PILOT_PENDING). Live đã chạy (§3c) nhưng không đạt ngưỡng chất lượng.
- Chưa đo tải nhiều người dùng (thiết kế cho một người dùng cục bộ).
- Runtime sản phẩm chỉ gọi model trả phí qua chat và embedding, cả hai đi qua BudgetGate. Judge chỉ có trong script nghiên cứu. Rerank model mặc định tắt (None) và không dùng ở runtime sản phẩm.
- DB chính chưa nâng cấp v4: vẫn schema v3, 192 tài liệu, 345 query_runs, snapshot `6916b5ee…`. Hash file đổi từ `9b3d256a…8ffd` sang `9eafbd2d…` lúc 23:01 ngày 05/12. Nguyên nhân là một phiên `streamlit run app.py` (không do công cụ khởi động) mở DB mặc định. Lệnh `edu.db copy` đã được kiểm lại trên bản sao và không đổi hash nguồn. Nội dung logic không đổi.
