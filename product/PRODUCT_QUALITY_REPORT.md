# Báo cáo chất lượng EduRAG — 05/12/2026

Mọi số liệu dưới đây lấy từ chạy thật ở máy cục bộ. Không có số nào do người duyệt xác nhận, và **tỉ lệ qua validator không phải độ chính xác**.

## 1. Kiểm thử tự động

- `pytest`: **233 passed, 227 subtests passed** (khoảng 65 giây, chặn mọi kết nối mạng). Ruff check sạch.
- Trong đó có 39 test sản phẩm:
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

## 2. Validator câu hỏi — mutation testing

Nguồn: `product/quality/mutation_report.json`. Fixture gồm 10 câu tổng hợp do công cụ tự viết (không phải học liệu, chưa người duyệt). Mỗi câu được làm hỏng theo từng kiểu lỗi.

| Kiểu lỗi | Tầng dự kiến bắt | Bị loại / 10 |
|---|---|---|
| schema, số phương án, phương án trùng, answer_index, quote không có trong chunk, chunk lạ, sai trang, nguồn không còn hoạt động | code | 10/10 mỗi loại |
| đáp án lộ trong câu hỏi, chèn chỉ dẫn (prompt injection) | code (một phần) | 10/10 |
| sai đơn vị | code (một phần) | 1/1 câu có đơn vị |
| đáp án sai nhưng quote thật | ngữ nghĩa | 10/10* |
| nhiều đáp án đúng | ngữ nghĩa (proxy) | 10/10* |
| đảo phủ định | ngữ nghĩa | 0 loại, 9 gắn cờ |
| distractor vô lý | ngữ nghĩa (yếu) | **0/10** |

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

## 4. Kiểm tra trên giao diện thật

Đã chụp 7 màn hình ở `product/screenshots/`, ứng dụng chạy trên bản sao DB, bind 127.0.0.1, không có key.

Hai lỗi phát hiện qua ảnh chụp và đã sửa:
1. Câu hỏi sinh từ footer lặp trên mỗi slide. Đã thêm bộ lọc `quiz.boilerplate` và test.
2. Ô kết quả hiện "↑ 10%" màu xanh, dễ hiểu nhầm là đang tăng. Đã đổi thành dòng chú thích.

## 5. Chưa kiểm chứng

- Chưa có sinh nội dung bằng AI, tầng ngữ nghĩa, pilot người học hay người duyệt câu hỏi. Tất cả đang chờ OD1 → **LIVE_VALIDATION_PENDING**.
- Chưa đo tải nhiều người dùng (thiết kế cho một người dùng cục bộ).
- Runtime sản phẩm chỉ gọi model trả phí qua chat và embedding, cả hai đi qua BudgetGate. Judge chỉ có trong script nghiên cứu. Rerank model mặc định tắt (None) và không dùng ở runtime sản phẩm.
- DB chính chưa nâng cấp v4: vẫn schema v3, 192 tài liệu, 345 query_runs, snapshot `6916b5ee…`. Hash file đổi từ `9b3d256a…8ffd` sang `9eafbd2d…` lúc 23:01 ngày 05/12. Nguyên nhân là một phiên `streamlit run app.py` (không do công cụ khởi động) mở DB mặc định. Lệnh `edu.db copy` đã được kiểm lại trên bản sao và không đổi hash nguồn. Nội dung logic không đổi.
