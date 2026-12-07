# PRODUCT TASKS

Trạng thái: [x] xong · [P] chờ quyền/nhân lực · [-] ngoài phạm vi

## P0–P6 (05/12)
- [x] Service layer `code/edu/`, BudgetGate, schema v4 + migration (bản sao), Thư viện, quiz offline + kiểm tra 3 tầng, Leitner, tiến độ, tóm tắt, thẻ, ghi chú, tài liệu

## P7 Live AI
- [x] Đường live cho quiz, tóm tắt, thẻ; tầng ngữ nghĩa `mcq-proxy-v2` (thêm `distractors_plausible`); lỗi provider → `semantic_unavailable`, không chấp nhận câu
- [x] Fallback offline khi live không ra kết quả (có nhãn, giữ `live_attempt`)
- [x] Test bằng fake provider cho cả quiz, tóm tắt, thẻ (`LiveWithFakeProvider`)
- [x] BudgetGate: trần ngày + trần tổng mọi ngày, tính cả yêu cầu đang bay và retry (mỗi lần gửi đặt trước riêng, SDK `max_retries=0`)
- [x] Chạy live thật (07/12): UI tạo đề AI 5/5; holdout live 337k token

## P8 Kiểm chứng chất lượng
- [x] Đóng băng generator/prompt/validator/rubric/holdout manifest (6ccbea5) trước khi chạy
- [x] Holdout 11 tài liệu không trùng dev/batch (sha, tên, document_id); không dùng dữ liệu M0–M4
- [x] Chạy offline một lần: grounding, citation integrity, rejection, token, latency
- [x] Live trên holdout (07/12): 80/110 câu, citation 80/80; agent review 33/80 dùng được — không đạt ngưỡng 80%
- [P] Người duyệt theo `quality/REVIEW_RUBRIC.md` — HUMAN_REVIEW_PENDING (D2: không bắt buộc)

## P9 Trải nghiệm
- [x] Vòng khép kín Thư viện → Tóm tắt/Hỏi đáp → Quiz → Chấm → Giải thích → Ôn tập → Tiến độ → Luyện lại phần yếu
- [x] Nút "Luyện lại phần này" ở Tiến độ; báo khi đề luyện lại thiếu câu
- [x] Lịch sử ôn thẻ trong thống kê, tách khỏi kết quả quiz
- [x] AppTest J6 toàn vòng + kiểm tra giao diện thật trên Chrome (06/12)
- [P] USER_PILOT_PENDING (không có người tham gia)

## P10 Độ tin cậy
- [x] Escape markdown cho mọi văn bản học liệu/generator (không tải ảnh/link ngoài)
- [x] Phát hiện + cách ly TCVN3 (quiz/thẻ/tóm tắt không dùng; UI cảnh báo)
- [x] Kiểm distractor gần trùng đáp án (`distractor_near_copy`)
- [x] `edu/text.py` gom heuristic dùng chung
- [x] Test stale và citation (holdout kiểm lại 57/57, 221/221, 75/75)
- [x] Migration: khoá EXCLUSIVE trước khi backup, từ chối khi DB đang được dùng, rollback; Policy C/M0–M4/snapshot không đổi
- [x] Migrate DB chính (07/12) sau khi tắt app đang mở và tập dượt trên bản sao
- [-] Chuyển mã TCVN3 ở ingest (chỉ cách ly, không chuyển mã)
