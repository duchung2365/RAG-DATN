# PRODUCT STATE

Khởi động lại phiên: đọc STATE → TASKS → BLOCKERS → DECISIONS.

- Nhánh: `product/p0-foundation` (từ main@5f6b721). Chỉ commit cục bộ (OD4).
- DB demo: `runtime/product_demo/app.sqlite3` (bản sao v4). DB chính `runtime/app.sqlite3` v3, hash `9b3d256a…8ffd`, KHÔNG chạm.
- Chạy app: xem `PRODUCT_USER_GUIDE.md` §1.
- **Trạng thái: COMPLETE_LOCAL_MOCK · LIVE_VALIDATION_PENDING** (xem `PRODUCT_COMPLETION_REPORT.md`).

## Nhật ký milestone
| Milestone | Ngày | Commit | Test | Ghi chú |
|---|---|---|---|---|
| P0 + nền P1 | 05/12 | 2c95190 | 194+13 passed | BudgetGate, chat bền vững, v4 migration trên bản sao |
| P2/P3/P5 + UI | 05/12 | 9e16916 | 226 passed | quiz, Leitner, tiến độ, tóm tắt, thẻ, ghi chú, 5 trang học tập |
| P4/P6 | 05/12 | (commit kế tiếp) | 227 passed | lọc header/footer, báo cáo chất lượng, ảnh chụp, tài liệu |
