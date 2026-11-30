# M0 READINESS — Final Technical Review trước khi triển khai M0

**Người viết:** Claude Code (Claude Opus 5.5).
**Đối tượng:** `RAG_MASTER_RESEARCH_PLAN.md` v1.0 (ChatGPT), đối chiếu `RAG_RESEARCH_PLAN_REVISION.md` (đã gỡ ngày 01/12/2026; `git show 86d5b0a:RAG_RESEARCH_PLAN_REVISION.md`).
**Repository:** `5b0aa74` trên nhánh `review-fixes` (nhánh này đi trước `main` 9 commit, `main` không có commit riêng). Snapshot đang dùng: `6916b5ee…`.

**Cách làm:**
- Chỉ đọc code, log thí nghiệm và metadata benchmark. Với v3 chỉ đọc `split`, `answerable`, `subject_ids`, `evidence_groups[].sha256`; **không đọc câu hỏi hay đáp án**.
- Chạy bộ test hiện có ở chế độ offline:
  - để trống `OPENAI_API_KEY`/`DEEPSEEK_API_KEY`;
  - chuyển `RAG_RUNTIME`/`RAG_DATABASE` sang scratchpad;
  - dùng `-B -p no:cacheprovider`.
- Sau khi chạy, `git status` không đổi.
- Không sửa code, DB, dataset hay config. Không gọi API.

**Nhãn:** [V] đã kiểm trong code hoặc dữ liệu · [I] suy luận · [H] giả thuyết · [U] chưa biết.

---

## 0. Final verdict

**READY, chỉ cho M0** (hạ tầng đo, mock, đóng băng C; không gọi API). Điều kiện: chủ dự án duyệt 5 quyết định OD‑1…OD‑5 ở §9.1, và M0 tuân theo các sửa đổi ở §2 và §10.

**NOT_READY cho bất kỳ lượt chạy trả phí nào (E1 phần mới, E2–E7, M4)** cho tới khi xong năm việc sau:
- (a) M0 đạt mọi tiêu chí ở §8;
- (b) **đóng đường rò held‑out** mô tả ở B1 (§3). Đây là sai sót nghiêm trọng duy nhất tôi tìm thấy trong Master Plan;
- (c) M1 đăng ký trước metric chính, ngưỡng sàng lọc và cách chia dữ liệu (B4, B5);
- (d) quyết định D6 (quyền học liệu/provider);
- (e) quyết định D7 (ngân sách).

Không còn bất đồng nào về hướng nghiên cứu. Mọi điểm còn lại đều là chi tiết vận hành có bằng chứng từ repository. Không cần thêm vòng phản biện rộng.

---

## 1. Final agreement matrix

### 1.1. Các điều chỉnh tại Master §2

| # | Điểm của Master | Kết luận | Bằng chứng / ghi chú |
|---|---|---|---|
| A1 | Luật chọn trên dev; không gọi "inferior" khi LB < −δ | **ACCEPT**. Tôi rút lại cách viết "thua rõ" ở REVISION §7 X2 | Đúng về logic: LB < −δ chỉ có nghĩa là chưa chứng minh được NI |
| A2 | Ba kết cục: NI nếu LB > −δ; inferior nếu UB < −δ; còn lại inconclusive | **ACCEPT** | LB/UB là phân vị 5%/95% của bootstrap. Hàm hiện có `evaluate.py:paired_bootstrap:426` chỉ trả CI hai phía 2,5/97,5 theo câu, nên M0 phải thêm hàm theo cụm (§5.6) |
| A3 | Bootstrap theo nhóm liên thông document/family/near‑duplicate | **ACCEPT** | Metadata v3 [V]: 138 câu có đáp án, 6 câu dùng tài liệu khác nhau, tạo thành **83 cụm liên thông** (cỡ: 61×1, 13×2, 2×3, 1×4, 1×5, 2×6, 3×8). 59 câu thuộc 21 cụm có tài liệu đã xuất hiện ở dev |
| A4 | Trần 6 chat và 1 repair cho policy mới; C giữ nguyên | **ACCEPT** | Lý thuyết, C tối đa 7 chat: rewrite + expand + select + coverage×2 + generate + repair (`rag.py:551-566`, `754`). Thực tế trên dev không có history, tối đa 6 [V]. K0‑L tối đa đúng 6, nên trần này đúng về cấu trúc và chỉ là lưới an toàn |
| A5 | Trần 9.000 prompt token không được coi là "không đổi C" | **ACCEPT, tôi rút lại REVISION §4.4** | **C vượt 9.000 ở 4/86 lượt dev [V]:** test rep1 1/32 (max 9.087), rep2 0/32 (max 8.148), debug 3/22 (max 9.741). Riêng bước select có lúc tới 4.270 token. Đề xuất: trong MVP, trần token **chỉ ghi nhận, không chặn** (§2, M‑2) |
| A6 | T chỉ đánh giá ở mức retrieval | **ACCEPT** | — |
| A7 | Độ nhạy K0 ≥ 0,8 chỉ là ngưỡng sàng lọc | **ACCEPT** | — |
| A8 | X3: cùng mẫu số accepted_fast | **ACCEPT** | — |
| A9 | X1 multi_passage chỉ là cảnh báo | **ACCEPT** | — |
| A10 | Pool rỗng không phải 0 chat nếu có rewrite | **ACCEPT, tôi rút lại REVISION M5** | Rewrite chạy trước khi lấy pool (`rag.py:682-692`). Ghi "0 chat **bổ sung**" |
| A11 | Trang N: chốt ràng buộc trước bước sinh, giữ hành vi của L so với C | **ACCEPT WITH CHANGES** | Xem §2 M‑3: mọi policy dùng **chung** cơ chế trang của C. Số liệu cần sửa: 7 câu "trang N" gồm **4 câu có đáp án + 3 câu không** [V] |
| A12 | Schema F′ cấm answered/none; kiểm kiểu của `missing` | **ACCEPT** | Bảng luật ở §5.2 |
| A13 | W12 là điểm khởi đầu; ghi các chunk bị bỏ | **ACCEPT** | `build_context` hiện bỏ chunk âm thầm (`rag.py:84-88`). M0 thêm báo cáo lý do bỏ |
| A14 | Replay K0 phải đúng query, pool, version, repair | **ACCEPT, và chỉ ra rằng làm được bằng mô phỏng** | §5.7: dựng lại đủ từ trạng thái từng bản nháp. Trace hiện đã ghi lỗi validation của bản nháp đầu (`rag.py:777-781`) |
| A15 | Không dùng cổng oracle; lỗi dịch vụ, citation và thiếu tri thức là các trạng thái riêng | **ACCEPT** | Cần tách lỗi integrity khỏi lỗi dịch vụ (§2 M‑6) |
| A16 | Deep trả insufficient sau fast partial: giữ fast partial | **ACCEPT** semantics đề xuất (OD‑4) | Context của deep‑L **không chứa trọn** context của fast: `select_passages` xếp lại 20 ứng viên, rồi chỉ lấy `fused[:top_k]` (`rag.py:481-502`, `530`). Vì vậy deep‑L trả insufficient không bác bỏ được bản partial của fast. Trả fast với `degraded=true`, `final_source=fast_degraded`, và đếm riêng |

### 1.2. Tính khả thi của từng policy (đối chiếu code)

| Policy | Khả thi | Cách làm tối thiểu | Ghi chú |
|---|---|---|---|
| **C** | [V] có sẵn | `mode="retry"`, focused mặc định | Đóng băng bằng characterization test (§6.1) |
| **L** | [V] | Thêm cờ `coverage_check=False` vào `retry_context`. Nhánh trang ở attempt 0 giữ nguyên; bỏ mọi lệnh gọi `missing_evidence` | Không dùng `MAX_RETRIES=0`, vì nhánh trang nằm sau kiểm `limit` (`rag.py:560`). Tối đa 5 chat |
| **W12** | [V] | `focused_retrieve(strategy="wide", wide_k=12)`: pool → expand → RRF top‑20 → `[:12]`, không select; tiếp theo `retry_context(coverage_check=False)` | Không sửa `settings.top_k` (còn dùng cho truy xuất trang `rag.py:580`). Ghi các chunk bị bỏ |
| **F** | [V] | pool = `retrieve(k=20)`; rows = `pool[:5]`; `retry_context(coverage_check=False)`; bộ sinh v2 | `retrieve(k=20)[:5] ≡ retrieve(k=5)` khi dùng cùng vector truy vấn. Hybrid dùng `limit=max(k,50)`; BM25 và dense đều sắp có tie‑break theo `chunk_id` (`retrieval.py:339`, dense sort) [V] |
| **F′** | [V] | Như F, nhưng `generate_answer(schema="grounded-json-v3-fast")` | Hiện `generate_answer` bỏ mọi trường lạ (`rag.py:249-254`), nên cần nhánh trả thêm trường |
| **K0‑L / K0‑W** | [V] | Rewrite 1 lần. Pool 1 lần. Fast = F′ trên `pool[:5]`. Nếu leo thang: deep = **đúng code của L/W** chạy trên **pool dùng chung** | Repair dùng chung cho cả truy vấn. Phải bắt lỗi của deep **tại chỗ**, vì hiện mọi lỗi đều thành `service_error` của cả lượt (`rag.py:806-808`) |
| K1 | [V] nếu cần | Tín hiệu lấy từ `retrieve(signals=…)` | Optional, không nằm trong gate M0 |

**Kết luận khả thi:** mọi policy đều dựng được từ pipeline hiện tại bằng ba điểm móc nhỏ, cộng một hàm điều phối K0 khoảng 80–120 dòng [I]. Ba điểm móc:
- cờ coverage trong `retry_context`;
- tham số pool/strategy cho `focused_retrieve`;
- tham số schema cho `generate_answer`.

Không cần module retrieval mới, framework mới hay migration DB.

---

## 2. Sửa đổi bắt buộc (MODIFY) đối với Master trước hoặc trong M0

| Mã | Vấn đề | Bằng chứng | Sửa đổi |
|---|---|---|---|
| **M‑1** | Deep path của K0 phải **chính là** L/W độc lập chạy trên pool dùng chung, nếu không replay E6 mất giá trị | Master §3.1 chỉ ghi `deepen_using_same_pool` | Bắt buộc: K0‑deep‑L gọi `focused_retrieve(pool=pool, strategy="select")` rồi `retry_context(coverage_check=False)`, đúng như L độc lập; K0‑deep‑W tương tự với W12. Characterization test so khớp chuỗi lệnh gọi |
| **M‑2** | Trần 9.000 token không đúng với C | §1.1 A5 | Trong MVP: chặn cứng **chat ≤ 6** và **repair ≤ 1** cho policy mới; prompt token **chỉ ghi nhận** (`cap_flags.prompt_soft_cap_exceeded`). Quyết định có chặn token hay không sau E5/E6. Không preflight bằng tiktoken (lý do ở M‑7) |
| **M‑3** | Cơ chế trang N | Nhánh trang chạy ở attempt 0, chỉ khi trang yêu cầu chưa có trong evidence, và thêm `fresh[:2]` vào **cuối** (`rag.py:558-604`) | **Mọi policy** (C, L, W12, F, F′, cả fast và deep của K0) dùng chung cơ chế này qua `retry_context`. Như vậy F′ ≡ fast của K0 và L ≡ deep‑L của K0. Với W12, khối trang nằm cuối nên có thể bị bỏ khi vượt ngân sách: ghi `dropped[reason=budget, page_requested=true]` và báo cáo, không đổi thứ tự. Giới hạn đã biết [V]: `retrieve(page=N)` lọc trang N trên **mọi tài liệu trong môn** (`retrieval.py:487-488`), không giới hạn theo tài liệu. Giữ nguyên trong MVP và ghi trong báo cáo |
| **M‑4** | Cache: Master M0 mục 5–6 rộng hơn mức cần | Không thí nghiệm nào trong E1–E7 cần cache đĩa. Không publish snapshot trong thí nghiệm chính | M0 **chỉ** thêm **memo embedding theo từng lượt** (trong RAM, key = chuỗi chính xác + model + dims, mất khi lượt kết thúc). Lợi ích: trùng embed duy nhất của C là nhánh trang (`retry = query`) và của K0 là trang ở fast + deep, nên memo đưa K0 về **≤ 3 embedding request**. **Hoãn:** cache truy vấn trên đĩa, tái dùng vector corpus, cache RAM chunks/index (OD‑2) |
| **M‑5** | Bộ chấm groundedness đọc **toàn bộ** context, không chỉ đoạn được trích | `_judge_evidence_lines` duyệt `result["evidence"]` (`evaluate.py:25-31`, `46`) | W12 đưa khoảng 12 đoạn vào judge, C khoảng 5–7, nên khác nhau cả về chi phí lẫn nhiệm vụ của judge (gây nhiễu). M0 thêm tùy chọn `judge_evidence="all"\|"cited"`, mặc định `all` (giữ nguyên). **Quyết định ở M1** (B4) |
| **M‑6** | Lỗi integrity bị gộp chung với lỗi dịch vụ | `build_context` ném `ValueError` khi nguồn lệch phiên bản (`rag.py:93-94`). Mọi `ValueError` đều thành `service_error` (`rag.py:806`) | Thêm `class IntegrityError(ValueError)` cho các kiểm nguồn/snapshot. Với C hành vi không đổi, vì vẫn là `ValueError`. Bộ bắt lỗi deep của K0 **ném lại** `IntegrityError` (fail closed), chỉ hạ cấp với lỗi dịch vụ, parse hoặc citation |
| **M‑7** | Đơn vị token | `build_context` đếm bằng `cl100k_base` (`rag.py:70`). gpt‑4o‑mini tính phí theo bảng mã khác (o200k) [I] | "Ngân sách context 4.000" là **đơn vị cl100k**, không phải token tính phí. Mọi chỉ số token/chi phí lấy từ `usage` của API qua ledger, không từ tiktoken |
| **M‑8** | Nhãn "test/independent" của v2 | `test_independent.json`: 32 câu đều `split="test"`, `independent=true` [V]. `grade_answers` lọc theo `split` (`evaluate.py:232`). `main` chép `independent` vào báo cáo (`evaluate.py:723`) | Dev theo Master vẫn mang nhãn test trong file. **Guard held‑out không được dựa vào nhãn `split`**; phải dùng manifest vai trò (§5.8). Báo cáo ghi `protocol_role` lấy từ manifest. **Không sửa** file dataset trong M0 |
| **M‑9** | Metric chính chưa được định nghĩa ở mức vận hành | Verdict `grounded` của judge đã đòi "đúng ý đáp án tham khảo **và** có nguồn" (`evaluate.py:47`). Bộ chấm correctness chấm lại tính đúng | M1 phải khóa một định nghĩa, ví dụ `answered ∧ verdict=grounded ∧ correctness=correct`, hoặc chỉ dùng verdict. M0 lưu đủ cả hai để chọn sau (B4) |
| **M‑10** | Ngưỡng "Δ và LB" ở §7(a) chưa có số | Master §7(a) | M1 phải đăng ký trước. Đề nghị: **qua sàng lọc** nếu LB phân vị 5% trên dev ≥ −δ. Không qua thì ghi "không qua sàng lọc", không gọi là inferior |

---

## 3. Remaining technical blockers

| ID | Blocker | Chặn gì | Bằng chứng | Cách gỡ | Khi nào |
|---|---|---|---|---|---|
| **B1** | **Đường rò held‑out qua chính pipeline chấm điểm.** Đây là sai sót nghiêm trọng của Master: §5 chỉ yêu cầu chủ dự án cất file test, nhưng **khi chạy test**, code tự ghi câu hỏi test và câu trả lời vào hai nơi agent đọc được | M4 và mọi lượt chạy v3‑test/N | `grade_answers` → `answer_question` → `store.save_run(query, …, result)` lưu cả câu hỏi lẫn câu trả lời (`rag.py:817`, `storage.py:467-482`). DB mặc định là `runtime/app.sqlite3` (`evaluate.py:651`, `config.py:32`); vòng 2 tôi đã đọc bảng `query_runs` này. Output mặc định là `ROOT/experiments/` (`evaluate.py:742`). Cache embedding trên đĩa (nếu có) và ledger chứa prompt cũng sẽ rò | M0 thêm guard (§5.8): chạy với vai trò `heldout` thì **bắt buộc** `--db` và `--output` nằm **ngoài** thư mục repo, **không** có cache đĩa, ledger không chứa văn bản prompt, và phải có mã đóng băng từ manifest. Ở M1 chủ dự án chuyển file test ra ngoài workspace | M0 (code) + M1 (dữ liệu) |
| B2 | Quyền học liệu/provider: 192/192 `unconfirmed` | Mọi lượt trả phí | `storage.py:35`; REVISION D6 | Quyết định D6 | Trước M2 |
| B3 | Ngân sách chưa duyệt | Mọi lượt trả phí | Master §8 | D7: duyệt trần theo từng lô | Trước M2 |
| B4 | Metric chính, ngưỡng sàng lọc, phạm vi evidence của judge, δ | E2 trở đi | M‑5, M‑9, M‑10 | Preregistration ở M1 | Trước E2 |
| B5 | Duyệt v3 bởi người, chia dữ liệu, gán nhãn `multi_passage` | E2 trở đi (báo cáo theo nhóm) | v3 đang 156/156 `split=test`, đều `needs_human_review` | M1, D8 | Trước E2 |

**Không có blocker kỹ thuật nào ngăn bắt đầu M0.**

---

## 4. M0 implementation plan

Nguyên tắc chung:
- Mọi việc trong M0 đều zero‑API và zero‑network.
- Mỗi gói làm trong một commit riêng trên nhánh nghiên cứu.
- Cờ mặc định giữ hành vi cũ, nên `app.py` và CLI cũ chạy như trước.

| Bước | Gói | Nội dung | Đầu ra / điều kiện qua |
|---|---|---|---|
| 0 | **Chuẩn bị** | Tạo `research/m0` từ `review-fixes@5b0aa74` (OD‑1). Ghi lại baseline test (77 passed + 48 subtests, khoảng 23 s) và hash `runtime/app.sqlite3` | Log baseline |
| 1 | **M0.1 Đóng băng C (characterization). Làm TRƯỚC mọi thay đổi code** | Viết `tests/test_m0_characterization.py` với fake client ở mức `client.chat.completions.create` và `client.embeddings.create`, để code thật của `request_json`/`embed_texts` chạy. Ghi lại cho từng kịch bản: chuỗi lệnh gọi (stage, sha256 của system prompt, sha256 của user payload, `max_tokens`, `temperature`), tham số mỗi lần `retrieve`, và các trường kết quả (status, answer, citation IDs, evidence IDs, `initial_chunk_ids`, `retrieval_stop`, các stage trong trace, `pipeline_usage`). Golden sinh **tại 5b0aa74**, commit vào `tests/fixtures/c_golden.json` | Test xanh trên 5b0aa74. Từ đây golden là hợp đồng |
| 2 | **M0.2 Đo đạc** | Ledger (`telemetry.py`); móc vào `request_json`, `embed_texts`, `rerank`, `judge_*`; `build_context(report=)`; `retrieve(signals=)`; artifact mới; `IntegrityError`; guard held‑out; mở rộng provenance; hàm thống kê | Characterization vẫn xanh **không sửa golden**. Test ledger/guard/thống kê xanh |
| 3 | **M0.3 Policy** | `generate_answer(schema=)`; `retry_context(coverage_check=)`; `focused_retrieve(pool=, strategy=, wide_k=)`; `answer_question(policy=, embedding_memo=)`; điều phối K0; `QueryBudget`; `replay_k0`; `grade_answers(policy=, repetition=)`; CLI | Bảng test policy (§7) xanh; golden của C không đổi |
| 4 | M0.4 *(tùy chọn, OD‑2)* | Cache RAM chunks/index theo lượt hoặc theo tiến trình | Chỉ làm nếu chủ dự án muốn đo độ trễ với cache. Mặc định hoãn |
| 5 | **Báo cáo** | `RAG_M0_IMPLEMENTATION_REPORT.md`: diff stat, lệnh chạy, kết quả test, hash DB trước/sau, các việc bị lệch hoặc bỏ | Dừng tại gate |

Ước lượng [I]: khoảng 450–600 dòng code mới hoặc sửa (`telemetry` ~120, `rag` ~200, `retrieval` ~60, `evaluate` ~200) và khoảng 900 dòng test.

---

## 5. File‑level change plan và interface changes

### 5.1. Bảng thay đổi theo file

| File | Hàm / class | Thay đổi | Ảnh hưởng tới C |
|---|---|---|---|
| `telemetry.py` **(mới, ~120 dòng)** | `recording(channel, request_id, policy, policy_version)` (context manager, `ContextVar`); `stage(name, phase=None)`; `record_call(...)`; `normalize_usage(raw, provider)`; `totals(events)`; `EmbeddingMemo` | Ledger theo lượt; không ghi văn bản prompt. Dùng `ContextVar` để **giữ nguyên chữ ký** `request_json(settings, messages, max_tokens, client=None, deterministic=False)`: test cũ patch hàm này bằng hàm có đúng chữ ký đó (`tests/test_application.py:681`) | Không có. Đặt module riêng để tránh import vòng (rag → retrieval; evaluate → cả hai) |
| `rag.py` | Hằng số | `SCHEMA_V3_FAST = "grounded-json-v3-fast"`, `SYSTEM_PROMPT_V3_FAST` (tạo từ `SYSTEM_PROMPT` bằng cách thay đúng **một** dòng "Chỉ xuất JSON với hai trường…", có assert là phép thay đã xảy ra), `WIDE_K = 12`, `POLICIES`, `POLICY_VERSION = "m0-1"`, `class IntegrityError(ValueError)` | Không |
| | `request_json` | Ghi sự kiện ledger: thời gian; lỗi gọi API → `http_error`/`timeout` với `missing_reason=no_response`; có response → lấy usage **trước** khi parse; parse lỗi → `parse_error` **kèm usage**. **Giữ nguyên** kiểu exception và thông điệp | Hành vi không đổi. Chỉ thêm bản ghi |
| | `build_context` | Thêm keyword `report=None` (list): ghi `{chunk_id, reason: budget\|missing_source\|duplicate_text\|neighbor_overlap}`. Kiểm phiên bản ném `IntegrityError` | Không. Kiểu trả về vẫn là bộ 3 |
| | `generate_answer` | Thêm keyword `schema="grounded-json-v2"`. Với v3: dùng prompt v3, validate `coverage`/`missing` (§5.2), trả thêm `coverage, missing, coverage_state, schema` ở **mọi** nhánh, kể cả `citation_rejected`. Với v2: dict trả về **giữ nguyên từng byte** | Không |
| | `pipeline_check` | Bọc lệnh gọi trong `telemetry.stage(stage)` | Không |
| | `focused_retrieve` | Thêm keyword `pool=None, strategy="select", wide_k=WIDE_K, signals=None`. Có `pool` thì bỏ lần truy xuất đầu; `strategy="wide"` thì bỏ select và trả `fused[:wide_k]` | Với tham số mặc định: chuỗi lệnh gọi giống hệt (golden) |
| | `retry_context` | Thêm keyword `coverage_check=True`. Khi False: chạy nhánh trang ở attempt 0 như cũ; mọi chỗ sắp gọi `missing_evidence` thì dừng với `retrieval_stop="coverage_disabled"` | Mặc định giữ nguyên |
| | `answer_question` | Thêm keyword cuối danh sách: `policy=None, embedding_memo=False, budget=None`. `policy=None` cho hành vi hiện tại. `policy∈POLICIES` yêu cầu `mode="retry"`, `generate=True`, không rerank, không neighbors. Thêm vào `result`: `request_id`, `policy`, `calls`, `ledger_totals`, `dropped`, `initial_pool` (gồm `signals`), `cap_flags`. Riêng K0 thêm `fast{…}`, `deep{…}`, `escalation_reason`, `degraded`, `final_source`. **Không đổi** `usage`, `pipeline_usage`, `status`, `answer`, `citations` | `app.py:563-573` truyền 6 tham số đầu theo vị trí, nên chỉ thêm keyword ở cuối |
| | `_answer_k0` **(mới)** | Điều phối K0 theo §5.4 | — |
| `retrieval.py` | `embed_texts` | Ghi ledger cho mỗi batch (`n_texts`, usage từ `response.usage`). Hỏi `EmbeddingMemo` nếu đang bật và chỉ có một văn bản | Memo mặc định tắt |
| | `retrieve` | Thêm keyword `signals=None` (dict): ghi rank/điểm **thô** của BM25 và dense trước RRF (vì RRF ghi đè điểm, `retrieval.py:353-357`), kèm danh sách sau fusion. Kiểm integrity ném `IntegrityError` | Kết quả không đổi (test so sánh có/không `signals`). Không thêm lệnh `retrieve` nào (test cũ đếm `call_args_list`) |
| | `rerank` | Ghi ledger `kind=rerank` | Không |
| `evaluate.py` | `judge_answer`, `judge_correctness` | Ghi ledger `channel=eval, kind=judge`. Thêm keyword `evidence_scope="all"` (M‑5) | Mặc định giữ nguyên |
| | `grade_answers` | Thêm keyword `policy=None, repetition=None, manifest=None, role=None, judge_evidence="all"`. Mỗi entry thêm các trường §5.6. Guard §5.8 | Mặc định giữ nguyên |
| | **mới** | `paired_cluster_bootstrap`, `classify_noninferiority`, `replay_k0`, `load_manifest` | — |
| | `code_provenance` | Thêm `telemetry.py`; thêm hash các prompt (v2, v3‑fast, expand, select, coverage, judge) và `POLICY_VERSION` | Chỉ thêm khóa |
| | `main` | Thêm `--policy`, `--repetition`, `--manifest`, `--role`, `--judge-evidence`. Vai trò `heldout` không có `--db`/`--output` ngoài repo thì báo lỗi | Mặc định giữ nguyên |
| `config.py` | — | **Không đổi.** Master đề xuất "version/limits", nhưng `Settings` là dataclass frozen dựng từ env; thêm trường chỉ làm tăng bề mặt mà không có lợi. Hằng số policy để trong `rag.py` cạnh `PROMPT_VERSION` | — |
| `storage.py` | — | **Không migration.** Ledger và artifact đi trong `result_json` (`storage.py:479`). `save_run` giữ nguyên | — |
| `app.py` | — | **Không đổi** (OD‑1, D5) | — |
| `tests/` | `conftest.py` (mới) và các file `test_m0_*.py` | Fixture autouse chặn mọi kết nối socket (lưới an toàn zero‑network cho **toàn bộ** suite, cả test cũ). Fake client. Golden | Test cũ **không sửa** |

### 5.2. Schema `grounded-json-v3-fast`

```json
{"status":"answered","coverage":"full|partial","missing":["..."],"answer":"... [E1]"}
{"status":"insufficient_evidence","coverage":"none","missing":["..."],"answer":""}
```

| status | coverage | missing | coverage_state |
|---|---|---|---|
| answered | full | `[]` | `valid` |
| answered | partial | list[str] không rỗng; mỗi phần tử strip ≠ "" và ≤ 300 ký tự; tối đa 10 phần tử | `valid` |
| insufficient_evidence | none | list[str] (được phép rỗng), cùng giới hạn | `valid` |
| mọi tổ hợp khác, thiếu khóa, sai kiểu | | | `invalid:<lý do>` |

Ba quy tắc xử lý:
- `status`/`answer` sai kiểu thì **vẫn** ném `ValueError` như v2, tức `service_error`.
- `coverage_state=invalid` **không** ném lỗi. F′ ghi lại; K0 leo thang với `escalation_reason=coverage_invalid`.
- Kiểm citation giữ nguyên, độc lập với coverage. `missing` không bao giờ được hiển thị như nội dung đã kiểm chứng.

### 5.3. Policy registry

```python
POLICIES = {
  "C":     dict(pool="focused", strategy="select", coverage=True,  schema="v2",       escalate=None),
  "L":     dict(pool="focused", strategy="select", coverage=False, schema="v2",       escalate=None),
  "W12":   dict(pool="focused", strategy="wide",   coverage=False, schema="v2",       escalate=None),
  "F":     dict(pool="initial", strategy=None,     coverage=False, schema="v2",       escalate=None),
  "F_v3":  dict(pool="initial", strategy=None,     coverage=False, schema="v3-fast",  escalate=None),
  "K0_L":  dict(pool="initial", strategy=None,     coverage=False, schema="v3-fast",  escalate="L"),
  "K0_W":  dict(pool="initial", strategy=None,     coverage=False, schema="v3-fast",  escalate="W12"),
}
```

`policy="C"` phải cho chuỗi lệnh gọi giống hệt `policy=None, mode="retry"`; có test so khớp.

### 5.4. Điều phối K0 (`_answer_k0`)

1. **Rewrite** tối đa 1 lần (code hiện tại).
2. **Pool:** `pool = retrieve(effective_query, k=20, signals=…)`.
3. **Fast:** `rows = pool[:top_k]` → `retry_context(coverage_check=False)` (cơ chế trang dùng chung) → `generate_answer(answer_query, schema=v3)`. Repair nếu bị từ chối citation và `budget.can_repair()`.
4. **Lỗi ở fast:**
   - lỗi dịch vụ hoặc parse → `service_error`, **không leo thang**;
   - `IntegrityError` → ném lại.
5. **Chấp nhận fast** khi `status=answered`, `coverage_state=valid`, `coverage=full` và citation hợp lệ.
6. **Leo thang** khi `coverage` là partial/none/invalid, hoặc `citation_rejected` sau repair, hoặc `insufficient_evidence`. Kiểm `budget.can_deepen(strategy)`; nếu không đủ thì đi sang bước 9.
7. **Deep:** `focused_retrieve(pool=pool, strategy=…)` → `retry_context(coverage_check=False)` → `generate_answer(schema=v2, partial=True)`. Chỉ repair nếu repair chưa dùng ở fast.
8. **Bắt lỗi của deep tại chỗ:** `RuntimeError`/`ValueError` trừ `IntegrityError`.
9. **Kết quả cuối:**
   - deep `answered` hợp lệ → deep;
   - deep insufficient, lỗi citation hoặc lỗi dịch vụ, mà fast là partial hợp lệ → fast với `degraded=true`;
   - deep insufficient, fast không hợp lệ → `REFUSAL`;
   - deep lỗi citation, fast không hợp lệ → `citation_rejected`;
   - deep lỗi dịch vụ, fast không hợp lệ → `service_error`;
   - hết ngân sách → fast partial hợp lệ (`final_source=fast_degraded`, lý do `budget_stop`) hoặc `REFUSAL`.
10. **Trace:** gắn `phase=fast|deep`.

Các mã trạng thái:
- `status` cuối thuộc `{answered, insufficient_evidence, citation_rejected, service_error, no_evidence}`;
- `escalation_reason ∈ {none, coverage_partial, coverage_none, coverage_invalid, citation_rejected_fast, insufficient_fast}`;
- `deep_outcome ∈ {not_run, answered, insufficient, citation_rejected, service_error, budget_stop}`;
- `final_source ∈ {fast, deep, fast_degraded, none}`.

### 5.5. `QueryBudget` và ledger event

```python
@dataclass
class QueryBudget:
    max_chat: int = 6; max_repairs: int = 1; max_embedding_requests: int = 4
    prompt_soft_cap: int = 9000; enforce: bool = True   # C/L/W/F: enforce=False (chỉ ghi cap_flags)
    def can_repair(self) -> bool; def note_repair(self); def can_deepen(self, strategy) -> bool
    def flags(self) -> dict   # chat_exceeded, embedding_exceeded, prompt_soft_cap_exceeded (đếm từ ledger)
```

Mỗi sự kiện ledger (không chứa prompt, câu hỏi hay tài liệu):

```
{call_id, request_id, seq, channel: online|eval|offline, phase: fast|deep|null, stage, kind: chat|embedding|judge|rerank,
 provider, model_requested, model_returned, policy, policy_version, prompt_version,
 status: ok|http_error|timeout|parse_error, usage: {input, cached_input, output, total} | null, usage_raw,
 missing_reason: no_response|provider_omitted|null, n_texts, repair: bool, latency_ms}
```

- `cached_input` là **tập con** của `input`: lấy từ `prompt_tokens_details.cached_tokens` của OpenAI. Với DeepSeek, giữ `usage_raw`; ánh xạ `prompt_cache_hit_tokens` là [I], cần kiểm khi dùng.
- `totals()` không cộng hai lần, và đếm riêng chat HTTP, embedding request/text, judge, lỗi, memo hit.
- `pipeline_usage` cũ **giữ nguyên** để so được với số liệu cũ.

### 5.6. Artifact của mỗi entry `grade_answers`

Ngoài các trường hiện có, mỗi entry lưu thêm:
- `policy`, `policy_version`, `prompt_versions`, `repetition`, `request_id`, `protocol_role`;
- `answer` (đã qua validate), `citations[{evidence_id, chunk_id, page, version}]`, `context_chunk_ids`, `dropped`;
- `initial_pool{ids, bm25_ranks, dense_ranks, fused}`, `variants`, `selected`;
- `status`, `coverage`, `missing`, `coverage_state`, `escalation_reason`, `deep_outcome`, `final_source`, `degraded`, `cap_flags`;
- `fast_context_gold_coverage`, tính bằng `matches` (`evaluate.py:445`);
- `drafts[{phase, attempt, status, validation_errors}]`;
- `calls`, `judge_calls`, `ledger_totals`;
- `judge_rubric_version`, `judge_evidence_scope`.

Hàm thống kê:
- `paired_cluster_bootstrap(a, b, clusters, strata=None, resamples=10000, seed=0)`:
  - lấy mẫu lại theo cụm (trong từng tầng nếu có), thống kê theo trọng số câu (tổng hiệu / tổng số câu trong mẫu);
  - trả `mean_diff`, `lb5`, `ub95`, `ci95_two_sided`, `n_questions`, `n_clusters`, và bản bootstrap theo câu để kiểm độ nhạy.
- `classify_noninferiority(lb5, ub95, delta)` → `non_inferior | inferior | inconclusive`.

### 5.7. `replay_k0(fast_entry, deep_entry)`: mô phỏng đủ, zero API

Đầu vào là entry F′ và entry L/W **cùng câu, cùng lượt**.

1. Fast được chấp nhận → kết quả là F′.
2. Ngược lại:
   - nếu fast **chưa** dùng repair → deep = kết quả cuối của L/W độc lập;
   - nếu fast **đã** dùng repair:
     - bản nháp đầu của deep đạt → deep = kết quả đó (L/W độc lập cũng dừng ở đó);
     - bản nháp đầu bị từ chối citation → deep = `citation_rejected`, không chạy repair của L/W.
3. Áp quy tắc ở bước 9 của §5.4.
4. Chi phí = toàn bộ F′ + (L/W trừ đi lần embed pool và lần rewrite dùng chung), tính được nhờ các nhãn `stage` trong ledger.

Ba giới hạn:
- Kết quả không tính được độ trễ.
- Pool của F′ và L/W đến từ hai lần chạy khác nhau, nên có lệch do embedding không tất định; E7 đo phần này.
- Nếu thiếu trường nào thì ghi `replayable=false`, không đoán.

### 5.8. Guard held‑out (B1, M‑8)

`experiments/manifest.json` chỉ chứa ID, hash và vai trò, không chứa nội dung:

```json
{"freeze_id": "...", "snapshot_id": "...", "datasets": [{"sha256": "...", "role": "dev|heldout|external_N", "question_ids": ["..."]}]}
```

`grade_answers` sẽ:
- (1) xác định vai trò từ manifest, **không** từ `split`/`independent`;
- (2) từ chối chạy câu thuộc vai trò `heldout` hoặc `external_N` khi thiếu `--role heldout --freeze-id` khớp manifest;
- (3) với `heldout`, bắt buộc `store.path` và `output` được resolve ra **ngoài** `ROOT`, tắt memo đĩa (nếu sau này có), và chặn rerank;
- (4) khi chưa có manifest, coi mọi dataset có `snapshot_id` khớp `test_v3_draft.json` theo sha256 là `heldout_pending`, tức là bị từ chối.

M0 kiểm guard bằng dataset giả, không mở file v3.

---

## 6. Regression prevention

### 6.1. Characterization (đóng băng C)

Golden được sinh trên 5b0aa74, trước mọi thay đổi. Các kịch bản:

| ID | Kịch bản | Điểm cần khóa |
|---|---|---|
| CH1 | C hybrid, không history, coverage trả rỗng ngay | expand → select → coverage → generate; `retrieve` gọi với k=20 ×3 |
| CH2 | C có history | rewrite trước; `answer_query` có đoạn diễn giải; deep dùng `effective_query` |
| CH3 | C coverage thêm chunk, rồi lần sau thấy cùng truy vấn | `retrieval_stop="repeated_query"`; `rows + fresh[:2]` |
| CH4 | C stalled → BM25 | phương thức lần thứ 3 là `bm25` |
| CH5 | C "trang 7" chưa có trong evidence | attempt 0 gọi `retrieve(page=7)`, không gọi coverage ở attempt 0 |
| CH6 | C pool rỗng | **vẫn** gọi coverage trên context rỗng (giữ nguyên hành vi cũ) |
| CH7 | C citation bị từ chối → repair thành công / thất bại | `REPAIR_HINTS`, `CITATION_REJECTED`, văn bản bị từ chối không lưu vào DB |
| CH8 | Baseline, retry‑nofocus, neighbors, closed_book, long_context | chuỗi lệnh gọi cũ |
| CH9 | `policy="C"` so với `policy=None` | giống hệt |

### 6.2. Biện pháp khác

- **Không sửa test cũ.** Nếu buộc phải sửa, ghi từng dòng và lý do trong implementation report.
- **Chặn mạng toàn suite** bằng `conftest.py` (socket connect ném lỗi). Chạy với API key rỗng, `RAG_RUNTIME`/`RAG_DATABASE` trỏ ra thư mục tạm.
- **Không gian lệnh gọi:** mỗi test policy kiểm `số lần gọi fake client == số sự kiện ledger`, và đếm chat/embedding/repair.
- **Diff có kiểm soát:**
  - `app.py`, `storage.py`, `config.py`, `data/`, `runtime/` không đổi;
  - hash `runtime/app.sqlite3` trước và sau bằng nhau;
  - `ruff check` sạch.
- **Mặc định an toàn:** mọi keyword mới có giá trị mặc định cho hành vi cũ; `policy=None` là đường cũ.
- **Provenance:** báo cáo nào cũng ghi `policy_version`, hash prompt và trạng thái dirty của `telemetry.py`.

---

## 7. Mock test plan (không mạng)

Nhóm T: ledger và hạ tầng.

| ID | Kịch bản | Kỳ vọng |
|---|---|---|
| T1 | Chat thành công, usage có `cached_tokens` | Sự kiện `ok`, `cached_input` ≤ `input`, `totals` không cộng hai lần |
| T2 | `create` ném timeout | `status=timeout`, `usage=null`, `missing_reason=no_response`; kết quả lượt là `service_error` với thông điệp **như cũ** |
| T3 | Response có usage nhưng JSON hỏng | `parse_error` **kèm usage**; vẫn ném `ValueError("Model tra JSON khong hop le")` |
| T4 | Response thiếu usage | `missing_reason=provider_omitted` |
| T5 | Embedding 1 văn bản và nhiều batch | Mỗi batch một sự kiện, `n_texts` đúng, usage lấy từ response |
| T6 | Judge grounded và correctness, kể cả judge lỗi | `channel=eval`, có sự kiện cho cả ca lỗi |
| T7 | Ledger không chứa văn bản câu hỏi, prompt hay chunk | Duyệt chuỗi trong mọi sự kiện, không khớp |
| T8 | `build_context(report=)` với ca vượt ngân sách, thiếu file nguồn, trùng văn bản | Đủ lý do; kết quả 3‑tuple y như không có `report` |
| T9 | `retrieve(signals=)` | Kết quả giống hệt khi không có `signals`; rank thô đúng thứ tự; không thêm lệnh `retrieve` |
| T10 | Nguồn lệch phiên bản | `IntegrityError` (là `ValueError`): C → `service_error` như cũ; deep của K0 → ném lại |

Nhóm P: policy. Gồm các ca M1–M13 của REVISION §8 cộng thêm.

| ID | Kịch bản | Kỳ vọng |
|---|---|---|
| P1 | L, không có trang | Không có stage `coverage`; `retrieval_stop="coverage_disabled"`; tối đa 5 chat |
| P2 | L với "trang N" chưa có trong evidence | Nhánh trang chạy y như C; sau đó không coverage |
| P3 | L, pool rỗng, không trang | `no_evidence`, 0 chat bổ sung |
| P4 | W12 | Không select hay coverage; context = `fused[:12]`; `settings.top_k` không đổi; chunk bị bỏ được ghi |
| P5 | W12 với trang N, khối trang vượt ngân sách | `dropped[reason=budget, page_requested=true]` |
| P6 | F ≡ phần fast của K0 | Cùng context và chuỗi lệnh gọi (trừ schema) |
| P7 | F′ trên mọi tổ hợp của bảng §5.2 | Đúng `coverage_state`; trường được trả ở cả nhánh `citation_rejected` |
| P8 | K0 confident‑wrong (`answered/full`, citation hợp lệ, nội dung sai) | **Chấp nhận** fast (`final_source=fast`); test ghi rõ đây là giới hạn đã biết, không phải lỗi |
| P9 | K0 partial → deep‑L đạt | Trả deep; chat = 1 + 3; embedding request = 1 + 2 khi bật memo |
| P10 | K0 partial → deep lỗi dịch vụ | fast với `degraded=true`, `deep_outcome=service_error` |
| P11 | K0 partial → deep insufficient | fast với `degraded=true` (OD‑4) |
| P12 | K0 insufficient → deep insufficient | `REFUSAL` |
| P13 | K0 fast lỗi dịch vụ | `service_error`, không leo thang |
| P14 | K0: fast bị từ chối citation, repair đạt nhưng là partial, deep bị từ chối citation | Deep **không** repair (`repairs == 1`); trả fast `degraded` |
| P15 | K0: fast bị từ chối citation, repair cũng hỏng, deep bị từ chối citation | `citation_rejected`, không văn bản; `repairs == 1` |
| P16 | K0 với `coverage` thiếu, lạ hoặc mâu thuẫn | Leo thang, `escalation_reason=coverage_invalid` |
| P17 | K0 với history | Rewrite đúng 1 lần; fast và deep cùng `effective_query`; tổng chat tối đa 6 |
| P18 | K0 với trang N | Fast và deep đều qua cơ chế trang chung; khi bật memo, embedding request ≤ 3 |
| P19 | K0‑L trường hợp xấu nhất | chat = 6 ≤ trần; vượt 9.000 token thì chỉ ghi `cap_flags`, không chặn |
| P20 | K0, pool rỗng, không trang | `no_evidence`; 0 chat bổ sung (1 nếu có rewrite) |
| P21 | `policy` kết hợp với rerank, neighbors hoặc `mode≠retry` | `ValueError` |
| P22 | Memo bật hoặc tắt với C | Kết quả giống nhau trên fake (vector tất định); chỉ số embedding request khác ở ca trang N |

Nhóm R, S, G: replay, thống kê, guard.

| ID | Kịch bản | Kỳ vọng |
|---|---|---|
| R1 | Với mỗi kịch bản P8–P16: `replay_k0(entry F′, entry L/W)` so với kết quả chạy K0 trên cùng fake | Khớp 100%, cả `final_source`, `status` và chi phí |
| R2 | Artifact thiếu trường | `replayable=false` |
| S1 | Mọi hiệu bằng hằng c | `lb5 = ub95 = c` |
| S2 | Một cụm 8 câu cùng hướng so với 8 cụm 1 câu | CI theo cụm rộng hơn |
| S3 | Ranh giới ±δ | Phân loại đúng 3 kết cục; seed cố định cho kết quả tái lập được |
| S4 | ID không khớp hoặc rỗng | `ValueError` |
| S5 | Trung bình 2 lượt trên mỗi câu | Số câu n không nhân đôi |
| G1 | Dataset giả vai trò `heldout`, thiếu `--freeze-id` | Từ chối |
| G2 | `heldout` với `--db` hoặc `--output` nằm trong ROOT | Từ chối |
| G3 | Dataset v2 có `split=test`, manifest gán `dev` | Chạy được; `protocol_role=dev` |
| G4 | Chưa có manifest, sha256 trùng v3 draft | `heldout_pending`, từ chối (test dùng file giả có hash được patch, không mở v3) |

---

## 8. Acceptance criteria của M0

| Mã | Tiêu chí | Cách kiểm |
|---|---|---|
| AC‑M0‑1 | Toàn bộ test cũ pass: **77 passed + 48 subtests** (baseline đo lúc review), không sửa file test cũ | Log pytest offline |
| AC‑M0‑2 | Golden CH1–CH9 sinh tại 5b0aa74, **không đổi** sau M0.2 và M0.3 | Diff golden = 0 |
| AC‑M0‑3 | T1–T10, P1–P22, R1–R2, S1–S5, G1–G4 pass, với socket bị chặn và API key rỗng | Log pytest |
| AC‑M0‑4 | Mọi kịch bản mock: số lần gọi fake client = số sự kiện ledger; 100% sự kiện có usage hoặc `missing_reason` | Kiểm trong test |
| AC‑M0‑5 | `pipeline_usage`, `usage`, `status`, `answer`, `citations` của C không đổi; chỉ thêm khóa mới | CH1–CH9 |
| AC‑M0‑6 | Trên mock, `replay_k0` khớp chạy thật 100% | R1 |
| AC‑M0‑7 | `app.py`, `storage.py`, `config.py`, `data/`, `runtime/` không đổi; hash DB bằng nhau; ruff sạch | `git diff --stat`, sha256 |
| AC‑M0‑8 | Không có lệnh gọi trả phí nào | Ledger thật rỗng; mạng bị chặn |
| AC‑M0‑9 | `RAG_M0_IMPLEMENTATION_REPORT.md` có diff, lệnh chạy, kết quả, độ lệch so với kế hoạch này và blocker còn lại | Review |

Đạt M0 **chưa** có nghĩa là được chạy trả phí. Gate trả phí cần thêm B1 phần dữ liệu (M1), B2, B3 và B4.

---

## 9. Owner decisions

### 9.1. Cần trước khi bắt đầu M0

| ID | Quyết định | Đề xuất |
|---|---|---|
| **OD‑1** | Phạm vi M0 = M0.1–M0.3 như §4; nhánh `research/m0` tạo từ `review-fixes@5b0aa74`; giữ `app.py` mặc định C | Duyệt |
| **OD‑2** | Cache: chỉ memo embedding theo lượt, dùng cho **mọi** policy kể cả C khi chạy thí nghiệm (mặc định tắt trong app). Hoãn cache đĩa, tái dùng vector corpus và cache RAM (M0.4) | Duyệt hoãn. Hệ quả: C_ref = C@5b0aa74 cộng memo, khác C gốc đúng một embedding request ở câu trang N. Độ trễ đo trên hạ tầng không cache, giống nhau cho mọi policy |
| **OD‑3** | Artifact dev (có văn bản câu trả lời) được lưu trong `experiments/`. Artifact và DB của held‑out đặt ở thư mục ngoài repo do chủ dự án chọn | Duyệt và chỉ định đường dẫn ở M1 |
| **OD‑4** | Semantics của K0 khi deep thất bại hoặc trả insufficient sau fast partial: trả fast với `degraded=true` | Duyệt (lý do ở A16) |
| **OD‑5** | Có commit 6 tài liệu kế hoạch (đang untracked) vào nhánh nghiên cứu làm provenance không | Đề xuất có, trừ khi có lý do riêng tư |

### 9.2. Cần trước E2 (M1). Giữ nguyên các mục D của Master, kèm bổ sung

- **D4 + B4:**
  - δ;
  - metric chính, theo một trong hai định nghĩa ở M‑9;
  - ngưỡng sàng lọc dev (M‑10);
  - phạm vi evidence của judge (M‑5, đề nghị `cited` cho **mọi** policy và chạy lại C);
  - quy tắc chạy lại lô khi lỗi hạ tầng.
- **D8 (có số liệu mới, chỉ từ metadata):**
  - **(A) Chia document‑disjoint hoàn toàn so với dev:**
    - v3‑dev = 59 câu thuộc 21 cụm có tài liệu đã thấy ở dev;
    - v3‑test = 79 câu, 62 cụm, phủ **13/17 môn**;
    - 4 môn it3040, it3070, it3080 và it3100 có mọi câu nằm trong cụm đã thấy, nên vắng mặt ở test.
  - **(B) Chia 35/65 phân tầng** theo cụm và môn, báo cáo riêng tầng "tài liệu đã thấy".
  - Tôi nghiêng về **(A)**: tuyên bố độc lập sạch, đổi lại mất 4 môn. Đằng nào cũng không đủ power cho NI với δ = 0,08 (cần khoảng 145–242 câu), nên khác biệt 79 so với khoảng 90 câu là nhỏ. Tập N bù phần độ phủ môn.
  - 18 câu không đáp án (1 câu/môn, it3090 có 2) đi theo cách chia của môn.
- **D2, D3/D9, D5, D6, D7:** như Master §10.

---

## 10. Bản sửa ngắn đề xuất cho Master Plan

1. **§3.1:** thay "Bounded deep L or W12" bằng "deep = đúng code của L/W12 độc lập, chạy trên pool dùng chung (`focused_retrieve(pool=…)` → `retry_context(coverage_check=False)`)". Thêm: "mọi policy dùng chung cơ chế trang N của C".
2. **§3, dòng trần:** thay "prompt tokens dự kiến 9.000" bằng "9.000 là soft cap chỉ ghi nhận trong MVP. C đã vượt ở 4/86 lượt dev (max 9.741)".
3. **§4 mục 5–6:** thay bằng "M0 chỉ có memo embedding theo lượt. Cache RAM, cache truy vấn trên đĩa và tái dùng vector corpus hoãn sau M0".
4. **§4, thêm mục 7:** "Guard held‑out: vai trò lấy từ manifest; chạy held‑out bắt buộc DB và output ngoài repo; chặn chạy khi chưa đóng băng (đường rò `save_run` → `runtime/app.sqlite3`, `experiments/`)".
5. **§4, danh sách file:** thay "`config.py` (version/limits)" bằng "`telemetry.py` (mới). `config.py` và `storage.py` không đổi, không migration".
6. **§6, E2:** thay "7 câu trang N" bằng "7 câu trang N (4 có đáp án, 3 không), chỉ mô tả".
7. **§7 (a):** thêm "qua sàng lọc nếu LB5 trên dev ≥ −δ; không qua thì ghi 'không qua sàng lọc'".
8. **§7, metric chính:** thêm định nghĩa vận hành (M‑9) và phạm vi evidence của judge (M‑5), khóa ở M1.
9. **§5, split:** thêm số liệu cụm (83 cụm, 6 câu đa tài liệu, 59 câu ở 21 cụm đã thấy) và phương án A/B.
10. **§3, chú thích:** "Ngân sách context 4.000 đo bằng cl100k; chi phí lấy từ usage của API".

---

## 11. Evidence index

**Code (`5b0aa74`):**
- `rag.py`:
  - `15-24` (prompt v2), `66-99` (`build_context`: cl100k tại `70`, bỏ chunk tại `84-88`, kiểm phiên bản tại `93-94`);
  - `120-175` (`request_json`), `178-254` (`generate_answer`), `294-319` (`pipeline_check`), `481-502` (select);
  - `505-530` (`focused_retrieve`: `516` pool rỗng, `530` `[:top_k]`);
  - `533-605` (`retry_context`: `549-550` regex trang, `558-560` nhánh trang và limit, `604` `fresh[:2]`);
  - `608-818` (`answer_question`: `682-692` rewrite, `754-796` repair, `806-808` bắt lỗi, `809-815` `pipeline_usage`, `817` `save_run`).
- `retrieval.py`: `130-183` (`embed_texts`), `307-339` (BM25 tie‑break), `342-357` (RRF ghi đè điểm), `470-550` (`retrieve`: `487-488` lọc trang, `limit=max(k,50)`).
- `evaluate.py`: `25-31`, `46` (judge đọc toàn bộ evidence), `200-411` (`grade_answers`; `232` lọc theo split), `426-442` (`paired_bootstrap`), `620-645` (provenance), `651` (DB mặc định), `723` (`independent`), `742` (output mặc định).
- `storage.py:467-482` (`save_run`).
- `config.py:11-40`.
- `app.py:563-573`.
- `tests/test_application.py:590-760` (cách mock: patch `request_json` theo chữ ký, đếm `retrieve.call_args_list`).

**Dữ liệu:**
- `experiments/20261130_answer_quality_focused_retrieval.json`: phân bố số chat của C; prompt token tối đa và số lượt > 9.000; select tối đa 4.270.
- `data/benchmark/*.json`, chỉ metadata: `split`, `independent`, `snapshot_id`, các câu trang N (4/3).
- v3: cụm theo `evidence_groups[].sha256` và `subject_ids`, không đọc câu hỏi.

**Lệnh và script, ngoài repo, chỉ đọc, không mạng:**
- pytest offline: `77 passed, 48 subtests passed in 22.69s`; `git status` không đổi.
- Script trong scratchpad:
  - `<scratchpad>\m0_caps.py` (số chat và token của C từ trace);
  - `<scratchpad>\m0_split.py` (cụm tài liệu v3 từ metadata).
  - `<scratchpad>` là thư mục tạm của phiên làm việc, ngoài repository; đường dẫn tuyệt đối được lược bỏ khi commit.

Không có số liệu nào đến từ nội dung held‑out hoặc từ lượt gọi API.
