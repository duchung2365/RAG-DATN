# Hướng dẫn bảo vệ — phần sản phẩm EduRAG

Ghi chú chi tiết theo từng milestone: `DEFENSE_NOTES.md`. Số liệu: `PRODUCT_QUALITY_REPORT.md`. Kịch bản: `DEMO_SCENARIO.md`.

## Thông điệp chính (30 giây)

Nghiên cứu RAG (M0–M4) cho ra một lõi hỏi đáp có kiểm chứng (Policy C). Phần sản phẩm biến lõi đó thành một vòng học khép kín: chọn học liệu → hiểu bài → luyện tập → chấm và giải thích có nguồn → ôn lại → theo dõi tiến độ. Lõi nghiên cứu giữ nguyên. Mọi thứ mới nằm trong `code/edu/`. Mọi câu hỏi luyện tập đều truy về được câu nguyên văn ở đúng trang của đúng phiên bản tài liệu.

## Câu hỏi hay gặp

| Câu hỏi | Trả lời ngắn | Bằng chứng |
|---|---|---|
| Thêm sản phẩm có làm hỏng kết quả nghiên cứu? | Không. Policy C, model, benchmark và golden giữ nguyên; bật ledger không đổi đầu ra. | `test_gate_does_not_change_reference_answers`, golden `c_golden.json` |
| Câu hỏi luyện tập đúng không? | Chỉ khẳng định được là qua kiểm tra cấu trúc và nguồn. Chưa có người duyệt, và tỉ lệ qua validator không phải độ chính xác. | Quality report §2–3 |
| Sao không dùng AI sinh câu hỏi? | Chủ dự án chưa cho gửi học liệu tới provider (OD1). Đường live đã sẵn và đi qua cổng ngân sách. | `PRODUCT_DECISIONS.md`, `generation.live_allowed` |
| Validator bắt được gì, không bắt được gì? | Bắt 100% lỗi tầng code trên fixture. Không bắt distractor vô lý (0/10); đảo phủ định chỉ gắn cờ. | `mutation_report.json` |
| Người học có thấy đáp án trước khi nộp? | Không. Service không trả đáp án khi chưa nộp, chấm theo đáp án trong DB. | `quiz.items(reveal=False)`, AppTest J3 |
| Tài liệu bị rút thì sao? | Câu hỏi và thẻ cũ được đánh dấu "nguồn không còn hoạt động", không đưa vào lượt ôn, không sinh câu mới từ nguồn đó. | `test_withdrawn_source_makes_items_stale…` |
| Chi phí kiểm soát thế nào? | Trần theo ngày: đặt trước trước khi gửi, đối soát theo usage thật; usage không rõ thì tính trọn phần đặt trước. Đây là trần bảo thủ, không tuyệt đối. | `edu/budget.py`, test BudgetGate |
| Dữ liệu cũ có an toàn? | DB chính chưa bị migrate, vẫn v3, dữ liệu giữ nguyên (chạy app mở DB thì hash file có thể đổi). Migration chỉ cộng thêm bảng, một transaction, có backup và hoàn tác. | User guide §3 |
| Holdout cho kết quả gì? | 11 tài liệu chốt trước, chạy một lần: 57/110 câu qua validator, citation 57/57. Đây là grounding theo cấu trúc, không phải độ đúng. | Quality report §3b, `holdout_report.json` |
| Live AI đã kiểm chưa? | Đã chạy holdout 07/12: 80/110 câu, citation 80/80, 337k token. Agent review: đúng 96%, nhưng chỉ 41% đạt cả 5 tiêu chí < ngưỡng 80% → không đạt. | Quality report §3c |
| Ngân sách có chặn được retry, nhiều phiên? | Mỗi lần gửi đặt trước riêng trong BEGIN IMMEDIATE, SDK không tự retry, có trần ngày và trần tổng tính cả yêu cầu đang bay. | `edu/budget.py`, test trần tổng |
| PDF độc hại thì sao? | Văn bản hiển thị bị escape markdown, không tải ảnh/link ngoài; chỉ dẫn trong học liệu bị validator loại. | `learning_ui.safe`, mutation `prompt_injection` |
| Có production-ready không? | Không. Đây là bản cục bộ cho một người dùng, chưa có xác thực nhiều người, chưa đo tải, chưa có pilot. | Completion report |

## Không được nói

- "Câu hỏi đã được chuyên gia hoặc giảng viên xác nhận" (chưa có người duyệt).
- "Độ chính xác quiz 69%" hay "98%" (118/170, 167/170 chỉ là số câu qua validator).
- "W12 tốt hơn" (kết quả M4 inconclusive).
- "Live AI đạt yêu cầu" hay "57/110, 80/110 = độ chính xác" (đó là số câu qua validator; agent review 41% dùng được).
- "Câu hỏi đã được duyệt" (chỉ có agent review).
