# RAG PROJECT COMPLETION REPORT

**Ngày:** 01/12/2026 · **Nhánh:** đã merge vào `main` bằng một commit squash; lịch sử chi tiết ở nhánh cục bộ `research/m0`, không push vì chứa bản nháp held‑out (DEC‑13) · **Trạng thái:** chương trình nghiên cứu đã hoàn tất. Kết quả chính là inconclusive. Ứng dụng giữ policy C.

## 1. Các giai đoạn

| Giai đoạn | Trạng thái | Bằng chứng |
|---|---|---|
| M0: hạ tầng đo, đóng băng C, các policy | PASS | `RAG_M0_IMPLEMENTATION_REPORT.md` |
| Phase 1: benchmark tự động, chia, khoá protocol | Xong | `4f0ee37`, `fec65f6`, `7f0e4cd`; `freeze-6ae00d2c83fda2f4` |
| Phase 2: E1 offline | Xong | `c796bc8`, `RAG_DEV_RETRIEVAL_REPORT.md` |
| Phase 3: M2‑c, E2/E3/E5, sàng lọc, khoá ứng viên | Xong. W12 được chọn; K0 không qua; E7 không kích hoạt | `6f6d680`, `86d5b0a`, `experiments/m3_screening.json`, `candidate_lock.json` |
| Phase 4: M4 held‑out (chủ dự án chạy) | Xong. **Inconclusive** | `experiments/m4_export.json`, `experiments/m4_analysis.json` |
| Hiệu chuẩn judge với người | Không thực hiện vì không có người chấm. Đã ghi giới hạn | Protocol Phụ lục A |

## 2. Sản phẩm bàn giao

| Tài liệu | Nội dung |
|---|---|
| `RAG_FINAL_RESEARCH_REPORT.md` | Câu hỏi, phương pháp, kết quả, kết luận, giới hạn |
| `RAG_EXPERIMENT_RESULTS.md` | Toàn bộ bảng số E1, M2‑c, M3, M4, chi phí |
| `RAG_FINAL_ARCHITECTURE.md` | Kiến trúc đã cài và policy cuối |
| `RAG_REPRODUCIBILITY_GUIDE.md` | Lệnh tái lập từng phần, hash đối chiếu |
| `RAG_EXPERIMENT_PROTOCOL.md` | Protocol LOCKED v1 (không sửa sau khi khoá) |
| `RESEARCH_STATE.md`, `RESEARCH_TASKS.md`, `RESEARCH_DECISIONS.md`, `RESEARCH_BLOCKERS.md`, `RESEARCH_BUDGET.json` | Trạng thái, nhiệm vụ, quyết định DEC‑01…DEC‑11, giới hạn, sổ ngân sách |

**Code nghiên cứu trong `code/`:**
- `benchmark.py`, `offline_analysis.py`, `research_runner.py`;
- các policy trong `rag.py`;
- `evaluate.py` gồm judge, bootstrap, NI và Held‑out Guard;
- `telemetry.py`, `errors.py`.

**Kiểm thử:** 191 passed, 190 subtests; ruff sạch. Mọi kết nối mạng bị chặn trong test.

## 3. Đối chiếu ràng buộc

| Ràng buộc | Thực hiện |
|---|---|
| Không push hoặc merge `main` khi chưa được phép | Chỉ merge và push sau khi chủ dự án yêu cầu (01/12). Chỉ push `main` (squash), không push lịch sử có held‑out (DEC‑13) |
| Không phá UI, không sửa DB ứng dụng | `app.py` gọi `answer_question` mặc định, tức C. Thực nghiệm dùng bản sao DB (`runtime/research/dev.sqlite3`, `%USERPROFILE%\RAG_HELDOUT\heldout.sqlite3`). Snapshot `6916b5ee…` không đổi |
| Không vô hiệu hoá test, không sửa golden fixture | Đúng. Golden C `0896418…ac441` giữ nguyên |
| Không đổi benchmark sau khi freeze | Đúng. dataset sha `78ab8475…` của M4 trùng manifest |
| Không đưa secrets hoặc held‑out vào repo | Held‑out ở `%USERPROFILE%\RAG_HELDOUT\`. Repo chỉ có bản xuất ID và số. Không đọc `.env` |
| Không dùng gold answer hoặc gold evidence ở runtime | Đúng. Gold chỉ dùng trong judge và phân tích |
| Không giả mạo human validation | Mọi chỗ ghi "kiểm chứng tự động", "judge tự động" |
| Tách đơn vị held‑out khỏi agent tối ưu | Chỉ tách bằng quy trình: chủ dự án tự chạy M4, agent nhận export không có văn bản. Đã ghi là giới hạn L‑2, không tuyên bố độc lập tuyệt đối |
| Không tinh chỉnh theo held‑out, không chạy lại test | Ứng viên khoá trước M4 (`candidate_lock.json`, 30/11 17:21). M4 chạy một lần. Phân tích đuôi độ trễ chỉ là mô tả |
| Không NI về chất lượng giáo dục khi chưa hiệu chuẩn judge | Kết quả là inconclusive. Mọi phát biểu ghi rõ "theo judge tự động" |
| Ngân sách và D6 | Chỉ gọi API sau DEC‑10. Không đổi model, không tăng trần |
| Ngoài phạm vi (GraphRAG, agentic, fine‑tuning) | Không thực hiện |

## 4. Ngân sách

- Đã hạch toán **8.290.526 token**, bằng 27,6% trần 30M.
  - M2: 71.187.
  - M3: 6.285.307.
  - M4: 1.934.032.
- Ngoài sổ: khoảng 29 nghìn token vào do sự cố E5, ghi trong `RAG_EXPERIMENT_RESULTS.md` §5.
- Tổng request API đã ghi: 14.144.
- Bảng giá chưa được điền, nên không quy đổi ra tiền.

## 5. Kết quả cho người ra quyết định

- **Giữ C làm mặc định.** Không có thay đổi nào cho người dùng ứng dụng.
- W12 tiết kiệm khoảng 65% token và khoảng 45% thời gian trung vị. Trong 180 lượt held‑out của W12, không có câu trả lời sai hoặc không căn cứ. Tuy vậy, chưa chứng minh được W12 giữ chất lượng: ước lượng giảm 5,7 pp, khoảng tin cậy rộng, và W12 từ chối trả lời nhiều hơn.
- Muốn kết luận cần một held‑out mới khoảng 180 câu có đáp án hoặc hơn, kèm hiệu chuẩn judge với người (`RAG_FINAL_RESEARCH_REPORT.md` §6).

## 6. Việc còn lại cho chủ dự án

1. Nếu muốn tiếp tục, cấp nguồn câu hỏi hoặc người chấm độc lập cho vòng held‑out mới.
2. Điền bảng giá vào `RESEARCH_BUDGET.json` nếu cần báo cáo chi phí bằng tiền.
