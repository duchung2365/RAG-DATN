# PRODUCT DECISIONS

| ID | Ngày | Quyết định | Nguồn |
|---|---|---|---|
| OD1 | 05/12 | CHƯA cho phép gửi học liệu tới OpenAI cho quiz/tóm tắt/flashcard/pilot. Mọi sinh mới chạy offline/mock, có nhãn. Trạng thái đích: COMPLETE_LOCAL_MOCK + LIVE_VALIDATION_PENDING | Chủ dự án |
| OD-B | 05/12 | Trần hỏi đáp mặc định (Policy C) 300.000 token/ngày qua BudgetGate | Chủ dự án |
| OD3 | 05/12 | Migration v3→v4 chỉ chạy trên bản sao DB; có hướng dẫn để chủ dự án tự chạy trên DB chính | Chủ dự án |
| OD4 | 05/12 | Chỉ commit cục bộ nhánh `product/*`; không merge, không push | Chủ dự án |
| OD5 | 05/12 | Giữ Streamlit, không chuyển React/FastAPI | Chủ dự án |
| PD-1 | 05/12 | Code sản phẩm nằm trong package `code/edu/` (service thuần Python); module lõi giữ nguyên vị trí | Agent |
| PD-2 | 05/12 | `Storage` không tự migrate DB v3 hiện có; DB mới (rỗng) được tạo thẳng ở v4; DB v3 chỉ lên v4 qua lệnh migrate tường minh | Agent |
| D1 | 06/12 | Gọi API thật chỉ khi chủ dự án cho phép gửi học liệu kèm ngân sách; mặc định offline | Chủ dự án (Final Goal P7–P10) |
| D2 | 06/12 | Người duyệt và pilot không bắt buộc; nếu không có thì ghi PENDING, không giả lập | Chủ dự án |
| D3 | 06/12 | Migrate DB chính cần quyền riêng | Chủ dự án |
| D4 | 06/12 | Chỉ commit cục bộ | Chủ dự án |
| PD-4 | 06/12 | Live không ra kết quả thì rơi về offline có nhãn; lỗi tầng ngữ nghĩa không bao giờ làm câu được chấp nhận | Agent |
| PD-5 | 06/12 | Trần tổng `total_caps_tokens` (mọi ngày) bên cạnh trần ngày; `product` = 0 | Agent |
| PD-6 | 06/12 | TCVN3 chỉ phát hiện + cách ly (không chuyển mã); luật distractor "lạc đề" bằng code bị bỏ vì loại nhầm 5/10, chuyển sang tầng ngữ nghĩa | Agent |
| PD-7 | 06/12 | Holdout chốt trước khi chạy và chỉ chạy một lần; phiên bản generator mới cần holdout mới | Agent |
| D1-grant | 07/12 | Chủ dự án "duyệt ngân sách": bật live, trần product 500k/ngày, 1M tổng (gpt-4o-mini, < ~0,5 USD) | Chủ dự án |
| D3-grant | 07/12 | Chủ dự án "triển khai" để demo: migrate DB chính lên v4 sau khi tắt phiên app đang mở và tập dượt trên bản sao | Chủ dự án |
| AR-1 | 07/12 | Chủ dự án yêu cầu agent tự duyệt câu hỏi: ghi riêng `agent_verdict`, báo AGENT_REVIEW, không điền `reviewer_verdict` | Chủ dự án + Agent |
| PD-3 | 05/12 | Sinh offline (không AI) cho quiz/flashcard/tóm tắt là chế độ mặc định khi chưa có OD1, gắn nhãn "Offline – không dùng AI" | Agent |
