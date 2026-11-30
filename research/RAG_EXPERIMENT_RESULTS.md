# RAG EXPERIMENT RESULTS

Bảng số liệu của toàn bộ chương trình *Selective Retrieval Escalation*. Diễn giải và kết luận ở `RAG_FINAL_RESEARCH_REPORT.md`.

**Mốc chung:**
- Protocol LOCKED v1 (`RAG_EXPERIMENT_PROTOCOL.md`), `freeze-6ae00d2c83fda2f4` (manifest sha256 `3134ab7b…`).
- Snapshot `6916b5ee…`, `policy_version m0-1`, model sinh và judge `gpt-4o-mini`, embedding `text-embedding-3-small`.
- Truy xuất `hybrid`, mode `retry`, embedding memo, judge chỉ thấy evidence được trích (`cited`), không dùng lịch sử hội thoại.

**Cách đọc số:**
- `gc` (chỉ số chính) = answered ∧ grounded ∧ correct, tính trên câu có đáp án, trung bình 2 lượt.
- Token là prompt token của kênh online (sinh và embedding) theo ledger; judge tính riêng.
- Δ = gc(ứng viên) − gc(C), đơn vị điểm phần trăm (pp).
- LB5/UB95: phân vị 5%/95% của bootstrap cụm cặp, 10.000 lần lấy mẫu, seed 20261130.

## 1. E1 — truy xuất offline (Phase 2, 0 API)

Chi tiết: `RAG_DEV_RETRIEVAL_REPORT.md`, `experiments/20261130_e1_offline_retrieval.json`.

- **Độ phủ nhóm@5 trên test v2 (dev):** BM25 0,61; dense 0,77; hybrid 0,74.
  - Trên tập này hybrid RRF kém dense đơn thuần.
  - Không câu nào chỉ BM25 tìm được.
- **Lỗi top‑5 tập trung ở câu có bằng chứng tiếng Anh:** v2 có 4/8 câu lỗi là câu tiếng Anh, trong khi toàn tập có 8/31 câu tiếng Anh.
- **Thành phần của C:** select đóng góp nhiều nhất; vòng coverage không thêm trang gold nào trên dev.

## 2. M2‑c — pilot kế toán

- 10 lượt C, 0 lỗi.
- 6.043 prompt token/câu, so với dự toán 6.015.
- Judge `cited` khoảng 990 token/lượt.
- Pilot không dùng để sàng lọc.

## 3. M3 — dev (E2, E3, E5; 162 câu × 2 lượt mỗi policy)

147 câu có đáp án, 28 cụm. Nguồn: `experiments/m3_screening.json` (sha256 `efe22900…`, trùng `candidate_lock.json`).

| Policy | gc | grounded | sai/không căn cứ (mọi câu) | từ chối sai | abstention recall | citation_rejected | service_error | token/lượt | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **C** (đối chứng) | 86,73% | 96,18% | 1,02% | 0 | 100% | 1,85% | 0 | 6.077,6 | 9,87 | 12,63 |
| L | **89,12%** | 96,23% | 0 | 0 | 96,67% | 0,62% | 0,31% | 3.922,1 | 6,86 | 9,52 |
| **W12** | 85,71% | 95,49% | 1,70% | 0,68% | 100% | 1,23% | 0 | 2.100,6 | 5,89 | 8,65 |
| F | 76,19% | 90,65% | 2,04% | 4,08% | 100% | 1,23% | 0 | 1.040,6 | 3,17 | 5,37 |
| F_v3 | 71,43% | 88,58% | 1,02% | 4,42% | 100% | 8,33% | 0 | 1.236,0 | 3,03 | 6,50 |
| K0_L (replay) | 83,67% | 90,31% | 1,02% | 0 | 96,67% | 1,54% | 0,31% | 2.182,7 | — | — |
| K0_W (replay) | 82,88% | 89,93% | 1,03% | 0,68% | 100% | 0,62% | 0 | 1.726,5 | — | — |

- F và F_v3 là khối dựng của K0, không phải ứng viên.
- K0 được dựng lại bằng replay từ các lượt F_v3 cộng L/W12. Độ phủ replay: K0_L 324/324, K0_W 322/324. Replay không có độ trễ thật (§12).

### Sàng lọc (§7)

| Ứng viên | Δ (pp) | LB5 | UB95 | thắng/thua | p_d | n cần (δ = 0,08) | AC3 | AC4 | Riêng K0 | Kết quả |
|---|---:|---:|---:|---|---:|---:|---|---|---|---|
| L | +2,38 | +0,61 | +4,37 | 7/2 | 0,061 | 59 | đạt | đạt | — | **qua** |
| W12 | −1,02 | −5,45 | +3,14 | 7/10 | 0,116 | 112 | đạt | đạt | — | **qua, được chọn** (rẻ nhất) |
| K0_L | −3,06 | −5,71 | −0,37 | 9/15 | 0,163 | 158 | đạt | đạt | độ nhạy 0,381 [0,25; 0,53] | không qua |
| K0_W | −3,77 | −7,05 | −0,89 | 9/16 | 0,171 | 166 | đạt | đạt | độ nhạy 0,381 [0,25; 0,53] | không qua |

**Chi tiết K0:**
- Tín hiệu tự báo của F_v3 chỉ bắt được 16/42 ca thiếu bằng chứng, dưới ngưỡng 0,8.
- Lỗi trên các câu được chấp nhận nhanh là 16,6–16,7%. Tham chiếu trên cùng nhóm câu là 13,4–13,5%, nên vẫn trong ngưỡng +5 pp.
- E7 không được kích hoạt.

**Khoá ứng viên:** W12, `m4_allowed=true`, ghi lúc 30/11 17:21 (UTC+7) tại `c248518`, trước khi có lượt held‑out nào.

## 4. M4 — held‑out (v3‑test, chủ dự án tự chạy, §11.4)

**Điều kiện chạy:**
- 90 câu: 79 có đáp án, 11 không đáp án.
- 62 cụm trong phần có đáp án (72 cụm trên toàn tập).
- Thứ tự đối trọng C1 → W12‑1 → W12‑2 → C2.
- Chạy từ 30/11 21:54 đến khoảng 01/12 00:10.

**Kiểm tra tính toàn vẹn:**
- Cả 4 lượt có `git_head 86d5b0a`, `git_dirty=false`, hash code trùng nhau.
- dataset sha256 `78ab8475…` trùng manifest.
- `freeze_id` khớp.

Nguồn: `experiments/m4_export.json` (chỉ ID và số) và `experiments/m4_analysis.json`.

| | C | W12 | W12 / C |
|---|---:|---:|---:|
| gc | **91,14%** | 85,44% | Δ = −5,70 pp |
| grounded | 96,75% | 97,22% | |
| sai/không căn cứ, mọi câu (Wilson 95%) | 0 [0; 2,37%] | 0 [0; 2,37%] | |
| sai/không căn cứ, câu đã trả lời | 0 | 0 | |
| từ chối sai (Wilson 95%) | 0,63% [0,11; 3,50] | 4,43% [2,16; 8,86] | |
| abstention recall | 90,91% | 90,91% | |
| citation_rejected | 1,11% | 2,22% | |
| service_error | 0,56% (1/180) | 1,67% (3/180) | |
| prompt token/lượt | 6.418,2 | 2.230,6 | **0,348** |
| p50 | 10,05 s | 5,47 s | **0,545** |
| p95 | 17,44 s | 26,20 s | **+8,76 s** |

### Non‑inferiority (§8.1, δ = 0,08)

| Đại lượng | Giá trị |
|---|---|
| Δ gc | −5,70 pp |
| LB5 / UB95 (bootstrap cụm, 62 cụm) | −12,21 pp / +0,68 pp |
| CI hai phía 95% | [−13,53; +2,00] pp |
| Bootstrap theo câu (độ nhạy) | LB5 −11,39; UB95 0,00; CI [−12,66; +1,27] |
| Câu W12 thắng / thua | 4 / 10 |
| p_d trên held‑out | 0,177, tương ứng n cần ≈ 172 câu có đáp án (chưa tính design effect) |
| **Phân loại** | **inconclusive**: LB5 < −δ và UB95 > −δ |

### Tiêu chí

| Tiêu chí | Ngưỡng | Kết quả |
|---|---|---|
| NI | LB5 > −0,08 | **không đạt** (inconclusive) |
| AC3, mọi câu | ≤ C + 3 pp | đạt (0 so với 0) |
| AC3, câu đã trả lời | ≤ C + 3 pp | đạt |
| AC4, từ chối sai | ≤ C + 5 pp | đạt theo ước lượng điểm (4,43% ≤ 5,63%). Cận trên Wilson 8,86% vượt ngưỡng |
| AC5, usage | mọi lệnh gọi có usage hoặc `missing_reason` | đạt. 4 request lỗi đều có lý do, 0 lệnh gọi thiếu cả hai |
| **Thành công (§8.1)** | NI ∧ AC3 ∧ AC4 ∧ AC5 | **không** |
| AC2, mục tiêu kỹ thuật | token ≤ 50%; p50 ≤ 60%; p95 ≤ C + 1 s | token đạt, p50 đạt, **p95 không đạt** |

### Mô tả đuôi độ trễ (không phải phân tích lại, không chạy lại)

| Lượt | p50 | p90 | p95 | Số lượt > 30 s |
|---|---:|---:|---:|---:|
| C1 | 10,24 | 14,11 | 15,21 | 0 |
| C2 | 9,79 | 13,87 | 17,16 | 3 |
| W12‑1 | 5,58 | 18,42 | 32,49 | 6 |
| W12‑2 | 5,39 | 7,49 | 10,15 | 1 |

- Các lượt W12 chậm hơn 30 s chỉ có 1–2 request chat, đúng bằng số request trung vị của W12. Hai trong số đó là `service_error` sau khoảng 32 s.
- Đuôi tập trung ở lượt W12‑1. Dạng này giống phản hồi chậm hoặc timeout phía provider trong khung giờ đó hơn là W12 làm thêm việc. Dữ liệu không đủ để khẳng định nguyên nhân.
- Theo §13.5 không chạy lại.

## 5. Chi phí (ledger, `RESEARCH_BUDGET.json`)

| Giai đoạn | Token đã hạch toán | Ghi chú |
|---|---:|---|
| M0, M1 | 0 | |
| M2 (M2‑c và truy xuất mới) | 71.187 | |
| M3 (E2, E3, E5: 60 lô, 1.620 lượt, 10.897 request) | 6.285.307 | Gồm sinh 4.658.087 vào và 203.704 ra; embedding 85.010; judge 1.542.210 vào |
| M4 (360 lượt) | 1.934.032 | Dự toán 2.178.000 |
| **Tổng đã hạch toán** | **8.290.526** | 27,6% trần an toàn 30M; dự toán protocol 10,71M |
| Ngoài sổ (sự cố E5) | khoảng 29.072 vào, 2.233 ra, 914 embedding | Phần judge của các lượt này chưa xác minh |

**Chi tiết M4 theo ledger:**

| Kênh | C | W12 |
|---|---:|---:|
| Chat | 851 request, 1.155.268 vào, 30.122 ra | 366 request, 401.512 vào, 20.894 ra |
| Embedding | 730 request, 16.216 token | 539 request, 10.108 token |
| Judge | 332 request, 178.727 vào, 15.912 ra | 324 request, 172.201 vào, 15.398 ra |

Bảng giá chưa được điền vào ngân sách, nên báo cáo chỉ dùng đơn vị token.
