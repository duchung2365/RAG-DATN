# PRODUCT STATE

Khởi động lại phiên: đọc STATE → TASKS → BLOCKERS → DECISIONS.

- Nhánh: `product/p0-foundation` (từ main@5f6b721). Chỉ commit cục bộ (OD4).
- DB demo: `runtime/product_demo/app.sqlite3` (bản sao v4). DB chính `runtime/app.sqlite3` vẫn ở v3 (192 tài liệu, 345 query_runs), chưa migrate. Hash file đổi `9b3d256a…` → `9eafbd2d…` do một phiên Streamlit (không do công cụ khởi động) mở DB lúc 23:01; nội dung logic không đổi (xem báo cáo chất lượng §5). Không migrate.
- Chạy app: xem `PRODUCT_USER_GUIDE.md` §1.
- **Trạng thái: COMPLETE_LOCAL_MOCK · LIVE_VALIDATION_PENDING** (xem `PRODUCT_COMPLETION_REPORT.md`).

## Nhật ký milestone
| Milestone | Ngày | Commit | Test | Ghi chú |
|---|---|---|---|---|
| P0 + nền P1 | 05/12 | 2c95190 | 194+13 passed | BudgetGate, chat bền vững, v4 migration trên bản sao |
| P2/P3/P5 + UI | 05/12 | 9e16916 | 226 passed | quiz, Leitner, tiến độ, tóm tắt, thẻ, ghi chú, 5 trang học tập |
| P4/P6 | 05/12 | 0d8246b | 227 passed | lọc header/footer, báo cáo chất lượng, ảnh chụp, tài liệu |
| P4 generator v3 | 05/12 | (commit kế tiếp) | 233 passed | lô phát triển tách riêng, cloze-v3, thẻ/tóm tắt lọc câu nhiễu; lô đánh giá 118/170 |
