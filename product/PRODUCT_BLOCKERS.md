# PRODUCT BLOCKERS

| ID | Mô tả | Loại | Ảnh hưởng | Cách gỡ |
|---|---|---|---|---|
| B-1 | Chưa có quyền gửi học liệu tới OpenAI cho sinh quiz/tóm tắt (OD1) | Quyền | Không có pilot live, semantic proxy không chạy thật → LIVE_VALIDATION_PENDING | Chủ dự án cấp quyền + trần token |
| B-2 | DB chính chưa migrate v4 (OD3) | Quyền | Sản phẩm trên DB chính chỉ dùng được sau khi chủ dự án chạy migrate | Làm theo hướng dẫn migration |
| B-3 | Chưa có người duyệt câu hỏi / pilot người học | Nhân lực | Không công bố được độ chính xác quiz | Điền `reviewer_verdict` trong `product/quality/offline_batch_items_for_review.json` |
