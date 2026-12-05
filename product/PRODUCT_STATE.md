# PRODUCT STATE

Khởi động lại phiên: đọc STATE → TASKS → BLOCKERS → DECISIONS.

- Nhánh: `product/p0-foundation` (từ main@5f6b721). Chỉ commit cục bộ (OD4).
- DB demo: `runtime/product_demo/app.sqlite3` (bản sao đã migrate v4). DB chính `runtime/app.sqlite3` v3, hash `9b3d256a…8ffd`, KHÔNG chạm.
- Chạy app trên bản sao: `cd code; $env:RAG_DATABASE="..\runtime\product_demo\app.sqlite3"; .venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1`
- Trạng thái DoD hiện tại: đang phát triển (chưa COMPLETE_LOCAL_MOCK). Live: LIVE_VALIDATION_PENDING (OD1).

## Nhật ký milestone
| Milestone | Ngày | Commit | Test | Ghi chú |
|---|---|---|---|---|
| P0 + nền P1 | 05/12 | (xem git log) | 194+13 passed, Ruff sạch | BudgetGate, chat bền vững, v4 migration trên bản sao |
