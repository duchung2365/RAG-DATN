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
| PD-3 | 05/12 | Sinh offline (không AI) cho quiz/flashcard/tóm tắt là chế độ mặc định khi chưa có OD1, gắn nhãn "Offline – không dùng AI" | Agent |
