# RESEARCH BLOCKERS

Chỉ ghi blocker thực sự; mỗi mục có điều kiện để gỡ.

| ID | Blocker | Chặn gì | Gỡ khi | Trạng thái |
|---|---|---|---|---|
| BL-1 | Chưa có ngân sách API được duyệt (D1/D7) | M2‑c pilot, M3 (E2–E7), hiệu chuẩn judge, M4 | Chủ dự án ghi trần token hoặc tiền, và đơn giá, vào `RESEARCH_BUDGET.json` | ĐÃ GỠ 30/11 (DEC-10) |
| BL-2 | Chưa xác nhận quyền gửi học liệu tới OpenAI (D6; 192/192 tài liệu `usage_permission=unconfirmed`) | Mọi lệnh gọi gửi chunk/câu hỏi tới provider | Chủ dự án xác nhận bằng văn bản; ghi `provider_data_permission_D6=true` | ĐÃ GỠ 30/11 (DEC-10) |

## Giới hạn đã chấp nhận (không phải blocker)

- **L-1:** v3 do Claude soạn khi đọc chunk; được kiểm chứng tự động, không có người duyệt. Held‑out chỉ là exploratory (DEC-07).
- **L-2:** Không có môi trường cô lập thật giữa "đơn vị khoá held‑out" và agent tối ưu policy. Cô lập dựa trên quy trình (file ngoài workspace, lệnh chỉ in ID/số), không phải kỹ thuật.
- **L-3:** Không có tập N do người viết, cũng không có synthetic challenge set độc lập (DEC-06).
