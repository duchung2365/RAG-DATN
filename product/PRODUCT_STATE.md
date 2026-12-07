# PRODUCT STATE

Khởi động lại phiên: đọc STATE → TASKS → BLOCKERS → DECISIONS.

- Nhánh: `product/p0-foundation` (từ main@5f6b721). Chỉ commit cục bộ (OD4/D4).
- DB demo: `runtime/product_demo/app.sqlite3` (bản sao v4). DB chính `runtime/app.sqlite3` **đã migrate v4 ngày 07/12** (D3; backup `runtime/backups/app_before_v4_20261207T080747Z.sqlite3`; 12 bảng cũ giữ nguyên số bản ghi, integrity ok). Trước đó: Hash file `9eafbd2d…` (đổi từ `9b3d256a…` lúc 23:01 05/12 do một phiên Streamlit không do công cụ khởi động; nội dung logic không đổi). 07/12 14:42 hash đổi tiếp thành `3c7aef02…` do một phiên `uv run streamlit run app.py` (không do công cụ khởi động) mở DB; kiểm mode=ro: vẫn v3, 192 tài liệu, 345 query_runs, 5 snapshot, integrity ok.
- Chạy app: `PRODUCT_USER_GUIDE.md` §1.
- **Trạng thái cuối (07/12): Software Verification PASS · Live AI Validation đã chạy, không đạt ngưỡng (41% câu dùng được theo agent review, ngưỡng 80%) · Human Quality Validation PENDING · USER_PILOT_PENDING.** Live bật (D1), app chạy trên DB chính với `EDURAG_LIVE_GENERATION=1`. Chương trình kết thúc sau P10; báo cáo cuối: `BAO_CAO_TONG_HOP_FINAL.md`.

## Nhật ký milestone
| Milestone | Ngày | Commit | Test | Ghi chú |
|---|---|---|---|---|
| P0 + nền P1 | 05/12 | 2c95190 | 194+13 passed | BudgetGate, chat bền vững, v4 migration trên bản sao |
| P2/P3/P5 + UI | 05/12 | 9e16916 | 226 passed | quiz, Leitner, tiến độ, tóm tắt, thẻ, ghi chú, 5 trang học tập |
| P4/P6 | 05/12 | 0d8246b | 227 passed | lọc header/footer, báo cáo chất lượng, ảnh chụp, tài liệu |
| P4 generator v3 | 05/12 | 0a0b6dc | 233 passed | lô phát triển tách riêng, cloze-v3; lô đánh giá 118/170 |
| P7a live path | 06/12 | 4e482ae | 237 passed | fake provider cho quiz/tóm tắt/thẻ, trần tổng, fallback offline, escape markdown, cách ly TCVN3 |
| P9 vòng học | 06/12 | 85d3ce4 | 241 passed | luyện lại phần yếu từ Tiến độ, thống kê thẻ tách khỏi quiz, AppTest J6 |
| P8 freeze | 06/12 | 6ccbea5 | 243 passed | holdout manifest 11 tài liệu, rubric, harness; chốt trước khi chạy |
| P8 kết quả + P10 | 06/12 | 54bb0d8 | 243 passed | holdout offline chạy 1 lần; migrate giữ khoá EXCLUSIVE; UI thật: báo thiếu câu khi luyện lại |
| D1/D3 + live holdout | 07/12 | (commit kế tiếp) | 243 passed | migrate DB chính, bật live, holdout live 80/110, agent review 33/80 dùng được |
