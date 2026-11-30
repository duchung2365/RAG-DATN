# RESEARCH TASKS

Trạng thái: `[x]` xong · `[~]` đang làm · `[ ]` chưa · `[B]` bị chặn (xem `RESEARCH_BLOCKERS.md`).

## M0–M1.1 (đã xong)

- [x] M0.0–M0.3: hạ tầng đo, đóng băng C, policy (`35f40e3` … `503b7f9`, `f47d9f4`)
- [x] M1.1: công cụ benchmark, protocol nháp (`ff39529`, `24bbc51`)

## Phase 1 — Benchmark tự động

- [x] P1.1 Cài `auto-validation-v1` (`benchmark.py audit`) và test trên dữ liệu tổng hợp
- [x] P1.2 Hiệu chỉnh trên dev (v2, debug, diagnostic, dialogue); khoá ngưỡng
- [x] P1.3 Chạy trên v3 (chỉ in ID/cờ), quyết định tự động accept/quarantine, tạo dataset `automated_validated`
- [x] P1.4 Chia A, tạo v3_dev (repo) và v3_test (ngoài workspace)
- [x] P1.5 Đưa held‑out ra ngoài workspace (DEC-08); legacy guard dùng digest hằng số
- [x] P1.6 Khoá protocol (LOCKED v1), tạo manifest và đóng băng; ghi `freeze_id`

Kết quả Phase 1: v1.1, 156/156 accept; dev 66 / test 90; `freeze-6ae00d2c83fda2f4`; protocol khoá tại `fec65f6`.

## Phase 2 — Retrieval research (offline)

- [x] P2.1 E1 từ log có sẵn: R@k, độ phủ nhóm, lỗi truy xuất ban đầu, BM25/dense lệch nhau, đóng góp của expand/select/coverage, chunk bị bỏ, token context
- [x] P2.2 BM25 cục bộ cho các tập dev mới (v3_dev, diagnostic): R@k, trang N, Việt–Anh (lexical)
- [x] P2.3 `RAG_DEV_RETRIEVAL_REPORT.md` (`c796bc8`)

## Phase 3 — Policy experiments

- [x] P3.1 Runner theo lô có trần token, dry‑run và ước tính chi phí offline
- [x] P3.2 Pilot kế toán M2‑c (`6f6d680`): 10 × C, 0 lỗi, usage khớp dự toán
- [x] P3.3 E2/E3/E5 đủ 60 lô. Sàng lọc E6 cho thấy hai biến thể K0 dưới ngưỡng phát hiện thiếu bằng chứng, nên không kích hoạt E7. Đã khóa W12 cho M4
- [x] P3.4 Công cụ M4 cho chủ dự án: `m4-run`, `m4-export` (allowlist, không văn bản), `m4-analyze` (§8)
- [—] Hiệu chuẩn judge với người: không có người chấm (Phụ lục A); chỉ báo cáo giới hạn

## Phase 4 — Held‑out

- [x] P4.1 Chủ dự án chạy held‑out sau `lock` (exploratory, đã đăng ký trước): 360 lượt, export ID/số
- [x] P4.2 `m4-analyze`: inconclusive; AC3/AC4/AC5 đạt; giữ C (DEC‑11)

## Tài liệu cuối

- [x] D.1 `RAG_FINAL_ARCHITECTURE.md`, `RAG_REPRODUCIBILITY_GUIDE.md` (có thể viết trước)
- [x] D.2 `RAG_FINAL_RESEARCH_REPORT.md`, `RAG_EXPERIMENT_RESULTS.md`, `RAG_PROJECT_COMPLETION_REPORT.md`
- [x] D.3 Dọn tài liệu kế hoạch đã bị thay thế (DEC‑12)

## Việc kế tiếp

Không còn việc thuộc protocol v1. Các việc chờ chủ dự án nằm ở `RAG_PROJECT_COMPLETION_REPORT.md` §6.
