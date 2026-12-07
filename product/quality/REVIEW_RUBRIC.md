# Rubric đánh giá câu hỏi (đóng băng 06/12/2026, trước khi chạy holdout)

Áp dụng cho từng câu trong `holdout_items_for_review.json` (và `holdout_live_items_for_review.json` nếu có).

- Người duyệt điền `reviewer_verdict` theo mẫu `{"grounded":0/1,"correct":0/1,"unique":0/1,"distractors":0/1,"useful":0/1,"reviewer":"R1","note":""}`.
- Công cụ không bao giờ điền trường này.

| Tiêu chí | 1 khi | 0 khi |
|---|---|---|
| grounded | Câu trích và đáp án có trong tài liệu ở đúng trang | Đáp án cần kiến thức ngoài trang, hoặc trích sai |
| correct | Đáp án đánh dấu là đúng theo tài liệu | Đáp án sai hoặc không xác định được |
| unique | Chỉ một phương án đúng | Hai phương án trở lên cùng đúng, hoặc câu mơ hồ |
| distractors | Ba phương án sai cùng chủ đề, cùng loại, không loại được chỉ bằng thường thức | Có phương án lạc đề, khác loại, hoặc gần trùng đáp án |
| useful | Kiểm tra một khái niệm hay kiến thức của bài | Hỏi từ chung chung, câu cụt, tiêu đề, trích dẫn, số liệu vụn |

**Câu "dùng được"** là câu đạt cả 5 tiêu chí.

**Ngưỡng chốt trước khi xem kết quả:**
- Câu live: ≥ 80% dùng được.
- Câu offline: chỉ báo số liệu, không đặt ngưỡng, vì offline là baseline.

**Cách báo cáo:**
- Tỉ lệ kèm khoảng tin cậy Wilson 95%.
- Nếu có 2 người duyệt: báo thêm Cohen κ cho từng tiêu chí.
- Không có người duyệt thì ghi `HUMAN_REVIEW_PENDING`. Không thay bằng điểm do agent tự chấm.

**Quy tắc:** sau khi đã chạy holdout, không chỉnh generator, prompt hay validator rồi chạy lại trên chính holdout này để báo cáo. Phiên bản mới cần holdout mới.

**Ghi chú 07/12:** chủ dự án yêu cầu agent tự duyệt câu live. Kết quả để riêng ở `holdout_live_agent_review.json` (trường `agent_verdict`), báo cáo là AGENT_REVIEW. `reviewer_verdict` vẫn trống; HUMAN_REVIEW_PENDING không đổi.
