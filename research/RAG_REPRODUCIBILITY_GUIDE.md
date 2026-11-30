# RAG REPRODUCIBILITY GUIDE

Mọi lệnh chạy trong thư mục `code`, trên nhánh cục bộ `research/m0` (commit provenance) hoặc `main` (cùng nội dung code), Windows PowerShell, Python 3.12 với `.venv` (`uv sync --locked`).

Phần 1–4 **không gọi API**. Phần 5–6 tốn phí và chỉ chạy được khi đã gỡ BL‑1/BL‑2.

## 1. Kiểm tra môi trường và hồi quy

```powershell
$env:OPENAI_API_KEY=""; $env:DEEPSEEK_API_KEY=""
$env:RAG_RUNTIME="$env:TEMP\rag_test"; $env:RAG_DATABASE="$env:TEMP\rag_test\t.sqlite3"
.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q   # 191 passed, 190 subtests
.venv\Scripts\ruff.exe check . ; .venv\Scripts\ruff.exe format --check .
```

- `tests/conftest.py` chặn mọi kết nối ra ngoài.
- Golden của C: `tests/fixtures/c_golden.json` (sha256 `0896418…ac441`).

## 2. Mốc dữ liệu (đối chiếu hash)

| Đối tượng | sha256 (đầu) |
|---|---|
| `runtime/app.sqlite3` | `bad1e279` |
| Snapshot | `6916b5ee0f4f455e80e66145eae6f421` |
| `chunks.jsonl` | `672d8272` |
| `dense/index.faiss` | `645ef590` |
| Manifest đóng băng | `freeze-6ae00d2c83fda2f4` (bản ID/hash: `experiments/manifest.frozen.json`) |
| v3 nháp / v3‑test / v3 đã kiểm chứng | `d6d9d695` / `78ab8475` / `a61b20a3` (ngoài repo) |

```powershell
.venv\Scripts\python.exe benchmark.py verify-manifest --manifest ..\experiments\manifest.frozen.json --db ..\runtime\app.sqlite3 --entry dev=..\data\benchmark\v3_dev.json
```

## 3. Tái lập benchmark (Phase 1)

```powershell
$H="$HOME\RAG_HELDOUT"
.venv\Scripts\python.exe benchmark.py audit --dataset $H\test_v3_draft.json --old-dev ..\data\benchmark\test_independent.json --old-dev ..\data\benchmark\questions.json --old-dev ..\data\benchmark\rag_next_diagnostic.json --old-dev ..\data\benchmark\rag_next_dialogue.json --out $H\audit_again.json
.venv\Scripts\python.exe benchmark.py auto-review --dataset $H\test_v3_draft.json --audit $H\audit_again.json --out $H\v3_autovalidated_again.json
.venv\Scripts\python.exe benchmark.py split --reviewed $H\v3_autovalidated_again.json --old-dev (4 tập như trên) --strategy document_disjoint --seed 20261130 --dev-out $H\dev_again.json --test-out $H\test_again.json --report-out $H\split_again.json
```

Kết quả phải trùng: 156/156 accept; dev 66 / test 90. sha256 của v3‑dev và v3‑test phải trùng với manifest, vì phép chia là tất định.

## 4. Tái lập E1 (Phase 2, offline)

```powershell
.venv\Scripts\python.exe -B offline_analysis.py --out ..\experiments\e1_again.json
```

So sánh với `experiments/20261130_e1_offline_retrieval.json`. Mọi trường trừ `provenance` và thời gian phải trùng.

## 5. M2/M3 (cần ngân sách và D6)

**Gỡ blocker:** chủ dự án điền `approved.paid_api_tokens` và `provider_data_permission_D6=true` vào `research/RESEARCH_BUDGET.json`. Sau đó:

```powershell
.venv\Scripts\python.exe benchmark.py research-db --dest ..\runtime\research\dev.sqlite3
.venv\Scripts\python.exe research_runner.py plan M2c          # xem ước tính và gate
.venv\Scripts\python.exe research_runner.py run M2c           # pilot: thay đơn vị token bằng usage thật
.venv\Scripts\python.exe research_runner.py run E2 ; run E3 ; run E5
.venv\Scripts\python.exe research_runner.py run E7            # chỉ khi có K0 qua sàng lọc replay
.venv\Scripts\python.exe research_runner.py analyze > ..\experiments\m3_screening.json
.venv\Scripts\python.exe research_runner.py lock              # khoá ứng viên một lần -> experiments\candidate_lock.json
```

- Lô bị ngắt thì chạy lại cùng lệnh: các output đã có được bỏ qua.
- Runner tự dừng khi vượt 1,2 × ước tính hoặc khi `service_error` vượt 5%.
- Chỉ các thư mục E2/E3/E5/E7 vào sàng lọc; pilot M2c chỉ dùng để kiểm kế toán.
- Bootstrap: 10.000 lần lấy mẫu, seed 20261130 (§8.2).
- `lock` từ chối ghi đè. Nếu ứng viên được chọn là `C` (không ứng viên nào qua sàng lọc), `m4_allowed=false` và M4 không chạy (§13.2).

## 6. M4 held‑out (chủ dự án tự chạy, ngoài agent)

Chạy trong terminal của chủ dự án, không qua coding agent (§11.4).

```powershell
$H="$HOME\RAG_HELDOUT"
.venv\Scripts\python.exe benchmark.py research-db --dest $H\heldout.sqlite3 --role heldout
.venv\Scripts\python.exe research_runner.py m4-run --heldout-dir $H
.venv\Scripts\python.exe research_runner.py m4-export --heldout-dir $H --out ..\experiments\m4_export.json
.venv\Scripts\python.exe research_runner.py m4-analyze --export ..\experiments\m4_export.json > ..\experiments\m4_analysis.json
```

**`m4-run`:**
- dùng đúng tham số của dev: `hybrid`, `mode=retry`, embedding memo, `judge_evidence=cited`, chấm correctness, không lịch sử;
- chạy `C` và ứng viên đã khoá, mỗi policy 2 lượt, theo thứ tự đối trọng C1 → X1 → X2 → C2;
- đi qua Held‑out Guard với `freeze_id` trong `candidate_lock.json`;
- chỉ in số câu và số lỗi dịch vụ;
- nếu bị ngắt thì chạy lại lệnh, lượt đã xong được bỏ qua và không bao giờ chạy lại.

**`m4-export`:**
- chỉ giữ các trường trong allowlist: ID, trạng thái, verdict, correctness, độ trễ, token, cụm, số lệnh gọi thiếu usage;
- không chứa câu hỏi, câu trả lời hay lý do của judge;
- đây là file duy nhất đưa lại cho agent.

**`m4-analyze`:**
- bootstrap cụm cặp, phân loại NI/inferior/inconclusive với δ = 0,08;
- kiểm AC3, AC4, AC5; AC2 báo cáo riêng;
- kiểm `freeze_id`, `git_dirty` và hash code giữa các lượt.

Kết quả M4 được phân loại **exploratory, đã đăng ký trước** (DEC‑07); NI chỉ là NI theo judge tự động (Phụ lục A).
