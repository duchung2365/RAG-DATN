# RESEARCH GOAL — Selective Retrieval Escalation for Efficient Educational RAG

**Uỷ quyền:** chủ dự án, ngày 30/11/2026 ("MASTER GOAL — AUTONOMOUS RAG RESEARCH & DEVELOPMENT").
**Thực hiện:** Claude Code, vận hành tự chủ theo các gate đã thống nhất.

## Mục tiêu

Tìm policy RAG phù hợp nhất cho kho học liệu hiện tại (snapshot `6916b5ee…`) bằng thực nghiệm có kiểm soát.

Mục tiêu nghiên cứu (không bắt buộc phải đạt; kết quả âm hoặc inconclusive đều hợp lệ):
- prompt token trung bình ≤ 50% so với C;
- p50 độ trễ giảm ≥ 40%;
- giữ chất lượng câu trả lời có căn cứ;
- kiểm soát bịa đặt và từ chối nhầm;
- trích dẫn đúng;
- tái lập được.

## Phạm vi

- **Policy:** C, L, W12, F, F_v3, K0_L, K0_W (đã cài ở M0, `POLICY_VERSION m0-1`).
- **Không làm:** GraphRAG, agentic, multi-agent, fine-tuning, đổi model/provider/corpus, đổi UI.

## Quyền hạn

**Tự quyết:**
- lập kế hoạch, cài đặt, kiểm thử, phân tích, sửa lỗi;
- chọn phương án kỹ thuật trong phạm vi protocol;
- kiểm chứng benchmark tự động (thay cho người duyệt; không giả danh người duyệt).

**Phải có chủ dự án:**
- ngân sách API;
- quyền gửi học liệu tới provider (D6);
- thao tác phá huỷ dữ liệu;
- truy cập thiếu;
- vấn đề làm mất hiệu lực toàn bộ nghiên cứu;
- push hoặc merge.

## Ràng buộc cứng

- API trả phí = 0 cho tới khi ngân sách và D6 được duyệt.
- Không sửa DB ứng dụng; không vô hiệu hoá test; không sửa golden.
- Không đổi benchmark sau khi đóng băng.
- Không đưa secret hoặc held‑out vào repo.

## Definition of Done

- M0–M4 xong, hoặc có kết luận dừng có căn cứ.
- Benchmark đã kiểm chứng và đóng băng.
- Đã so sánh các policy chính; đã chọn phương án theo bằng chứng (hoặc kết luận không có phương án tốt hơn C).
- Tái lập được; regression pass; có thống kê chi phí; công bố giới hạn.
- Có hướng dẫn sử dụng; có báo cáo cuối: `RAG_FINAL_RESEARCH_REPORT.md`, `RAG_FINAL_ARCHITECTURE.md`, `RAG_EXPERIMENT_RESULTS.md`, `RAG_REPRODUCIBILITY_GUIDE.md`, `RAG_PROJECT_COMPLETION_REPORT.md`.

## Khi khởi động lại phiên

Đọc theo thứ tự:
1. `RESEARCH_STATE.md`
2. `RESEARCH_TASKS.md`
3. `RESEARCH_BLOCKERS.md`
4. `RESEARCH_DECISIONS.md`

Tiếp tục từ checkpoint gần nhất; không làm lại từ đầu.
