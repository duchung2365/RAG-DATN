# Báo cáo hoàn thành sản phẩm EduRAG — 06/12/2026

**Software Verification PASS · Live AI Validation đã chạy, không đạt ngưỡng chất lượng · Human Quality Validation PENDING · USER_PILOT_PENDING.** Không phải production-ready.

Nhánh `product/p0-foundation`, chỉ commit cục bộ (D4), chưa merge, chưa push. Báo cáo tổng hợp cuối: [BAO_CAO_TONG_HOP_FINAL.md](BAO_CAO_TONG_HOP_FINAL.md).

## Đã giao

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| P0 | Service layer `code/edu/`, BudgetGate, Policy C và golden giữ nguyên | Xong |
| P1 | Schema v4 + migration trên bản sao, hội thoại bền vững, Thư viện, lọc phạm vi | Xong |
| P2 | Quiz offline + live có cổng, kiểm tra 3 tầng, lưu bất biến, chấm phía server, giải thích có nguồn, chat → quiz | Xong |
| P3 | Sổ câu sai, Leitner 5 hộp, phiên ôn, tiến độ, stale | Xong |
| P4 | Mutation report, lô dev/đánh giá tách riêng, cloze-v3, AppTest, ảnh chụp | Xong |
| P5 | Tóm tắt, thẻ ghi nhớ, ghi chú, dashboard token | Xong |
| P6 | Tài liệu, cập nhật PROJECT_PLAN/README | Xong |
| P7 | Live quiz/tóm tắt/thẻ + tầng ngữ nghĩa, fallback offline, trần ngày + tổng, test fake provider | Xong; chạy thật 07/12 |
| P8 | Đóng băng + holdout 11 tài liệu, offline + live mỗi chế độ một lần | Xong; agent review 41% dùng được (< 80%); người duyệt chờ D2 |
| P9 | Vòng khép kín đến *Luyện lại phần này*, thẻ tách khỏi quiz, J6 + UI thật | Xong; pilot USER_PILOT_PENDING |
| P10 | Escape markdown, cách ly TCVN3, distractor gần trùng, `edu/text.py`, migration dưới khoá EXCLUSIVE | Xong; DB chính đã migrate 07/12 |

## Kiểm chứng

- 243 test + 228 subtest pass, Ruff sạch (06/12).
- Holdout offline: 57/110 câu, citation 57/57; tóm tắt 221/221; thẻ 75/75; 0 token; trung vị 42 ms. Chi tiết: [PRODUCT_QUALITY_REPORT.md](PRODUCT_QUALITY_REPORT.md) §3b.
- Holdout live: 80/110 câu, citation 80/80, 337k token, trung vị 28,8 s. Agent review 33/80 dùng được.
- DB chính `runtime/app.sqlite3` đã lên v4 (07/12), có backup.

## Chưa làm / đang chờ

| Việc | Cần gì |
|---|---|
| Câu live đạt ngưỡng ≥80% dùng được | Cần prompt mới + holdout mới (không chỉnh trên holdout này) |
| Người duyệt câu hỏi | D2: điền `reviewer_verdict` theo rubric |
| Pilot người học | Người tham gia |
| Chuyển mã TCVN3 ở ingest (hiện chỉ cách ly) | Ngoài phạm vi |
| Nhiều người dùng, xác thực, triển khai | Ngoài phạm vi (chỉ 127.0.0.1) |

## Tài liệu

[Kiến trúc](PRODUCT_ARCHITECTURE.md) · [Hướng dẫn sử dụng](PRODUCT_USER_GUIDE.md) · [Chất lượng](PRODUCT_QUALITY_REPORT.md) · [Demo](DEMO_SCENARIO.md) · [Bảo vệ](DEFENSE_GUIDE.md) · [Quyết định](PRODUCT_DECISIONS.md) · [Blocker](PRODUCT_BLOCKERS.md)
