# M0 IMPLEMENTATION REPORT — Hạ tầng đo, đóng băng C và policy nghiên cứu

**Người thực hiện:** Claude Code (Claude Opus 5.5), theo uỷ quyền OD‑1…OD‑5.

**Tài liệu căn cứ:** `RAG_MASTER_RESEARCH_PLAN.md`, `RAG_M0_READINESS.md` (M‑1…M‑10, §10) và các yêu cầu A–H trong prompt uỷ quyền.

**Phạm vi:** M0.0–M0.3. Không chạy E1 phần có API, E2–E7 hay M4; không chọn policy thắng; không đổi policy mặc định của UI.

**Nhãn bằng chứng:** commit ID, `file:hàm`, tên test và output lệnh đã chạy.

---

## 1. Executive Summary

**Kết luận: PASS.** Cả 9 tiêu chí AC‑M0 và 6 tiêu chí bổ sung đều đạt (bảng §12).

M0 hoàn thành trên nhánh cục bộ `research/m0` với 5 commit. Không push, không merge.

- **C được đóng băng bằng golden.** Golden có 18 kịch bản, sinh từ code gốc tại `5b0aa74`. Sau M0.2 và M0.3 nó vẫn khớp từng byte trên đường mặc định. `policy="C"` và hai cấu hình instrumented cũng khớp golden trên mọi trường gốc.
- **Test:** từ **77 test + 48 subtest** (baseline) lên **147 test + 183 subtest**, tất cả pass offline.
  - Test cũ pass mà **không sửa dòng nào** trong ba file test cũ.
  - Có thêm network guard chặn mọi kết nối ra ngoài và mọi tra DNS; loopback vẫn dùng được.
- **Repository:** `app.py`, `storage.py`, `config.py`, `ingestion.py`, dependency, dataset, DB và snapshot đều không đổi. 11 hash trước và sau trùng nhau.
- **Đã triển khai:**
  - ledger usage theo từng request, kể cả lỗi và parse lỗi; cached token; usage của embedding, judge và rerank;
  - rank thô trước RRF; báo cáo chunk bị bỏ khỏi context; artifact answer/citation;
  - `IntegrityError`; held‑out guard fail‑closed; paired cluster bootstrap; phân loại NI;
  - 7 policy (C, L, W12, F, F_v3, K0_L, K0_W); schema `grounded-json-v3-fast`; `QueryBudget`; embedding memo theo từng truy vấn;
  - `replay_k0`, dùng **chung** luật quyết định với runtime.
- **Không có lệnh gọi API trả phí nào.** Không push lên remote.

PASS chỉ có nghĩa là M0 đạt gate. **Chưa được chạy thí nghiệm trả phí:** vẫn còn các blocker M1 ở §16 (B1 phần dữ liệu, B2–B5).

---

## 2. Repository Before/After

| Hạng mục | Trước (M0.0) | Sau |
|---|---|---|
| HEAD / nhánh | `5b0aa74` / `review-fixes` (đi trước `main` 9 commit) | `503b7f9` / `research/m0`, tạo từ `5b0aa74`. `review-fixes` không đổi |
| Thay đổi chưa commit | 7 tài liệu kế hoạch untracked, `output/` | Đã commit 7 tài liệu (OD‑5). `output/` không đụng tới |
| Test offline | 77 passed, 48 subtests | 147 passed, 183 subtests |
| `ruff check` / `ruff format --check` | Sạch / 12 file đã format | Sạch / 19 file đã format |
| Module | 7 module ứng dụng | Thêm 2 module trung lập: `errors.py`, `telemetry.py` |
| Remote | — | Không push. `research/m0` chỉ có ở máy |

**Lệnh test** (dùng ở mọi lần chạy):
`OPENAI_API_KEY= DEEPSEEK_API_KEY= RAG_RUNTIME=<scratch> RAG_DATABASE=<scratch>/t.sqlite3 .venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q`

---

## 3. Commit History

| Commit | Gói | Nội dung | Kiểm tra trước khi commit |
|---|---|---|---|
| `35f40e3` | M0.1 | `tests/conftest.py` (network guard), `tests/m0_support.py` (fake client, corpus tổng hợp), `tests/test_m0_characterization.py`, `tests/fixtures/c_golden.json` | Production code giống `5b0aa74` (`git diff --quiet` trên 7 module); golden sinh 4 lần cùng sha256 `0896418…ac441`; suite 80 + 84 |
| `bee42bb` | M0.2 | `errors.py`, `telemetry.py`; `rag.py`, `retrieval.py`, `evaluate.py` (đo lường, artifact, guard, thống kê); `tests/test_m0_measurement.py` | Golden không đổi; 114 + 105; ruff sạch |
| `8d245b8` | M0.3 | Policy registry, schema v3, budget, K0, replay, CLI `--policy`; `tests/test_m0_policies.py`; `ruff format` chỉ trên file của M0 | Golden không đổi; 147 + 163; ruff check/format sạch |
| `246d34a` | OD‑5 | 7 tài liệu kế hoạch | Quét secret/PII/đường dẫn (§13) |
| `503b7f9` | M0.3 (test) | Thêm ca replay cho câu "trang N" và cho lượt chạy độc lập tắt memo | 147 + 183; golden không đổi |

`git log -- code/tests/fixtures/c_golden.json` chỉ có **một** commit (`35f40e3`): golden chưa bao giờ bị sửa để hợp thức hóa thay đổi.

---

## 4. Implemented Features

| Yêu cầu | Đã làm | Nơi triển khai |
|---|---|---|
| **M0.1** đóng băng C | CH1–CH8: 18 kịch bản (C cơ bản, history, coverage lặp, stalled→BM25, trang N, pool rỗng, repair đạt/hỏng, insufficient, timeout, JSON lỗi, baseline retrieve/generate, retry‑nofocus, neighbors, closed_book, long_context, verified). CH9 nằm trong test M0.3 và dùng lại golden | `tests/m0_support.py:SCENARIOS`, `tests/test_m0_characterization.py` |
| Fake ở cấp client | Thay `client.chat.completions.create` và `client.embeddings.create`; `request_json`/`embed_texts` chạy code thật | `m0_support.FakeClient` |
| Golden an toàn | Corpus tổng hợp (ASCII), không học liệu thật, không câu held‑out, không key. Có test kiểm `sk-`, `OPENAI_API_KEY`, đường dẫn máy | `test_golden_holds_no_secret_or_local_path` |
| **M0.2** ledger | Mỗi HTTP request là một sự kiện: `ok`, `http_error`, `timeout` hoặc `parse_error`. Usage chuẩn hóa `{input, cached_input, output, total}` kèm `usage_raw`. `missing_reason` là `no_response` hoặc `provider_omitted`. Các kênh `online`/`eval`/`offline` tách riêng. Không có văn bản | `telemetry.py`; móc vào `rag.request_json`, `retrieval.embed_texts`, `retrieval.rerank`, `evaluate.judge_answer`/`judge_correctness` |
| Rank trước RRF | `bm25`/`dense` (rank và điểm thô, top 20) cùng thứ tự sau fusion, ghi theo stage | `telemetry.record_retrieval`, gọi trong `retrieval.retrieve` |
| Context‑drop | Lý do `budget`, `missing_source`, `duplicate_text`, `neighbor_overlap`, kèm trang | `rag.build_context(report=None)`, `telemetry.record_context` |
| Artifact | answer, citations (`evidence_id`, `chunk_id`, `page`, `version`), context IDs, dropped, retrievals, drafts, calls, `judge_calls`, `judge_totals`, repetition, `protocol_role`, độ phủ gold của context | `evaluate.research_entry`, `grade_answers(instrument=True)` |
| Provenance | Giữ `code_sha256` (6 module gốc); thêm `support_code_sha256`, `prompt_sha256` (8 prompt) và `policy_version` | `evaluate.code_provenance` |
| `IntegrityError` | Kiểm snapshot, chunk, index và phiên bản nguồn. Lớp này kế thừa `ValueError` nên các handler cũ giữ nguyên hành vi | `errors.py`; `retrieval.snapshot_chunks`, `retrieve`, `dense_search`; `rag.build_context` |
| Held‑out guard | §8 | `evaluate.research_guard`, `research_grade`, `load_manifest` |
| Thống kê | `paired_cluster_bootstrap` (cụm, tầng, theo trọng số câu, LB5/UB95, CI 2 phía, bản theo câu để kiểm độ nhạy); `classify_noninferiority`; `per_question_means` | `evaluate.py` |
| **M0.3** policy | 7 policy (§6). Pool dùng chung; deep của K0 chạy đúng code của L/W12; repair dùng chung; fast được hạ cấp (degraded) theo OD‑4; memo theo truy vấn; `replay_k0` | `rag.py` (cuối file), `evaluate.replay_k0` |
| Không làm | K1, cache RAM/đĩa, tái dùng vector corpus, manifest thật, đổi UI | Theo prompt và OD‑2 |

---

## 5. File-Level Changes

`git diff --numstat 5b0aa74..HEAD -- code`:

| File | +/− | Thay đổi |
|---|---|---|
| `errors.py` (mới) | +22 | `IntegrityError(ValueError)`, `HeldOutGuardError(PermissionError)`, `BudgetExceeded(RuntimeError)`. Không import gì từ ứng dụng |
| `telemetry.py` (mới) | +303 | `Ledger`, `recording`, `stage`, `phase`, `record_call`, `record_retrieval`, `record_context`, `normalize_usage`, `totals`, `before_request`, `count_requests` |
| `rag.py` | +844 / −67 | Wrapper `answer_question` (keyword `instrument`, `embedding_memo`, `policy`); `_answer_question` (thân cũ, thêm `before_save` và `reraise_integrity`); `build_context(report)`; ledger trong `request_json`; nhãn stage; `generate_answer(schema)`; `validate_coverage`; `focused_retrieve(pool, strategy)`; `retry_context(coverage_check)`; `QueryBudget`, `k0_escalation`, `k0_resolution`, `run_policy`, `_answer_policy`, `_branch`, `_run_k0`, `_generate_with_repair`. Phần lớn số dòng xóa là do thụt lề lại khi bọc lệnh gọi trong `with telemetry.stage(...)` |
| `retrieval.py` | +64 / −7 | Ledger cho embedding và rerank; memo; `IntegrityError`; `record_retrieval` |
| `evaluate.py` | +778 / −31 | Ledger cho judge; `judge_evidence`; `grade_answers(instrument, embedding_memo, repetition, protocol_role, judge_evidence, policy)`; `research_entry`; thống kê; guard; `research_grade`; `replay_k0`; nhóm CLI "research mode"; legacy CLI chặn v3 draft |
| `tests/conftest.py` (mới) | +61 | Network guard autouse |
| `tests/m0_support.py` (mới) | +516 | Corpus tổng hợp tất định, fake client, recorder, chuẩn hóa, kịch bản CH |
| `tests/test_m0_characterization.py` | +61 | 3 test, 36 subtest |
| `tests/test_m0_measurement.py` | +694 | 34 test, 21 subtest |
| `tests/test_m0_policies.py` | +672 | 33 test, 78 subtest |
| `tests/fixtures/c_golden.json` | +4353 | Golden |

**Không đổi** (`git diff --name-only 5b0aa74..HEAD` trả về 0 file):
- `app.py`, `storage.py`, `config.py`, `ingestion.py`;
- `pyproject.toml`, `uv.lock`, `requirements.txt`;
- `data/`, `runtime/`;
- `tests/test_application.py`, `test_pipeline.py`, `test_storage.py`.

### Interface (đều là keyword thêm ở cuối, mặc định giữ hành vi cũ)

- `rag.answer_question(..., *, instrument=False, embedding_memo=False, policy=None)`.
  - `app.py:563-573` truyền 6 tham số đầu theo vị trí nên không bị ảnh hưởng.
  - `embedding_memo` mà không có `instrument` → `ValueError`.
- `rag.build_context(rows, budget, report=None)`: vẫn trả bộ 3.
- `rag.generate_answer(..., schema=SCHEMA_V2)`: với v2 trả **đúng** 5 khóa cũ (test kiểm).
- `rag.focused_retrieve(..., pool=None, strategy="select")`; `rag.retry_context(..., coverage_check=True)`.
- `evaluate.judge_answer(..., evidence_scope="all")`; `evaluate.grade_answers(..., *, instrument, embedding_memo, repetition, protocol_role, judge_evidence, policy)`.
- `evaluate.research_guard(...)`, `research_grade(...)`, `replay_k0(...)`, `replay_meta(report)`, `paired_cluster_bootstrap(...)`, `classify_noninferiority(...)`.
- `request_json(settings, messages, max_tokens, client=None, deterministic=False)` **giữ nguyên chữ ký**: test cũ patch hàm này theo đúng chữ ký đó, và stage được truyền qua `ContextVar`.

---

## 6. Policy Registry

`rag.POLICIES`, `POLICY_VERSION = "m0-1"`:

| Policy | Pool | Lấy đoạn | Coverage LLM | Prompt sinh | Leo thang | Chat tối đa |
|---|---|---|---|---|---|---|
| **C** | Đường tham chiếu (`_answer_question`) | expand → RRF → select → top‑5 | Có (≤ 2) | v2 | — | 7 theo lý thuyết; budget chỉ ghi nhận |
| **L** | `retrieve(k=20)`, dùng chung | expand → RRF → select → top‑5 | **Không** (`retrieval_stop=coverage_disabled`) | v2 | — | 5 |
| **W12** | như trên | expand → RRF → top‑12, không select | Không | v2 | — | 4 |
| **F** | như trên | `pool[:5]` | Không | v2 | — | 3 |
| **F_v3** | như trên | `pool[:5]` | Không | **v3‑fast** | — | 3 |
| **K0_L** | như trên | fast = F_v3 | Không | v3 (fast), v2 (deep) | deep = code của **L** trên cùng pool | 6 |
| **K0_W** | như trên | fast = F_v3 | Không | v3, v2 | deep = code của **W12** trên cùng pool | 5 |

### Nhánh "trang N"

Mọi policy dùng chung `retry_context` (M‑3), nên L có đúng thứ tự khối trang như C. Test P2 chứng minh L tạo ra cùng các lệnh `retrieve` (kể cả `page=7`) và cùng context như golden CH5.

### `C_original` và `C_ref` (yêu cầu C)

- **`C_original`**: `answer_question(...)` với tham số mặc định. Kết quả giống `5b0aa74` từng byte (golden CH1–CH8). Không thêm khóa nào vào kết quả, không lưu ledger.
- **`C_ref`**: `policy="C"`, chạy đúng code tham chiếu nhưng có đo lường. Khác biệt:
  - kết quả có thêm khóa (`calls`, `ledger_totals`, `cap_flags`…);
  - config ghi `policy`, `policy_version`, `embedding_memo`, `ledger_version`;
  - `IntegrityError` được **ném lại** thay vì thành `service_error`, để run nghiên cứu dừng hẳn (fail closed).
- **`C_ref` khi bật memo:** chỉ khác `C_original` ở **một embedding request** cho câu "trang N", vì truy vấn trang chính là truy vấn pool. Test P22 kiểm điều này: 3 so với 4 request, câu trả lời và context giống hệt trên fake tất định.
- Vì vậy số embedding request và độ trễ của `C_original` và `C_ref`+memo **không được đánh đồng**. Config của từng run ghi rõ `embedding_memo`.

### Luật K0

Dùng chung cho runtime và replay: `rag.k0_escalation`, `rag.k0_resolution`.

- **Chấp nhận fast** khi `answered`, `coverage_state=valid` và `coverage=full`.
- **Lý do leo thang:** `insufficient_fast`, `citation_rejected_fast`, `coverage_invalid`, `coverage_partial`, `coverage_none`.
- **Kết quả deep:** `answered`, `insufficient`, `citation_rejected`, `no_evidence`, `service_error`, `budget_stop`.
- **Kết quả cuối:**
  - deep `answered` → dùng deep;
  - deep khác `answered` mà fast là partial hợp lệ → `fast_degraded` với `degraded=true` (OD‑4);
  - nếu không → refusal hoặc citation_rejected của deep; hoặc `service_error`/`budget_stop` mà không có văn bản.
- **`IntegrityError` luôn được ném lại**, không bao giờ hạ cấp (yêu cầu F).
- Pool rỗng và không có trang → `no_evidence` với 0 chat bổ sung (P3, P20).

### Schema `grounded-json-v3-fast`

- `SYSTEM_PROMPT_V3_FAST` khác v2 **đúng một dòng**: dòng hợp đồng JSON. Có assert khi import, và test đếm số dòng khác nhau.
- `validate_coverage` cài bảng 16 tổ hợp (P7). Coverage không hợp lệ thì **không ném lỗi**: ghi `coverage_state=invalid:<lý do>` và để K0 leo thang.
- Status/answer sai kiểu vẫn là `ValueError`, tức `service_error`, như v2.

---

## 7. Telemetry and Cost Accounting

### Nguyên tắc ledger

- Chỉ hoạt động trong `telemetry.recording(...)`. Ngoài đó, mọi hook là no‑op, nên đường của ứng dụng không đổi.
- Sự kiện không chứa câu hỏi, prompt, học liệu hay credential. T7 duyệt toàn bộ `calls`, `retrievals`, `contexts`, `dropped` để kiểm điều này.

### Các trường của sự kiện

`call_id, request_id, seq, channel, phase, stage, kind, provider, model_requested, model_returned, policy, policy_version, prompt_version, repair, status, usage, usage_raw, missing_reason, provider_request, n_texts, error_type, latency_ms`.

- Memo hit ghi thành sự kiện `kind=embedding_memo_hit` với `provider_request=false`, nên không bị tính là request.

### Phân biệt các đơn vị (yêu cầu H)

`telemetry.totals` đếm riêng:
- chat HTTP request; embedding HTTP request; số văn bản embedding (`embedding_texts`); memo hit;
- `chat_cached_input_tokens` (là **tập con** của `chat_input_tokens`, không cộng hai lần);
- judge và rerank;
- request lỗi; `usage_missing` (usage không có được đếm riêng, **không** coi là 0).

### Bằng chứng

| Test | Nội dung |
|---|---|
| T1 | Số sự kiện chat/embedding bằng số lần fake client bị gọi; mọi sự kiện có usage hoặc `missing_reason`; `cached_input ≤ input`; `pipeline_usage` cũ không đổi và vẫn bỏ qua cached token |
| T2 | Timeout: `missing_reason=no_response`, thông điệp lỗi giống cũ |
| T3 | Parse lỗi: **vẫn giữ usage** |
| T4 | Provider không trả usage: `provider_omitted` |
| T5 | Embedding theo batch 16 + 4, `n_texts` đúng |
| T6 | Judge có ledger `eval` riêng; judge lỗi vẫn có sự kiện; `ledger_totals.judge_requests=0` (không tính vào chi phí online) |

### Ngân sách

- `QueryBudget` chặn chat ≤ 6 **trước** mỗi request qua `telemetry.before_request` trong `request_json`. Test `test_chat_cap_is_enforced_before_the_request_is_sent`: request thứ hai không đến fake client.
- Repair ≤ 1 cho cả truy vấn được trừ trước khi gửi (`take_repair`). P14 và P15 kiểm `repairs_used == 1`, và lần repair của deep không bao giờ được gửi.
- Trần embedding (4) và trần 9.000 prompt token **chỉ ghi nhận** (`cap_flags`, P19), theo M‑2.
- C dùng budget chỉ ghi nhận, nên hành vi không đổi.
- `budget_stop` là trạng thái riêng với câu trả lời riêng, không bao giờ là `REFUSAL` (test `test_deep_budget_stop_is_not_reported_as_missing_evidence`).

---

## 8. Held-out Guard

Gồm `evaluate.research_guard` và `research_grade`.

**Thứ tự kiểm.** Tất cả chạy **trước** khi mở `Storage`, tạo DB, ghi output hay gọi API:
1. Manifest hợp lệ: `schema=1`, `freeze_id`, `snapshot_id`; `sha256` 64 hex và không trùng; `role ∈ {dev, heldout, external_n}`; `question_ids` không rỗng và không trùng; `question_sha256` tùy chọn.
2. sha256 dataset có trong manifest; vai trò yêu cầu khớp vai trò trong manifest. **Không dựa vào nhãn `split` hay `independent`** (G3: file có `split=test` được chạy với vai trò `dev` vì manifest nói vậy).
3. Mọi question ID của split phải được manifest cho phép.
4. `snapshot_id` của dataset (nếu có) và snapshot đang hoạt động (đọc DB ở chế độ `mode=ro`) phải khớp manifest.
5. Dataset `dev` không được chứa câu có hash nằm trong tập bảo vệ (G5).
6. DB phải tồn tại sẵn (chạy nghiên cứu không tạo DB mới); output phải chưa tồn tại.
7. Với `heldout`/`external_n`:
   - `freeze_id` phải khớp;
   - không rerank;
   - dataset, DB và output phải **resolve ra ngoài repository** sau `realpath`: đi qua symlink và Windows junction, chuẩn hóa `..` (G2; test junction đã chạy thật, không bị skip).

**Kết quả test:**
- G7: khi bị từ chối, không có file output, không có DB mới, fake client không bị gọi lần nào.
- G8: run `dev` được cho phép ghi đúng một báo cáo instrumented.

**Legacy và research:**
- `evaluate.py --research --manifest … --role … [--freeze-id …] [--policy …]` đi qua guard. Lỗi guard → `parser.error`.
- Legacy CLI (không có `--research`) **không có** guard đầy đủ. Nó chỉ từ chối dataset có sha256 trùng `data/benchmark/test_v3_draft.json` (đọc hash, không đọc nội dung); test patch hash nên không mở file v3.
- Thư viện `grade_answers` không có guard. Hãy dùng `research_grade`.

**Giới hạn:** đây là guard theo protocol chống rò rỉ do sơ ý, **không phải sandbox bảo mật**. Người có quyền ghi vào repo vẫn có thể tránh nó.

---

## 9. Replay Validation

`evaluate.replay_k0(fast_entry, deep_entry, fast_meta, deep_meta, policy, embedding_memo=True)`.

### Kiểm tương thích

Thiếu trường, hoặc bất kỳ điều kiện nào dưới đây không thỏa → `replayable=false` kèm danh sách lý do, không đoán:
- policy fast là F_v3, deep là L/W12 tương ứng;
- cùng `question_id`, cùng `repetition` (khác `None`), cùng `effective_query_sha256`;
- cùng `snapshot_id`, `dataset_sha256`, `generation_model`, `policy_version`.

Pool lệch được ghi lại (`pool_match`, `pool_overlap`), không làm hỏng replay.

### Cách tính chi phí online

Tính:
- toàn bộ request của fast.

Thêm phần của deep, trừ đi:
- rewrite và embedding pool (dùng chung);
- embedding truy vấn trang (được tính là memo hit, vì truy vấn trang chính là truy vấn pool);
- repair của deep nếu repair đã dùng ở fast. Khi đó bản nháp đầu của deep đứng nguyên là `citation_rejected`.

Không tính:
- judge (ledger `eval` riêng);
- độ trễ (`latency_ms=None`, kèm ghi chú).

### Kết quả kiểm chứng

R1 so replay với một lần chạy K0 thật trên cùng fake.

| Phạm vi | Số ca |
|---|---|
| Kịch bản | 8: accept, partial→deep đạt, partial→deep insufficient, insufficient cả hai, repair đã dùng→deep bị từ chối, coverage không hợp lệ, **trang N + partial**, **trang N + accept** |
| Policy | 2: K0_L, K0_W |
| Memo ở lượt chạy độc lập | 2 chế độ: bật, tắt |
| **Tổng** | **32 subtest** |

So khớp 100% ở:
- `status`, `final_source`, `deep_outcome`, `degraded`, `escalation_reason`, `verdict`, `correctness`;
- 8 chỉ số chi phí: `chat_requests`, `chat_input_tokens`, `chat_output_tokens`, `embedding_requests`, `embedding_texts`, `embedding_tokens`, `embedding_memo_hits`, `judge_requests`.

R2 kiểm các trường hợp không replay được: thiếu `calls`, sai lượt, sai snapshot, sai policy deep, sai effective query.

**Giới hạn:** khớp 100% ở đây là trên fake tất định. Với model thật, pool của hai lần chạy có thể lệch do embedding không tất định; E7 phải đo điều đó.

---

## 10. Characterization and Regression Results

| Kiểm | Kết quả |
|---|---|
| Golden sinh tại `5b0aa74` (production chưa đổi, `git diff --quiet`) | 18 kịch bản; sha256 `089641826ae8a2664ca5535667535e6a63acc496dc411f600d7757c9050ac441`, ổn định qua 4 lần sinh/chạy |
| Golden sau M0.2 / M0.3 | Không đổi (`git log` chỉ có `35f40e3`; sha256 như trên) |
| Đường mặc định | `test_default_path_matches_golden` pass; không thêm khóa nghiên cứu (`test_default_path_adds_no_research_keys`) |
| Đường instrumented (memo tắt) | Trùng golden trên mọi trường gốc ở cả 18 kịch bản |
| `policy="C"` (CH9) | Trùng golden ở các kịch bản C (CH1–CH7e) |
| Bộ khối policy cấu hình như C (`_answer_policy`) | Trùng golden ở CH1–CH7e. Điều này cho thấy L chỉ khác C đúng ở một thành phần (ablation sạch) |
| Test cũ | `test_application` 56 + 38, `test_pipeline` 16 + 10, `test_storage` 5 → **77 + 48**, không sửa file |
| Network guard | Test cũ vẫn pass khi guard bật (gồm test server PDF trên 127.0.0.1 và AppTest) |
| Ruff | `ruff check` sạch; `ruff format --check`: 19 file đã format |

**Các lần sinh lại golden trong M0.1, trước khi commit.** Golden được sinh lại hai lần, cả hai khi production code **chưa đổi**:
1. CH4 ban đầu không rơi vào nhánh stalled → BM25, nên đổi sang môn "b" chỉ có 3 chunk.
2. Fixture không tất định: `document_id` là `uuid4`, PDF có `/ID` ngẫu nhiên, nên tie‑break theo `chunk_id` thay đổi giữa các lần chạy. Đã sửa chỉ trong fixture: patch `uuid.uuid4` khi dựng corpus và lưu PDF với `no_new_id=True`.

**Một xung đột với test cũ.** `test_reports_record_code_provenance` khóa đúng 6 module trong `code_sha256`. Tôi giữ nguyên khóa đó và thêm `support_code_sha256` thay vì sửa test.

---

## 11. Mock Test Results

| Nhóm | Test (subtest) | Ca | Kết quả |
|---|---|---|---|
| Characterization | 3 (36) | Golden 18 kịch bản; script dùng đúng như thiết kế; golden không chứa secret | PASS |
| Đo lường | 34 (21) | Trùng golden khi instrument; T1–T10; tamper snapshot; memo; judge/artifact; judge chỉ đọc đoạn được trích; S1–S5 + tầng; G1–G8 + legacy CLI; network guard; không import vòng | PASS |
| Policy | 33 (78) | CH9; tương đương khi lắp ráp; P1–P22; schema; chặn chat trước request; budget_stop; integrity fail‑closed; K0_W; R1 (32 subtest); R2 | PASS |
| **Tổng mới** | **70 (135)** | | **PASS** |
| **Toàn suite** | **147 (183)** | `147 passed, 183 subtests passed in 28.77s` | **PASS** |

Đối chiếu với kế hoạch test ở `RAG_M0_READINESS.md` §7:
- Có đủ T1–T10, P1–P22, R1–R2, S1–S5, G1–G4, cộng G5–G8.
- Hai ca gộp: P17 và P19 dùng chung kịch bản worst‑case (rewrite + fast + repair + expand + select + deep = **6 chat**).
- P8 (confident‑wrong) pass theo đúng nghĩa: bản nháp sai nhưng có citation hợp lệ và `coverage=full` **được chấp nhận**. Docstring của test ghi rõ đây là giới hạn đã biết.

Các phát hiện trong lúc làm, đều đã sửa trước khi commit:
- **Lỗi code (`rag.py`, M0.3).** Script chỉnh sửa đã ghi ký tự backspace thay cho `\b` vào regex trang của policy. Đã sửa; grep toàn bộ code không còn ký tự điều khiển.
- **Lỗi test G6.** Ba manifest ghi đè cùng một file.
- **Lỗi test CH9.** Ban đầu lẫn CH8c (`focused_retrieval=False`) vào nhóm kịch bản C.

---

## 12. Acceptance Criteria Matrix

| Mã | Tiêu chí | Kết quả | Bằng chứng |
|---|---|---|---|
| AC‑M0‑1 | Test cũ pass, không sửa file test cũ | **PASS** | 77 + 48; `git diff --name-only` = 0 trên 3 file |
| AC‑M0‑2 | Golden sinh tại 5b0aa74, không đổi sau M0.2/M0.3 | **PASS** | §10; sha256 và `git log` của fixture |
| AC‑M0‑3 | T/P/R/S/G pass, mạng bị chặn, key rỗng | **PASS** | §11 |
| AC‑M0‑4 | Số lần gọi fake = số sự kiện; 100% có usage hoặc `missing_reason` | **PASS** (trên mock) | T1, T2–T6 |
| AC‑M0‑5 | Các trường gốc của C không đổi; chỉ thêm khóa | **PASS** | Golden và test instrumented; `default_path_adds_no_research_keys` |
| AC‑M0‑6 | `replay_k0` khớp chạy thật 100% trên mock | **PASS** | R1: 32/32 |
| AC‑M0‑7 | app/storage/config/data/runtime không đổi; hash bằng nhau; ruff sạch | **PASS** | §2, §5, §13 |
| AC‑M0‑8 | Không có lệnh gọi trả phí | **PASS** | §17 |
| AC‑M0‑9 | Có implementation report | **PASS** | Tài liệu này |
| Bổ sung 1 | Guard từ chối trước khi tạo artifact hoặc gọi API | **PASS** | G7 |
| Bổ sung 2 | Phân biệt `C_original` và `C_ref` | **PASS** | §6; P22; config `policy`/`embedding_memo` |
| Bổ sung 3 | Không import vòng | **PASS** | `test_no_circular_import_retrieval_does_not_load_rag` (subprocess: import `retrieval` không kéo theo `rag`) |
| Bổ sung 4 | Replay tính đúng memo và truy xuất trang | **PASS** | R1 các ca `page_*`, bật và tắt memo |
| Bổ sung 5 | Network guard không gây regression | **PASS** | Test cũ pass khi guard bật; loopback dùng được |
| Bổ sung 6 | Golden không bị sửa để hợp thức hóa regression | **PASS** | §10 |

---

## 13. Database and Snapshot Integrity

Hash ghi ở M0.0 và lại sau M0.3. **11/11 trùng nhau** (`diff` rỗng):

| Đối tượng | sha256 (trước = sau) |
|---|---|
| `runtime/app.sqlite3` | `bad1e279…bce7f0` |
| Snapshot đang hoạt động | `6916b5ee0f4f455e80e66145eae6f421` (không đổi) |
| `chunks.jsonl` / `manifest.json` | `672d8272…2cae` / `0fdcc0a7…1d69` |
| `dense/index.faiss` / `dense/metadata.json` | `645ef590…0990` / `7dd8df6d…eb97` |
| `questions.json`, `rag_next_diagnostic.json`, `rag_next_dialogue.json`, `test_independent.json`, `test_v3_draft.json` | `797b1b4a…`, `10b69e2b…`, `e6fc1729…`, `f2050470…`, `d6d9d695…` (không đổi) |

Cách bảo vệ:
- Mọi test dùng thư mục tạm; `RAG_RUNTIME`/`RAG_DATABASE` trỏ vào scratchpad.
- Các phép đọc DB dùng `mode=ro`.
- Hash của `test_v3_draft.json` được tính trên bytes; **không đọc nội dung câu hỏi**.

OD‑5:
- Đã quét 7 tài liệu kế hoạch tìm `sk-`, API key, password, email, tên người và đường dẫn tuyệt đối.
- Chỉ phát hiện 2 đường dẫn scratchpad tuyệt đối trong `RAG_M0_READINESS.md`; đã thay bằng `<scratchpad>`.
- Không có secret, email hay credential.
- Không commit DB, dataset, artifact hay `output/`.

---

## 14. Deviations from Master Plan

| # | Lệch | Lý do và bằng chứng |
|---|---|---|
| D1 | Khóa nghiên cứu **chỉ được thêm khi `instrument=True` hoặc có `policy`**. Đường mặc định (app) không có ledger | Giữ `C_original` giống từng byte; app không cần ledger |
| D2 | `code_sha256` giữ 6 module; thêm `support_code_sha256` | Tránh sửa test cũ (§10) |
| D3 | Thêm trạng thái `budget_stop` và kết quả deep `no_evidence` | Yêu cầu F/H: hết ngân sách không phải là thiếu tri thức |
| D4 | Run có policy (gồm `C_ref`) **ném lại** `IntegrityError` (run dừng hẳn); `C_original` vẫn trả `service_error` | Yêu cầu F (fail closed); giữ C gốc |
| D5 | Trần embedding = 4 **chỉ ghi nhận** | Yêu cầu H chỉ bắt buộc chặn chat và repair. Nếu chặn cứng thì K0 tắt memo sẽ dừng oan ở câu "trang N" |
| D6 | Thêm `page_request {page, in_context}` vào kết quả policy | M‑3: trang bị bỏ vì ngân sách phải nhìn thấy được. P5 cho thấy W12 với ngân sách 110 token bỏ trang 7 và ghi lại đúng |
| D7 | Legacy CLI từ chối dataset có hash trùng v3 draft | Bảo vệ thêm khi chưa có manifest; legacy vẫn không phải guard đầy đủ |
| D8 | Chạy nghiên cứu yêu cầu DB có sẵn và output chưa tồn tại | Fail‑closed, không có side effect ngầm |
| D9 | Artifact chỉ giữ ID cho phase fast/deep (bỏ văn bản evidence) | Không đưa học liệu vào báo cáo; DB vẫn lưu như trước |
| D10 | `research_grade` mặc định `embedding_memo=True`, `correctness=True`, `judge_evidence="all"` | Theo OD‑2. Phạm vi evidence của judge vẫn là quyết định M1 (M‑5) |
| D11 | Chưa tạo `experiments/manifest.json` thật | Manifest là deliverable M1 (owner); M0 chỉ cung cấp cơ chế |
| D12 | **Câu chữ** của dòng JSON v3‑fast do tôi soạn | Cần được duyệt hoặc đóng băng trong preregistration M1 trước E5 |

Không có lệch nào thay đổi mục tiêu nghiên cứu hay chọn policy.

---

## 15. Known Limitations

1. Ledger mới chỉ được kiểm bằng fake. Chưa xác minh trên provider thật:
   - trường `cached_tokens` của OpenAI và `prompt_cache_hit_tokens` của DeepSeek (ánh xạ DeepSeek là [I]);
   - việc request lỗi có bị tính phí không.
2. Golden dùng corpus tổng hợp ASCII. Nó khóa luồng điều khiển, chuỗi lệnh gọi và bytes của prompt, nhưng **không** phát hiện thay đổi phụ thuộc văn bản tiếng Việt thật.
3. Self‑report coverage chưa được thử với model thật. P8 chứng minh confident‑wrong lọt qua K0 theo thiết kế.
4. Lọc trang không giới hạn theo tài liệu (giữ hành vi cũ). Với W12 và ngân sách chặt, khối trang có thể bị bỏ; giờ đã nhìn thấy được nhưng không bị ngăn.
5. Chưa có cache RAM (OD‑2), nên độ trễ có cả phần đọc và băm `chunks.jsonl`/FAISS ở mỗi lần retrieve. C retrieve nhiều lần hơn K0, nên độ trễ phải được báo cáo đúng như vậy.
6. Ngân sách context 4.000 đo bằng cl100k; chi phí lấy từ usage API (M‑7). `pipeline_usage` vẫn bỏ qua cached token để so được với số cũ; ledger thì có.
7. Guard không phải sandbox. Dev run qua `research_grade` sẽ ghi `query_runs` vào DB được chỉ định (theo OD‑3; M0 chưa chạy).
8. Replay không mô phỏng độ trễ. Pool lệch chỉ được đo bằng so sánh ID.
9. `rag.py --help` lỗi `UnicodeEncodeError` khi stdout là cp1252. Lỗi này **đã có sẵn** ở `5b0aa74` (đã kiểm trên bản `git archive`); chạy bình thường với `PYTHONIOENCODING=utf-8`. M0 không sửa vì ngoài phạm vi.
10. Kết quả instrumented làm `result_json` trong DB lớn hơn (calls, retrievals, contexts).

---

## 16. Remaining Blockers for M1

| ID | Blocker | Cần gì |
|---|---|---|
| B1 (phần dữ liệu) | Cơ chế guard đã có, nhưng file test vẫn nằm trong repo và chưa có manifest/freeze | Chủ dự án chuyển held‑out ra ngoài workspace; tạo manifest (sha256, ID, vai trò, `question_sha256`); đặt đường dẫn DB/output chính thức (OD‑3) |
| B2 | Quyền học liệu/provider (D6): 192/192 `unconfirmed` | Quyết định trước mọi lượt chạy trả phí |
| B3 | Ngân sách và đơn giá (D7) | Duyệt trần theo từng lô |
| B4 | Preregistration: metric chính (M‑9), ngưỡng sàng lọc (M‑10), δ, phạm vi evidence của judge (M‑5), **câu chữ prompt v3‑fast** (D12), quy tắc chạy lại khi lỗi hạ tầng | `RAG_EXPERIMENT_PROTOCOL.md` ở M1 |
| B5 | Người duyệt v3, chia dữ liệu (D8), nhãn `multi_passage`, tập N, kế hoạch hiệu chuẩn judge (κ) | M1 |
| B6 (mới, nhỏ) | Dev run sẽ ghi `query_runs` vào DB được chỉ định | Quyết định dùng bản sao DB cho thí nghiệm hay chấp nhận ghi vào `runtime/app.sqlite3` |

---

## 17. API and Network Usage

**API trả phí: 0 lệnh.**
- Mọi lần chạy test dùng `OPENAI_API_KEY=`/`DEEPSEEK_API_KEY=` rỗng và fake client.
- Không lần chạy nào dùng `--generate`, `--answers` hay `--build-index` với key thật.
- `research_grade` chỉ được gọi trong test, với fake client.

**Mạng:**
- Test chạy dưới network guard: socket ra ngoài và tra DNS bị chặn (có test); loopback được phép.
- Các phép đo ngoài test chỉ đọc file và DB cục bộ. Lệnh `--help` của CLI không tạo client.
- Git: không có `fetch`, `pull` hay `push`. Nhánh `research/m0` chỉ ở máy cục bộ.
- Không cài dependency (`pyproject.toml` và `uv.lock` không đổi).

---

## 18. Final Verdict

**PASS** — M0.0, M0.1, M0.2 và M0.3 hoàn thành. Cả 9 tiêu chí AC‑M0 và 6 tiêu chí bổ sung đều đạt, với bằng chứng ở §10–§13.

Kết luận này **không** cho phép chạy thí nghiệm trả phí. Các bước tiếp theo cần chủ dự án duyệt theo §16: M1 (manifest, chia dữ liệu, preregistration, quyền dữ liệu, ngân sách).

**Dừng tại gate M0.** Chưa chuyển sang M1; UI mặc định vẫn là C.
