# PRODUCT BLOCKERS

| ID | Mô tả | Loại | Ảnh hưởng | Cách gỡ |
|---|---|---|---|---|
| D1 | Chưa có quyền gửi học liệu tới provider + ngân sách cho sinh nội dung | Quyền | Live AI Validation PENDING: chưa có câu live, chưa đo token/độ trễ thật, tầng ngữ nghĩa chỉ chạy với fake provider | Chủ dự án đặt `product_live_generation_permitted: true`, trần `product` ngày và tổng > 0 trong `PRODUCT_BUDGET.json`, `EDURAG_LIVE_GENERATION=1`, rồi chạy `python -m edu.quality --out ../product/quality --db <bản sao> --set holdout --live` |
| D2 | Không có người duyệt câu hỏi (không bắt buộc) | Nhân lực | Human Quality Validation PENDING: không công bố được độ đúng/độ hữu ích | Người duyệt điền `reviewer_verdict` trong `quality/holdout_items_for_review.json` theo `quality/REVIEW_RUBRIC.md` |
| D3 | DB chính chưa migrate v4 | Quyền | Trang học tập chỉ chạy trên bản sao | Chủ dự án làm theo `PRODUCT_USER_GUIDE.md` §3 |
| — | Không có người tham gia pilot | Nhân lực | USER_PILOT_PENDING | — |
