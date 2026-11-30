# RESEARCH STATE

**Checkpoint:** 01/12/2026, nhánh `research/m0`. **Chương trình nghiên cứu đã hoàn tất.** Kết quả M4 là inconclusive; ứng dụng giữ C (DEC‑11).

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| M0 | PASS | `RAG_M0_IMPLEMENTATION_REPORT.md` |
| Phase 1 (benchmark) | XONG | v3 156/156; dev 66 / test 90; LOCKED v1 (`fec65f6`); `freeze-6ae00d2c83fda2f4` |
| Phase 2 (E1 offline) | XONG | `RAG_DEV_RETRIEVAL_REPORT.md` |
| Phase 3 (M2‑c, E2/E3/E5, sàng lọc) | XONG | L và W12 qua; K0 không qua (độ nhạy 0,381); E7 không kích hoạt; khoá W12 (`candidate_lock.json`) |
| Phase 4 (M4 held‑out) | XONG, **inconclusive** | Chủ dự án chạy 30/11 21:54 → 01/12 00:13; 360 lượt, 4 lỗi dịch vụ. `experiments/m4_analysis.json` |
| Báo cáo cuối | XONG | `RAG_FINAL_RESEARCH_REPORT.md`, `RAG_EXPERIMENT_RESULTS.md`, `RAG_PROJECT_COMPLETION_REPORT.md`, `RAG_FINAL_ARCHITECTURE.md`, `RAG_REPRODUCIBILITY_GUIDE.md` |
| Test | 191 passed + 190 subtests; ruff sạch | |
| DB ứng dụng, snapshot | Không đổi snapshot (`6916b5ee…`); thực nghiệm dùng bản sao | |
| Ngân sách | 8.290.526 / 30.000.000 token đã hạch toán; khoảng 29 nghìn token ngoài sổ (sự cố E5) | `RESEARCH_BUDGET.json` |

**Kết quả chính.**
- W12 − C trên held‑out: Δ gc = −5,7 pp, [LB5 −12,2; UB95 +0,7] pp, 79 câu có đáp án, 62 cụm, p_d 0,177.
- W12 dùng 35% prompt token và 54% p50 của C; p95 vượt C 8,8 s.
- AC3, AC4, AC5 đạt. Không tuyên bố thành công.

**Sau checkpoint này:**
- Không còn việc nào thuộc protocol v1.
- Mọi vòng tiếp theo cần protocol mới và held‑out mới (`RAG_FINAL_RESEARCH_REPORT.md` §6).
- Sự cố E5 và lô dang dở được ghi ở `RAG_EXPERIMENT_RESULTS.md` §5 và `RAG_FINAL_RESEARCH_REPORT.md` §5 (S‑1).
