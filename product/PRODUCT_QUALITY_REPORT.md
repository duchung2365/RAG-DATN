# Báo cáo chất lượng EduRAG — 05/12/2026

Mọi số liệu dưới đây lấy từ chạy thật ở máy cục bộ. Không có số nào do người duyệt xác nhận, và **tỉ lệ qua validator không phải độ chính xác**.

## 1. Kiểm thử tự động

- `pytest`: **227 passed, 227 subtests passed** (khoảng 70 giây, chặn mọi kết nối mạng). Ruff check sạch.
- Trong đó có 33 test sản phẩm:
  - `test_product_foundation.py` (13): schema/migration, BudgetGate, golden C, phạm vi, hội thoại.
  - `test_product_learning.py` (13): quiz, chấm, Leitner, stale, chat → quiz, live gate, header lặp.
  - `test_product_extended.py` (7): tóm tắt, thẻ, ghi chú, usage, và 3 hành trình AppTest.
- Các hành trình E2E bằng AppTest:
  - J1: mọi trang học tập hiển thị được trạng thái rỗng.
  - J2: Thư viện → đọc → tóm tắt → lưu ghi chú; lượt hỏi đáp đã lưu → tạo câu luyện tập.
  - J3: làm bài, đáp án không có trong trang trước khi nộp; nộp → kết quả → câu sai vào Ôn tập và Tiến độ.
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

## 3. Lô đánh giá offline (tài liệu tách khỏi lúc phát triển)

- **Manifest** (`product/quality/batch_manifest.json`): chọn trước bằng quy tắc cố định. Mỗi môn lấy 1 tài liệu có ≥10 trang, sha256 nhỏ nhất, loại trừ tài liệu đã dùng để chỉnh heuristic ("01 02 Introduction RDB"). Kết quả là 17 tài liệu, mỗi tài liệu xét tối đa 40 trang đầu.
- **Chạy trên** bản sao tạm của DB demo, không có API key.
- **Kết quả** (`offline_batch_report.json`):

| Chỉ số | Trước khi lọc header/footer | Sau khi lọc |
|---|---|---|
| Câu quiz qua validator | 167/170 | 167/170 |
| Lượt loại vì trùng câu | 29 trên 11 tài liệu đếm được (6 tài liệu còn lại không in được do lỗi mã hóa console, file report lần đầu đã bị ghi đè) | 5 trên cả 17 tài liệu |
| Câu sinh từ dòng footer lặp (01-tongquan) | nhiều câu "IT4611 - Các hệ ___…" | 1 |
| Thẻ ghi nhớ | 159/170 | 159/170 |
| Độ phủ trang của tóm tắt (trang có chữ) | 0,875–1,0 | 0,875–1,0 |

- Thiếu câu xảy ra ở "Chapter 5.2. Material design" (7/10). Hệ thống báo thiếu, không hạ chuẩn để bù.
- **Tự xem mẫu:** công cụ (không phải người) đọc 10 câu ngẫu nhiên sau khi sửa. Chỉ khoảng 4/10 câu có giá trị học tập rõ, ví dụ "Node.js runs ___ in a single main thread" → JavaScript. Các câu còn lại khuyết từ trong trích dẫn tài liệu tham khảo, mảnh câu cụt, hoặc từ chức năng. Distractor đôi khi là chữ PDF dính liền ("bộnhớliền").
- **Kết luận:** generator offline chỉ đủ để demo luồng sản phẩm, chưa đủ chất lượng cho người học. 167 câu cần người duyệt được xuất ra `offline_batch_items_for_review.json`, trường `reviewer_verdict` để trống. Công cụ không điền trường này.

## 4. Kiểm tra trên giao diện thật

Đã chụp 7 màn hình ở `product/screenshots/`, ứng dụng chạy trên bản sao DB, bind 127.0.0.1, không có key.

Hai lỗi phát hiện qua ảnh chụp và đã sửa:
1. Câu hỏi sinh từ footer lặp trên mỗi slide. Đã thêm bộ lọc `quiz.boilerplate` và test.
2. Ô kết quả hiện "↑ 10%" màu xanh, dễ hiểu nhầm là đang tăng. Đã đổi thành dòng chú thích.

## 5. Chưa kiểm chứng

- Chưa có sinh nội dung bằng AI, tầng ngữ nghĩa, pilot người học hay người duyệt câu hỏi. Tất cả đang chờ OD1 → **LIVE_VALIDATION_PENDING**.
- Chưa đo tải nhiều người dùng (thiết kế cho một người dùng cục bộ).
- DB chính chưa nâng cấp v4. Hash vẫn là `9b3d256a…8ffd`.
