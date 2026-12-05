# Báo cáo hoàn thành sản phẩm EduRAG — 05/12/2026

**Trạng thái: COMPLETE_LOCAL_MOCK · LIVE_VALIDATION_PENDING.** Không phải production-ready.

Nhánh `product/p0-foundation`, chỉ commit cục bộ (OD4), chưa merge, chưa push.

## Đã giao

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| P0 | Service layer `code/edu/`, BudgetGate (qa 300k/ngày, product 0), nhãn W12 thử nghiệm, Policy C và golden giữ nguyên | Xong |
| P1 | Schema v4 + migration trên bản sao, hội thoại bền vững, Thư viện (đọc trang, mở PDF đúng trang, tìm trong tài liệu), bộ lọc phạm vi | Xong |
| P2 | Sinh quiz (offline có nhãn; live có cổng nhưng tắt), kiểm tra 3 tầng, lưu bất biến, làm bài, chấm phía server, giải thích có nguồn, chat → quiz | Xong (offline) |
| P3 | Sổ câu sai, Leitner 5 hộp, phiên ôn, tiến độ theo tài liệu và khoảng trang, nguồn stale | Xong |
| P4 | Mutation report, lô đánh giá offline 17 tài liệu, E2E AppTest, trạng thái rỗng/lỗi, 7 ảnh chụp thực tế | Xong; 2 lỗi phát hiện qua ảnh chụp đã sửa |
| P5 | Tóm tắt theo khoảng trang (cache), thẻ ghi nhớ, ghi chú, dashboard token | Xong (offline) |
| P6 | Tài liệu: kiến trúc, hướng dẫn sử dụng + migration, chất lượng, demo, bảo vệ; cập nhật PROJECT_PLAN, README | Xong |

## Kiểm chứng

- 227 test pass, 227 subtests pass. Ruff sạch.
- DB chính `runtime/app.sqlite3` vẫn ở v3, hash `9b3d256a…8ffd`, không đổi.
- Chi tiết số liệu: [PRODUCT_QUALITY_REPORT.md](PRODUCT_QUALITY_REPORT.md).

## Chưa làm / đang chờ

| Việc | Lý do | Cần gì |
|---|---|---|
| Sinh quiz, tóm tắt, thẻ bằng AI; tầng kiểm tra ngữ nghĩa | OD1 chưa cho gửi học liệu | Chủ dự án cấp quyền + trần `product` > 0 |
| Người duyệt câu hỏi, pilot với người học | Không được giả mạo human validation | Người duyệt điền `reviewer_verdict` trong `offline_batch_items_for_review.json` |
| Nâng cấp DB chính | OD3 | Chủ dự án chạy theo PRODUCT_USER_GUIDE §3 |
| Chất lượng câu hỏi offline | Heuristic cloze: khoảng 4/10 câu mẫu có giá trị học tập (công cụ tự xem) | Live generation hoặc cải thiện heuristic |
| Nhiều người dùng, xác thực, triển khai | Ngoài phạm vi (chỉ chạy 127.0.0.1) | — |

## Tài liệu

[Kiến trúc](PRODUCT_ARCHITECTURE.md) · [Hướng dẫn sử dụng](PRODUCT_USER_GUIDE.md) · [Chất lượng](PRODUCT_QUALITY_REPORT.md) · [Demo](DEMO_SCENARIO.md) · [Bảo vệ](DEFENSE_GUIDE.md) · [Quyết định](PRODUCT_DECISIONS.md) · [Blocker](PRODUCT_BLOCKERS.md)
