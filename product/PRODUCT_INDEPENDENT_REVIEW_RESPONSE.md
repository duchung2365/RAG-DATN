# Phản hồi phản biện độc lập — EduRAG P0–P6 (06/12/2026)

## Phạm vi và cách làm

- Phản hồi bản phản biện về `BAO_CAO_TONG_HOP.md` (bản nháp đó đã được thay bằng `BAO_CAO_TONG_HOP_FINAL.md`).
- Mọi kết luận dựa trên source code, test, artifact chất lượng và nhật ký `query_runs` trong DB chính. DB chính chỉ được đọc (`mode=ro`).
- Không gọi API trả phí, không gửi học liệu ra ngoài, không migrate, không push hay merge.
- Các lệnh kiểm chứng ghi ở cuối mỗi mục để chạy lại được.

**Kết luận chung:** đồng ý với kết luận chính của phản biện. P0–P6 đạt COMPLETE_LOCAL_MOCK, chưa đạt Product Validation. Tuy vậy, cần điều chỉnh ba điểm:

- **Nhận định 5 còn nhẹ hơn thực tế.** Đường live của tóm tắt và thẻ ghi nhớ chưa có test nào, kể cả test với client giả.
- **Nhận định 7 xếp sai loại.** DB chính ở v3 là do quyết định OD3, không phải tích hợp dang dở.
- **Nhận định 8 đúng, nhưng phạm vi nhỏ.** Chỉ 1/145 tài liệu đang hoạt động bị lỗi.

## 1. Bảng trạng thái

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Hỏi đáp có nguồn (Policy C), BudgetGate 300k/ngày | **Verified** (phần mềm và vận hành thật) | 345 lượt trong `query_runs`; golden C khớp; test BudgetGate |
| Hội thoại bền vững, Thư viện, đọc trang và mở PDF | **Verified** (phần mềm) | AppTest J2; `test_product_foundation.py` |
| Chấm phía server, ẩn đáp án trước khi nộp, chấm một lần | **Verified** (phần mềm) | AppTest J3, J4; `submission_token` và `event_key` UNIQUE |
| Leitner, sổ câu sai, tiến độ từ bài đã nộp | **Verified** (phần mềm) | `review.py`, J3/J4 |
| Generator offline (cloze-v3, thẻ, tóm tắt) | **Implemented but unvalidated** | 118/170 câu qua validator; chỉ có tự xem 13/20; chưa có người duyệt |
| Validator 3 tầng | Tầng code và proxy: **Verified**. Tầng ngữ nghĩa: **Mock only** | `mutation_report.json`: `semantic_layer: not run` |
| Sinh quiz live | **Mock only** (client giả) | `test_product_learning.py:275–302` |
| Sinh tóm tắt và thẻ ghi nhớ live | **Not implemented** ở mức kiểm thử: có code, 0 test | `grep live_points\|live_cards tests/` → 0 kết quả |
| Gửi học liệu tới provider | **Blocked by owner decision** (OD1) | `generation.live_allowed` cần cả cờ trong config và biến môi trường |
| Migrate DB chính sang v4 | **Blocked by owner decision** (OD3) | DB chính `user_version=3`; migration đã chạy trên bản sao |
| Chuyển mã TCVN3 khi ingest | **Not implemented** | Mục 2.8 |
| Bằng chứng từ người học | **Not implemented** | Không có dữ liệu pilot |

## 2. Phản biện từng nhận định

### 2.1 "233 test chỉ chứng minh software verification" — **Đúng**

- Test chứng minh các điều kiện cần cho việc học: không lộ đáp án (J3), không chấm hai lần (J4), lịch Leitner đúng, mỗi câu có nguồn.
- Test không đo được người học có hiểu bài hơn hay không. Không có test nào đọc kết quả học tập của người thật.
- **Root cause:** chưa có người dùng thật (xem 2.9).
- **Giải pháp tối thiểu:** pilot nhỏ ở P9, không viết thêm test.

### 2.2 "118/170 qua validator nhưng chỉ ~13/20 tự đánh giá tốt" — **Đúng, và cần nói chặt hơn**

- "13/20" do chính agent tự xem, không phải chủ dự án hay người duyệt.
- Với n=20, khoảng tin cậy Wilson 95% của 13/20 là **43%–82%**. Con số này quá rộng để kết luận.
- Lỗi chưa được phân loại bằng rubric cố định trước khi xem.
- **Giải pháp tối thiểu:**
  - Viết rubric 4 tiêu chí trước khi duyệt: đúng nguồn, chỉ một đáp án đúng, distractor hợp lý, có giá trị học tập.
  - Hai người duyệt cùng một mẫu phân tầng khoảng 60 câu.
  - Báo cáo kèm độ đồng thuận giữa hai người.
  - File `offline_batch_items_for_review.json` đã có sẵn trường `reviewer_verdict`.

### 2.3 "Validator không phát hiện distractor vô lý" — **Đúng với validator, cần phân biệt theo đường sinh**

- `mutation_report.json`: `implausible_distractor` bị phát hiện 0/10, và "đảo phủ định" cũng 0/10 (chỉ gắn cờ 9).
- **Đường offline:** generator tự giới hạn ngay khi chọn distractor. Distractor phải cùng loại (`quiz._kind`) và không gần trùng đáp án (`quiz._near`). Test `test_answer_and_distractors_are_whole_terms_of_the_same_kind_and_not_near_copies` kiểm điều này. Rủi ro nằm ở chỗ distractor tuy cùng loại nhưng quá dễ loại trừ, và chỉ người duyệt mới thấy được.
- **Đường live:** không có lớp bảo vệ nào. Tầng ngữ nghĩa (`quiz.semantic_review`) chưa chạy thật lần nào.
- **Root cause:** kiểm tra độ hợp lý của distractor cần hiểu ngữ nghĩa, regex không làm được.
- **Giải pháp tối thiểu (P7/P8):**
  - Với câu live, áp lại đúng hai kiểm tra `_kind` và `_near` đang dùng cho offline. Không cần code mới.
  - Đo tầng ngữ nghĩa trên cùng fixture mutation khi có OD1.

### 2.4 "Evaluation batch đã dùng nhiều lần, cần fresh holdout" — **Đúng**

- `PRODUCT_QUALITY_REPORT.md` §3 đã tự ghi lô đánh giá chạy 3 lần, và lần 2 ảnh hưởng tới hướng chỉnh lần 3.
- Kho có 145 tài liệu đang hoạt động. Lô phát triển dùng 13, lô đánh giá dùng 17, tổng cộng 30. Còn đủ tài liệu chưa dùng.
- **Giải pháp tối thiểu:**
  - Chốt `holdout_manifest.json` bằng chính `quality.select_batch(offset=2)`, commit trước mọi thay đổi generator tiếp theo.
  - Chỉ chạy lô này một lần cho mỗi phiên bản được báo cáo.
  - Việc này không cần chủ dự án duyệt.

### 2.5 "Chưa xác thực với live LLM" — **Đúng, và thực tế còn thiếu hơn phản biện nói**

- Quiz live đã có test với client giả: kiểm cổng tắt mặc định, trần `product=0` chặn trước khi gửi request, có provenance (`test_product_learning.py:269–302`).
- **Tóm tắt live (`summary.live_points`) và thẻ live (`flashcards.live_cards`) có 0 test.** Kiểm bằng `grep -rn "live_points\|live_cards" code/tests` → không có kết quả.
- **Root cause:** P5 làm offline trước và chưa bổ sung test cho đường live.
- **Giải pháp tối thiểu, làm được ngay, không cần OD1:** viết 2 test dùng `support.FakeClient` sẵn có. Hai test kiểm:
  - Ý tóm tắt không có `[E#]` hợp lệ thì bị bỏ.
  - Thẻ có `quote` không nằm trong chunk thì bị loại.
  - Lỗi provider rơi vào `failed_batches` và kết quả không được cache.

### 2.6 "Chưa chứng minh learning journey thống nhất" — **Đúng một phần**

Đã có (bằng chứng trong `learning_ui.py`):
- Tài liệu → "Tạo đề luyện tập" (dòng 211).
- Hội thoại → "Tạo câu luyện tập từ câu trả lời này" → "Làm bài ngay" (dòng 139–148).
- Kết quả bài → "Hỏi AI về câu này" (dòng 539).
- Câu sai → Ôn tập → Sổ câu sai → Hỏi AI (dòng 672).
- Thẻ ghi nhớ vào cùng hàng đợi ôn (J4).

Còn thiếu:
- **Tiến độ là ngõ cụt.** `render_progress` (dòng 681–800) không có nút nào dẫn tới bước học tiếp.
- **Tiến độ theo tài liệu chỉ tính quiz.** `review.progress` chỉ đọc `attempt_answers` và quiz items. Thẻ ghi nhớ, tóm tắt và ghi chú không đóng góp vào đây.
- **Không có test nào đi hết vòng.** J2, J3, J4 chỉ là các đoạn riêng lẻ.

**Giải pháp tối thiểu (P9):**
- Thêm nút "Luyện phần yếu" trên mỗi khoảng trang có tỉ lệ đúng thấp. Nút này gọi `goto("Thư viện", lib_doc=…, lib_page=…)` hoặc tạo đề với `page_range` sẵn có.
- Đếm lượt ôn thẻ vào tiến độ bằng `review_events` (đã có `kind`).
- Thêm một AppTest J6 đi hết vòng: tài liệu → tóm tắt → đề → nộp → ôn → tiến độ.

### 2.7 "DB chính vẫn v3, chưa hoàn tất tích hợp" — **Sai về phân loại, đúng về hệ quả**

- DB chính ở v3 là do quyết định OD3 ("migration chỉ trên bản sao"), không phải code dở dang.
- Phần tích hợp đã xong ở mức code:
  - `edu.db.migrate` chạy trong một transaction, ghi backup trước, kiểm `integrity_check`, có `restore_from` để hoàn tác.
  - Đã chạy thật trên bản sao (`runtime/product_demo/app.sqlite3`): giữ nguyên 192 tài liệu và 345 query_runs.
  - UI gặp DB v3 thì hiện hướng dẫn (`learning_ui.need_v4`) chứ không lỗi.
- Hệ quả đúng như phản biện nói: người dùng mở app trên DB chính sẽ chưa có trang học tập.
- **Phát hiện phụ:** hash file DB chính đổi lúc 23:01 05/12 vì một phiên `streamlit run app.py` không do agent khởi động. Nội dung logic không đổi. Điều này cho thấy DB chính đang được dùng song song, nên nên migrate khi không có phiên app nào chạy.
- **Giải pháp:** chủ dự án quyết định thời điểm (quyết định D3). Lệnh đã có trong `PRODUCT_USER_GUIDE.md` §3.

### 2.8 "Lỗi trích PDF TCVN3 chưa giải quyết" — **Đúng, phạm vi nhỏ**

- Quét toàn bộ chunk đang hoạt động (bản sao v4) với nhóm ký tự đặc trưng của TCVN3 đọc nhầm (`® ¸ ¹ µ ¶ · ­ …`, đã bỏ các chữ tiếng Việt hợp lệ như ó, ú, ã, ê, õ).
- Kết quả: **1/145 tài liệu** vượt 0,5% (`c04-requirements-2.pdf`, 1,4% ký tự).
- **Root cause:** PDF dùng font TCVN3 không có bảng ToUnicode, nên PyMuPDF trả về mã byte gốc.
- **Giải pháp tối thiểu:**
  - Phát hiện lỗi ở ingest bằng đúng phép đếm trên.
  - Gắn cờ tài liệu để không sinh quiz hay thẻ từ nó.
  - Bảng chuyển mã TCVN3 → Unicode (khoảng 130 ký tự, không cần dependency) là việc tùy chọn ở P10.
  - Không cần OCR lại.

### 2.9 "Chưa có bằng chứng người dùng thực tế" — **Đúng**

- Không có dữ liệu pilot.
- 345 lượt hỏi đáp trong `query_runs` là của chủ dự án và các lần thử nghiệm, không phải người học.
- **Giải pháp tối thiểu (P9):** pilot 3–5 sinh viên, mỗi người làm theo kịch bản khoảng 30 phút, chạy cục bộ trên máy chủ dự án. Đo:
  - Hoàn thành vòng học hay không.
  - Số câu bị báo lỗi.
  - Điểm làm lại sau 1 ngày.
  - 5 câu hỏi khảo sát.
- Cần quyết định D2 về người tham gia và sự đồng ý của họ.

### 2.10 "Chưa đủ bằng chứng kiến trúc đơn giản, dễ bảo trì" — **Đúng một phần**

Bằng chứng ủng hộ:
- `code/edu/` có 14 module, khoảng 2.400 dòng, thuần Python, không thêm dependency, không có framework mới.
- Có test bảo đảm `edu/` không import Streamlit. UI (`learning_ui.py`, 837 dòng) chỉ gọi service.
- Lõi RAG (`rag.py`, `retrieval.py`) không bị sửa.

Bằng chứng phản bác:
- `edu/quiz.py` 633 dòng gộp hai việc: khoảng 330 dòng heuristic văn bản và phần lưu/chấm quiz.
- `summary.py` và `flashcards.py` import hàm private từ `quiz` (`_usable`, `_shape`, `_technical`). Đây là coupling ngầm.
- `app.py` vẫn dài 1.444 dòng.

**Giải pháp tối thiểu (P10):** chuyển nguyên phần heuristic sang `edu/text.py` và bỏ dấu `_` ở tên hàm. Chỉ di chuyển code, không đổi logic, test giữ nguyên. Không tách `app.py` thêm.

## 3. Đánh giá bổ sung

| Khía cạnh | Đánh giá | Bằng chứng / việc tối thiểu |
|---|---|---|
| Độ phức tạp kiến trúc | Vừa phải: modular monolith, SQLite, Streamlit | Xem 2.10 |
| Coupling | Một chỗ cần sửa: summary/flashcards phụ thuộc private của quiz | Tạo `edu/text.py` |
| Trùng lặp | Thấp. Bộ lọc câu dùng chung, không viết lại. `pdf_href` trong UI và `source_server` trong app dùng chung server | — |
| Toàn vẹn dữ liệu | Tốt | Item version bất biến; `submission_token`/`event_key` UNIQUE; `quiz.submit` rollback khi lỗi (`quiz.py:611`); migration có backup, integrity_check, restore; tóm tắt lỗi không cache (`summary.py:160`) |
| Xử lý lỗi | Tốt | 4 chỗ `except Exception`, cả 4 đều raise lại hoặc có fallback hiển thị. `query_runs`: 10/345 lượt `service_error` (2,9%), được báo cho người dùng chứ không crash |
| Bảo mật và riêng tư | Tốt, còn 1 lỗ nhỏ | Bind 127.0.0.1 (`.streamlit/config.toml`, server PDF `app.py:63`); `escape()` cho HTML trong app; học liệu bọc `<tai_lieu>`, ký tự `<>` bị thay, có `DATA_RULE`; regex `INJECTION`; không log key. **Lỗ nhỏ:** `learning_ui` đưa văn bản từ học liệu (quote, câu hỏi, định nghĩa) vào `st.markdown`, nên cú pháp `![](http://…)` trong PDF có thể khiến trình duyệt tải ảnh từ ngoài và lộ IP. Sửa: hiển thị nội dung học liệu bằng `st.text` hoặc escape markdown. Một hàm, khoảng 10 chỗ gọi |
| Chi phí API | Hỏi đáp đã đo thật; sinh nội dung mới chỉ ước tính | `query_runs`: `usage.total_tokens` trung vị 1.002/lượt, p90 1.394 (n=300; trường này có thể chưa gồm embedding). Trần 300k ≈ 200 lượt/ngày. Sinh quiz live: 1 request/chunk (≤700 token ra) + 1 request kiểm ngữ nghĩa/câu → **ước tính** 20–40k token cho đề 10 câu. Tóm tắt: khoảng 3k token vào và ≤900 ra mỗi lô 6.000 ký tự. Chưa đo thật |
| Độ trễ | Đã đo thật cho hỏi đáp | `latency_ms` trung vị 2,5 s, p90 6,3 s, max 23,6 s (n=345). Offline: test chạy 65 s cho 233 test. Chưa đo độ trễ của sinh nội dung live |
| Hành trình người dùng | Có đủ các đoạn, nhưng chưa khép vòng ở Tiến độ | Xem 2.6 |
| Khả năng bảo trì | Khá | 39 test sản phẩm; Ruff sạch; ngưỡng heuristic có test. Còn cần 2.10 và test live mock (2.5) |
| Sẵn sàng bảo vệ | Câu chuyện rõ, nhưng còn thiếu bằng chứng giá trị học tập | `DEFENSE_GUIDE.md` đã có mục "Không được nói". Thiếu: số liệu từ người duyệt, pilot, và kết quả live |

## 4. Kế hoạch P7–P10

Nguyên tắc chung:
- Đóng băng tính năng P0–P6. Giữ generator offline làm fallback và baseline. Không chỉnh cloze thêm.
- Mọi lần đo chất lượng dùng holdout mới, chốt trước.
- Agent tự làm mọi việc kỹ thuật. Chủ dự án chỉ duyệt 4 quyết định D1–D4 ở mục 5.

### P7 — Live AI Integration

**Phụ thuộc:** P7a làm được ngay. P7b cần D1.

**Deliverables P7a (không gọi API):**
1. Test client giả cho `summary.live_points` và `flashcards.live_cards` (2.5).
2. Áp `_kind`/`_near` cho distractor của câu live (2.3).
3. Hiển thị học liệu bằng text thay vì markdown (mục 3, Bảo mật).
4. Chốt `holdout_manifest.json` (offset=2) (2.4).
5. Phát hiện TCVN3 và gắn cờ tài liệu khi ingest (2.8).

**Deliverables P7b:**
- Chạy live một lần trên holdout cho quiz, tóm tắt và thẻ, dưới trần `product`.
- Đo token và độ trễ thật.
- Chạy tầng ngữ nghĩa trên fixture mutation.

**Acceptance:**
- Toàn bộ test pass.
- Mọi request live đi qua BudgetGate, và tổng token khớp với `usage.daily`.
- 0 ý tóm tắt hiển thị mà không có trích dẫn hợp lệ.
- Lỗi provider rơi về offline có nhãn, không crash.
- Có báo cáo chi phí thật cho từng tính năng.
- Mutation `implausible_distractor` và `negation_flip` được báo kèm tỉ lệ phát hiện thật, không đặt ngưỡng sau khi đã thấy số.

**Rủi ro:**
- Chi phí vượt ước tính. Giảm thiểu: trần cứng, chạy holdout nhỏ trước.
- Provider trả JSON sai. Giảm thiểu: đã có validator và đường rơi về offline.

### P8 — Learning Quality Validation

**Phụ thuộc:** P7b và D2.

**Deliverables:**
- `quality/REVIEW_RUBRIC.md` gồm 4 tiêu chí, có ví dụ đạt và không đạt.
- Mẫu phân tầng khoảng 60 câu từ holdout (offline và live), cộng 10 tóm tắt và 20 thẻ.
- Hai người duyệt điền `reviewer_verdict` trong file JSON sẵn có.
- Script tổng hợp gắn vào `quality.py`, không viết script mới.

**Acceptance:**
- Ngưỡng được chốt trước khi xem kết quả. Đề xuất: live đạt ≥80% câu "dùng được", tóm tắt có ≥90% ý đúng nguồn.
- Báo cáo kèm khoảng tin cậy và độ đồng thuận giữa hai người duyệt (Cohen κ).
- Nếu không đạt: báo đúng số, không chỉnh rồi đo lại trên cùng holdout.

**Rủi ro:**
- Thiếu người duyệt. Giảm thiểu: giảm mẫu nhưng báo rõ khoảng tin cậy rộng.

### P9 — Product Experience & User Pilot

**Phụ thuộc:** P8 (nên có), D2, D3.

**Deliverables:**
- Nút "Luyện phần yếu" từ trang Tiến độ.
- Đưa lượt ôn thẻ vào tiến độ (2.6).
- AppTest J6 đi hết vòng học.
- Kịch bản pilot 30 phút và phiếu 5 câu.
- Pilot 3–5 sinh viên, chạy cục bộ.
- Mục pilot trong báo cáo chất lượng.

**Acceptance:**
- J6 pass.
- ≥80% người tham gia hoàn thành vòng học mà không cần trợ giúp.
- Mọi lỗi người dùng báo đều được ghi lại cùng hướng xử lý.
- Không thu dữ liệu cá nhân ngoài máy cục bộ.

**Rủi ro:**
- Mẫu pilot quá nhỏ để nói về hiệu quả học. Giảm thiểu: chỉ khẳng định về tính khả dụng, không khẳng định về kết quả học tập.

### P10 — Release & Defense Readiness

**Phụ thuộc:** D3, D4.

**Deliverables:**
- Tách `edu/text.py` (2.10).
- Tùy chọn: bảng chuyển mã TCVN3.
- Chủ dự án migrate DB chính theo §3, agent kiểm tra sau đó.
- Cập nhật `DEFENSE_GUIDE.md` bằng số liệu P7–P9.
- Ảnh chụp mới.
- Merge khi được duyệt.

**Acceptance:**
- Toàn bộ test pass, Ruff sạch.
- DB chính ở v4, số dòng các bảng cũ giữ nguyên, có backup.
- Mọi số liệu trong tài liệu bảo vệ truy được về artifact.

**Rủi ro:**
- Migrate khi app đang chạy. Giảm thiểu: dừng mọi phiên Streamlit trước khi migrate.

## 5. Quyết định cần chủ dự án

Chỉ những việc sau cần quyền phê duyệt. Mọi việc khác agent tự làm.

| Mã | Quyết định | Vì sao cần chủ dự án | Đề xuất |
|---|---|---|---|
| D1 | Cho phép gửi học liệu holdout tới provider để sinh quiz, tóm tắt, thẻ (sửa OD1); chọn trần `product` mỗi ngày | Gửi dữ liệu ra ngoài và phát sinh chi phí | Chỉ các tài liệu trong holdout, trần 200k token/ngày, tối đa 3 ngày |
| D2 | Người duyệt (2 người) và người tham gia pilot (3–5 sinh viên), cách xin đồng ý | Liên quan tới người thật | Chủ dự án mời; dữ liệu chỉ lưu cục bộ, ẩn danh |
| D3 | Thời điểm migrate DB chính | OD3; DB đang được dùng song song | Trước P9, sau khi dừng mọi phiên app |
| D4 | Merge vào `main` hoặc push | OD4 | Sau P10 |

## 6. Việc làm ngay, không cần chờ duyệt

Thứ tự P7a: holdout manifest → test live mock cho tóm tắt và thẻ → hiển thị học liệu dạng text → kiểm `_kind`/`_near` cho câu live → gắn cờ TCVN3. Mỗi bước kèm test. Dự kiến không cần module mới, ngoài `edu/text.py` ở P10.
