# RAG FINAL ARCHITECTURE (trạng thái 01/12/2026)

**Policy cuối cùng của ứng dụng: C** (không đổi, DEC‑11). Ứng viên W12 qua sàng lọc dev, nhưng kết quả held‑out là inconclusive nên không thay C. Tài liệu mô tả kiến trúc đã cài và các policy nghiên cứu vẫn giữ trong code.

## 1. Thành phần

| Module | Vai trò |
|---|---|
| `ingestion.py` | PDF → vùng/trang → chunk (page‑text / slides‑2x2, OCR tùy chọn) có provenance |
| `storage.py` | SQLite: tài liệu, phiên bản, snapshot bất biến (CAS), `query_runs`, góp ý |
| `retrieval.py` | BM25 `vi-fold`, dense (`text-embedding-3-small`, FAISS `IndexFlatIP`), hybrid RRF k=60; kiểm integrity snapshot/index; ledger embedding; memo theo truy vấn |
| `rag.py` | Dựng context (ngân sách 4.000, cl100k), sinh JSON có citation `[E#]`, kiểm citation, repair, các mode cũ, **các policy nghiên cứu** |
| `telemetry.py`, `errors.py` | Ledger theo từng request (không chứa văn bản); `IntegrityError`, `HeldOutGuardError`, `BudgetExceeded` |
| `evaluate.py` | Judge grounded và correctness, artifact nghiên cứu, bootstrap cụm, NI, Held‑out Guard, `research_grade`, `replay_k0` |
| `benchmark.py` | Duyệt/kiểm chứng tự động, chia, manifest/đóng băng, DB nghiên cứu, tập N |
| `offline_analysis.py`, `research_runner.py` | E1 offline; chạy M2/M3 theo lô có gate ngân sách; sàng lọc đã đăng ký trước |
| `app.py` | Streamlit (chỉ 127.0.0.1); gọi `answer_question` mặc định, tức C |

## 2. Luồng truy vấn

```mermaid
flowchart TD
  Q[Câu hỏi + môn + lịch sử] --> RW{Có lịch sử?}
  RW -->|có| R1[rewrite 1 lần]
  RW -->|không| P
  R1 --> P[Pool hybrid k=20]
  P --> POL{Policy}
  POL -->|C| C1[expand 2 truy vấn → RRF → select ≤5 → coverage ≤2 vòng]
  POL -->|L| L1[expand → RRF → select ≤5]
  POL -->|W12| W1[expand → RRF → top‑12]
  POL -->|F / F_v3| F1[pool top‑5]
  POL -->|K0_L / K0_W| K1[fast = F_v3]
  K1 -->|answered + coverage=full + citation hợp lệ| OUT
  K1 -->|partial / none / invalid / rejected / insufficient| D[deep = đúng code của L hoặc W12 trên cùng pool]
  C1 & L1 & W1 & F1 --> PG[Nhánh trang N chung]
  D --> PG
  PG --> G[Sinh v2 hoặc v3-fast, temperature 0, tối đa 1 repair cho cả truy vấn]
  G --> OUT[answered / insufficient_evidence / citation_rejected / service_error / budget_stop / no_evidence]
```

**Bất biến an toàn:**
- Văn bản bị từ chối vì citation không bao giờ được hiển thị hay lưu.
- `IntegrityError` luôn dừng run (fail closed).
- `budget_stop` không bao giờ được trình bày như "thiếu bằng chứng".
- Chat ≤ 6 và repair ≤ 1 được kiểm **trước** mỗi request ở các policy mới.

## 3. Hạ tầng nghiên cứu

```mermaid
flowchart LR
  V3[v3 nháp] --> AU[audit v1.1] --> AR[auto-review] --> SP[split A]
  SP --> DEV[v3_dev, repo] & TEST[v3_test, %USERPROFILE%/RAG_HELDOUT]
  DEV & TEST --> MF[manifest → freeze]
  MF --> PF[preflight / Held-out Guard]
  PF --> RUN[research_runner: gate ngân sách + D6] --> RPT[experiments/m3/*]
  RPT --> AN[analyze: gc, guardrail, bootstrap cụm, replay K0, luật chọn]
```

Mọi số liệu chi phí lấy từ ledger (kênh `online`); judge nằm ở kênh `eval` riêng. Mọi lượt nghiên cứu ghi provenance: hash code, hash prompt, `policy_version m0-1`, snapshot và `freeze_id`.

## 4. Lựa chọn cuối

| Bước | Kết quả |
|---|---|
| Sàng lọc dev (§7) | L và W12 qua; K0_L/K0_W không qua (độ nhạy tín hiệu `coverage` 0,381 < 0,8). Chọn W12 vì rẻ nhất |
| Held‑out M4 (§8) | W12 so với C: Δ gc = −5,7 pp [LB5 −12,2; UB95 +0,7], 62 cụm. **Inconclusive**. AC3, AC4, AC5 đạt. AC2 đạt về token (35%) và p50 (54%), không đạt p95 (+8,8 s) |
| Quyết định | **Giữ C làm mặc định** (DEC‑11). Các policy L, W12, F, F_v3, K0 vẫn có trong `rag.py` cho nghiên cứu và không được UI gọi |

**Nếu sau này muốn có chế độ tiết kiệm:**
- W12 là ứng viên đã đo: tiết kiệm khoảng 65% token và khoảng 45% p50; không tăng câu trả lời sai; từ chối nhiều hơn.
- Bật W12 cần một held‑out mới đủ cỡ (khoảng 180 câu có đáp án hoặc hơn) và judge đã hiệu chuẩn với người.

Số liệu: `RAG_EXPERIMENT_RESULTS.md`. Kết luận: `RAG_FINAL_RESEARCH_REPORT.md`.
