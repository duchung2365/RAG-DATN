# MASTER RESEARCH PLAN — Selective Retrieval Escalation for Educational RAG

**Version:** 1.0 — proposed protocol, pending owner approval.  
**Date:** 2026-11-30.  
**Repository reference:** `5b0aa74`, snapshot `6916b5ee0f4f455e80e66145eae6f421` (as reported by Claude).  
**Status:** đồng thuận về hướng nghiên cứu; chưa chọn policy thắng; chưa cấp phép gọi API hoặc sửa code. Tài liệu này là đề xuất tổng hợp của ChatGPT, không phải xác nhận rằng Claude đã duyệt các sửa đổi cuối cùng.

## 1. Bối cảnh và mục tiêu

Kho hiện có 145 PDF, 17 môn có dữ liệu, 5.969 chunks, 874.698 tokens. Pipeline C hiện dùng hybrid BM25/FAISS/RRF, expand, select, coverage, generate và citation repair. Trên dev v2, C dùng trung bình 6.015 prompt tokens/câu, p50 khoảng 7,5 s; select chiếm 48,5%, coverage 29%. Có 23/31 câu có trang gold trong top-5 ban đầu; 8 câu còn lại baseline đúng 0/8, focused đúng 6/8. Đây là số liệu dev, không phải held-out; gold hit không chứng minh context đủ. (CRITIQUE §3.4–3.8; REVISION §1–3.)

Tên đề tài làm việc: **Nghiên cứu truy xuất bổ sung có chọn lọc nhằm nâng cao hiệu quả hệ thống RAG hỏi đáp học liệu đại học** (Selective Retrieval Escalation for Efficient Educational RAG). Tiếng Việt–Anh và kho học liệu hạn chế là bối cảnh, không tự động là tính mới khoa học. Giữ tên đề cương đã duyệt nếu người hướng dẫn không cho phép đổi.

RQ1: Có thể giảm lượng token và độ trễ mà vẫn duy trì chất lượng trả lời có căn cứ so với C không?
RQ2: Policy thích ứng có tốt hơn các đối chứng tĩnh đã tối ưu không?
RQ3: Tín hiệu tự báo của bộ sinh có nhận diện được các ca thiếu bằng chứng và các ca sai có thể sửa được không?
RQ4 (phụ): Query expansion Việt–Anh ảnh hưởng thế nào đến lexical/dense retrieval? Không suy diễn riêng tác động của ngôn ngữ khi thuật ngữ cũng thay đổi.

Đóng góp dự kiến: protocol thực nghiệm tái lập, phân tích lỗi, so sánh chất lượng–token–latency, và policy được lựa chọn nếu có lợi ích. Không tuyên bố thuật toán mới trước literature review. Đọc và kiểm chứng Adaptive-RAG, CRAG, Self-RAG, FLARE, Sufficient Context, selective prediction, LLM cascades, multilingual IR; ghi bảng khác biệt và giới hạn. Không mở rộng sang GraphRAG, Agentic, fine-tuning, hierarchy, knowledge tracing, multimodal, giảm corpus hay dashboard gap trong MVP.

## 2. Phản hồi cuối đối với REVISION §10.2

| Vấn đề | Quyết định |
|---|---|
| Luật chọn ứng viên | ACCEPT WITH CHANGES: chọn trên dev theo guardrails và chi phí; không dùng LB < -δ để kết luận inferior; phân biệt không đạt NI với kém hơn. |
| Ba kết cục NI / inferior / inconclusive | ACCEPT; chỉ tuyên bố NI khi cận dưới một phía vượt -δ, inferior khi cận trên dưới -δ. |
| Bootstrap theo tài liệu | ACCEPT WITH CHANGES: dùng nhóm liên thông document/family/near-duplicate cho multi-document; câu không đáp án có nhóm riêng; báo cáo theo tập. |
| Trần 6 chat, một repair | ACCEPT cho policy mới, kể cả rewrite; C phải giữ nguyên tham chiếu, ghi mọi vượt trần thay vì thay đổi C âm thầm. |
| T ở mức câu trả lời | ACCEPT DEFER: retrieval-only là đủ trong MVP, không khẳng định W thống trị T về chất lượng câu trả lời hay tiền. |
| Độ nhạy K0 ≥0,8 | ACCEPT như ngưỡng sàng lọc dev tạm thời, báo cáo CI, mẫu số và confident-wrong; không phải bảo đảm an toàn. |
| Coverage, W12/L | Quyết định bằng E2/E3, không bằng tranh luận. |
| Việt–Anh | Phân tích phụ; E4 optional. |

Các sửa lỗi logic cần Claude kiểm tra trước implementation:
- REVISION §7 X2 dùng LB < -δ để loại W vì “thua rõ” là sai diễn giải. LB < -δ chỉ là chưa chứng minh NI; có thể loại khỏi danh sách ứng viên theo luật sàng lọc nhưng không gọi inferior.
- X3 so P(sai|accepted_fast) với C+0,05 phải cùng mẫu câu accepted_fast; báo cáo thêm toàn tập. Không so các mẫu số khác nhau.
- X1 chênh hai câu multi_passage chỉ là cảnh báo thực dụng; không chứng minh coverage hữu ích/không hữu ích, không tự động thêm policy có điều kiện chưa thử.
- C phải giữ behavior cũ. Trần 6 chat và 9.000 prompt tokens không được tuyên bố chắc chắn không đổi C (C từng có tối đa 7 chat, chưa chứng minh trần token). Nếu muốn baseline có budget, đặt tên C_bounded riêng.
- Pool rỗng sau rewrite không thể là 0 chat toàn truy vấn: ghi 0 chat bổ sung; nếu không history mới là 0 chat. Không coi pool rỗng là bằng chứng corpus thiếu.
- Trang N: xác định constraint trang và document scope trước generation cho policy mới, giữ hành vi nhánh trang của L so với C cho ablation sạch; nếu thay đổi thứ tự thì đánh dấu biến thể và test riêng. Không vô tình mở rộng sai trang/môn. Không bỏ trang bắt buộc vì top-k/trần context mà không ghi lý do.
- F′ schema phải cấm answered/none; kiểm kiểu dữ liệu của missing; thiếu/mâu thuẫn -> invalid. Coverage tự báo không phải xác suất hay kiểm chứng ngữ nghĩa.
- W12 là điểm khởi đầu; context limit có thể ràng buộc trên câu mới dù chưa ràng buộc dev nhỏ. Ghi dropped chunks, không tăng budget tùy tiện.
- K0 replay phải dùng đúng effective query, initial pool, constraints, prompt/version và repair budget; nếu fast đã dùng repair, deep replay có repair không còn tương đương. Đánh dấu không replay được hoặc mô phỏng đầy đủ trace. Latency và tiền thực chỉ đo chạy thật.
- Không dùng cổng gán nhãn oracle ở inference. Lỗi service, citation và thiếu tri thức là trạng thái riêng.

## 3. Phạm vi policy

| ID | Pipeline | Vai trò |
|---|---|---|
| C | Focused + coverage hiện tại, prompt v2 | Tham chiếu đóng băng |
| L | C bỏ riêng LLM coverage, giữ page-specific retrieval và các phần còn lại | Ablation |
| W12 | initial hybrid + expand + fused top-12 + generate v2, không select/coverage | Đối chứng tĩnh rẻ |
| F | initial top-5 + generate kiểu retry v2 | Chẩn đoán |
| F′ | F với schema tự báo mới | Chẩn đoán |
| K0-L / K0-W | F′ rồi leo thang L/W khi cần | Ứng viên thích ứng |
| K1 | Cổng rule trước F′ | Optional, chỉ dev, không tự động nâng thành primary |
| T | Initial retrieval top-k rộng, không expand | Retrieval-only |

Giữ model, snapshot, scope, temperature=0, history input, context cap 4.000, rubric, citation format nhất quán khi có thể; mọi khác biệt bắt buộc ghi rõ. Không dùng baseline cũ khác prompt/temperature/partial/repair để gán lợi ích cho một thành phần. C giữ semantics nguyên bản, instrumentation không được đổi hành vi. So sánh candidate có trần với C nguyên bản là so sánh system-level, không gọi là ablation thuần nếu trần gây khác biệt.

### 3.1 K0 conceptual flow

```mermaid
flowchart TD
 Q[Question and scope] --> R[Rewrite if history requires it]
 R --> P[Initial hybrid pool k20]
 P --> F[Fast generation with coverage field]
 F --> V{Valid citation and full coverage?}
 V -->|Yes| A[Accept fast]
 V -->|No| D[Bounded deep L or W12]
 D --> O[Valid deep answer or degraded partial or refusal]
 A --> G[Ledger and evaluation artifact]
 O --> G
```

Các nhánh error/empty pool/page constraint/repair xem pseudocode và tests dưới đây. Deep không dùng bản nháp fast trong K0; K2 dùng missing làm truy vấn là ngoài MVP.

```python
# Conceptual; adapt interfaces to repository, not a drop-in implementation.
q = resolve_history_once_if_needed(query, scope, budget)
pool, signals = initial_pool(q, scope, k=20)
if not pool and not explicit_page_constraint:
    return no_evidence()  # zero additional chat, not proof of corpus absence
fast_context = build_fast_context(pool, page_constraint, budget)
fast = generate_v3_fast(q, fast_context, budget)
if fast.service_error:
    return service_error()
fast = repair_if_allowed(fast, shared_budget=budget)
if fast.valid_citation and fast.status == 'answered' and fast.coverage == 'full':
    return fast
if not budget.can_deepen():
    return valid_partial_or_budget_stop(fast)
deep = deepen_using_same_pool(q, pool, scope, page_constraint, strategy, budget)
return validated_deep_or_degraded_partial(deep, fast, budget)
```

Không hiển thị bản nháp sai citation. Deep lỗi dịch vụ, lỗi citation, thiếu evidence và hết ngân sách phải có mã riêng; có thể trả fast partial hợp lệ với degraded=true, không gọi là đã kiểm chứng. Deep trả insufficient sau fast partial: quy tắc ưu tiên phải cố định (đề xuất giữ partial hợp lệ, gắn cảnh báo), đo riêng rủi ro; Claude cần xác nhận semantics trước chạy. Không suy đoán status full chứng minh correctness. Không speculative expansion trong K0.

Schema `grounded-json-v3-fast`:
```json
{"status":"answered","coverage":"partial","missing":["ý chưa đủ bằng chứng"],"answer":"... [E1]"}
```
- answered/full: missing=[]; answered/partial: missing là danh sách chuỗi không rỗng; insufficient_evidence/none: không chấp nhận văn bản đáp án không căn cứ. Các tổ hợp khác invalid. Log trường thô và trạng thái validate; không hiển thị missing như sự thật.
- Repair tối đa 1 lần cho toàn truy vấn; nếu đã dùng ở fast, deep không repair. Không retry vô hạn. Trần candidate chat 6, embedding texts 4, prompt tokens dự kiến 9.000 (đề xuất). Tách HTTP requests và số texts; batch không giảm token. Preflight theo số token ước lượng, max output và ngân sách còn lại; ghi nhận overshoot thực tế/usage thiếu; không quảng cáo hard token cap nếu provider accounting không bảo đảm.

## 4. M0 — Hạ tầng đo và baseline (zero paid API)

1. Pin commit/snapshot/hash/config; tạo branch nghiên cứu riêng, giữ UI mặc định C.
2. Ledger từng call: run_id, call_id, stage, kind, provider, model, prompt/policy version, start/end/latency, status, usage input/cached/output/embedding, missing_reason, retry/repair; ghi khi parse lỗi sau response. Tách online/eval/offline. Cached input là tập con input, không cộng hai lần. Không log credentials hoặc dữ liệu người dùng nhạy cảm.
3. Eval artifact lưu answer, citations (chunk + page + checksum), context IDs, raw ranks trước RRF, pool, query variants, selected IDs, dropped chunks, scope/history, status, coverage, escalation_reason, judge rubric/version, source/code hash. Lưu prompt hash hoặc prompt có kiểm soát truy cập, đủ replay; không bắt buộc lưu toàn bộ học liệu trong report công khai.
4. Verify `usage` cuối vs `pipeline_usage` toàn luồng; ghi judge/rerank/embedding. Nếu unknown không quy 0. Kiểm failure billing và provider cache.
5. Cache RAM chunks/index theo snapshot + hash, đo RAM và cold/warm. Bảo đảm snapshot bất biến, invalidation/atomic swap; không bỏ integrity checks nếu chưa có mô hình đe dọa phù hợp. Dùng chung optimization giữa các policy khi đo latency hoặc báo cáo riêng.
6. Query embedding cache exact API input + provider/model/revision/dims/schema; corpus vector cache theo hash chính xác của embedding input + cùng metadata; không theo chunk_id. Không publish snapshot mới trong thí nghiệm chính. Cache isolation/privacy; không cache answer giữa dev/test hay policy. Tái dùng vector cũ chỉ sau kiểm chứng manifest và integrity.

Files dự kiến: `retrieval.py` (signals, cache, usage), `rag.py` (policy, schema, shared budget), `evaluate.py` (artifact, judge usage, split checks), `config.py` (version/limits), `tests/`. Không ép tạo module mới. `storage.py` chỉ khi cần schema migration đã duyệt. `app.py` giữ mặc định và không public deployment.

Acceptance M0: toàn bộ tests cũ pass (77 + 48 subtests được báo cáo ở audit), mock tests mới pass; không network; ledger có event hoặc explicit missing_reason cho 100% calls; baseline mock regression không đổi; test source integrity, scope, cache invalidation, page N, empty/history, timeout, parse lỗi, confident-wrong, partial fallback, invalid coverage, citation repair toàn truy vấn, budget, no duplicate embed. Mock confident-wrong phải ghi nhận có thể lọt qua, không giả vờ đã giải quyết. Báo cáo diff, tests, commands và blockers. Không chạy paid eval nếu M0 chưa đạt.

## 5. M1 — Benchmark và bảo vệ held-out

- V2/debug/diagnostic/dialogue là dev, không gọi independent. V3 draft 156 câu, 138 có đáp án/18 không, do Claude sinh khi đọc chunk; human review bắt buộc. Tập N 30–40 câu do người viết từ đề cương/đề thi không nhìn chunks, gán nhãn sau. N báo cáo riêng và không dùng tuning. Không gửi nội dung test cho coding agent khi xây policy.
- Nhãn: corpus_answerable (yes/no/partial/uncertain), required facts, gold evidence groups (document checksum + PDF page + region/contains), question type, language, scope, single_passage_multi_fact/multi_passage/reasoning_multi_hop. Gold coverage là proxy, không phải nhãn đủ context tuyệt đối. Human audit discordant cases. Không gọi 77 câu nhiều nhóm là multi-hop.
- Split đề xuất 35/65 v3 theo nhóm liên thông tài liệu, family, near-duplicate; multi-document nối các tài liệu liên quan; câu không đáp án nhóm theo chủ đề/family nếu có, tránh giả lập độc lập. Stratify gần đúng theo môn/type, báo cáo phân bố và số cụm thực. Không đảm bảo tỷ lệ nếu nhóm lớn. Kiểm dev cũ overlap document; held-out có tài liệu đã thấy thì báo cáo riêng. Nếu không tạo được split không trùng nội dung, ghi giới hạn, không tuyên bố document-disjoint tuyệt đối. Cùng corpus được truy xuất ở cả hai split không phải leakage tự thân.
- Chủ dự án/người duyệt giữ test ngoài vùng Claude coding agent có thể đọc. Chỉ metadata/ID/hash cần thiết; lưu seed, manifest, checksum, rubric, snapshot và freeze. Người duyệt loại câu mơ hồ trước freeze, không loại vì policy trả lời sai. Test không dùng để chọn prompt/k/threshold.
- Judge: chấm blind policy labels, đánh giá factual correctness và grounding theo từng ý; đối chiếu người trên khoảng 60 outputs dev phân tầng, ưu tiên ca discordant. Cohen κ và agreement, positive/negative disagreement; ngưỡng κ 0,6 chỉ là screening, không bảo đảm validity. Nếu không đạt, human adjudication hoặc báo cáo giới hạn, không tuyên bố NI dựa trên judge chưa đáng tin. Quy trình chấm held-out khóa trước mở test. Công người dự kiến 15–20 giờ theo CRITIQUE, không phải bảo đảm.

## 6. M2/M3 — Thực nghiệm dev và điều kiện dừng

| ID | Nội dung | Điều kiện |
|---|---|---|
| E1 | Retrieval-only F/T/W/L, R@k, gold groups, token, dropped chunks, score agreement | Replay log cũ zero API trước; phần mới cần budget |
| E2 | C vs L, 2 lượt | Paired wins/losses, multi_passage, 7 câu trang N; nếu L kém ở nhóm nhiều đoạn, không tự động bỏ coverage |
| E3 | W12, 2 lượt | So với C/L; kiểm nhiễu, citation, context cap |
| E4 | Optional dense query gốc vs EN | Không ảnh hưởng primary; kiểm giả thuyết phụ |
| E5 | F vs F′, 2 lượt | Tách hiệu ứng prompt; đo self-report sensitivity, false escalation, confident-wrong, invalid coverage |
| E6 | Replay K0-L/K0-W | Sàng lọc, không dùng latency replay làm kết quả thực |
| E7 | Pilot K0 thật ~40 dev, 1 lượt | Nếu có ứng viên K0 qua screening; sample phân tầng, báo cáo phân bố tự nhiên hoặc trọng số; đo agreement/replay, latency, actual calls |

E7 chọn mẫu trước khi xem output pilot, không coi sample cân bằng đủ/trượt là tỷ lệ escalation thật của population. Nếu replay agreement <90% hoặc không đủ artifacts, không dùng replay để chọn cuối; chạy policy thật trên dev với ngân sách được duyệt hoặc loại K0. Nếu K0 gần W/L về chất lượng nhưng không giảm tài nguyên, chọn tĩnh. Nếu W12 không đạt guardrail, không đổi k sau mở test; W15 chỉ thử dev nếu được đăng ký và ngân sách đủ. Nếu T retrieval tốt hơn dự kiến, vẫn defer answer-level trừ thay đổi protocol trước test có lý do rõ.

K0 screening: P(escalation|fast gold_group_coverage<1) ≥0,8 (point estimate, CI kèm); P(sai|accepted_fast) không vượt C trên chính tập accepted_fast quá 0,05; báo cáo P(sai và accepted_fast) trên mọi câu, deep rescue rate và deep harm rate. Nếu mẫu số 0 -> N/A, không pass tự động. Độ nhạy không phải bảo đảm; cổng K1 tùy chọn chỉ nếu có thêm bằng chứng dev, không mở rộng classifier nhiều feature. Các tỷ lệ từ hai lượt phải phân tích theo câu, không coi lượt là mẫu độc lập.

## 7. Luật chọn policy và M4 held-out

Đăng ký trước E2: chọn policy rẻ nhất theo prompt token trung bình trong L/W12/K0-L/K0-W có (a) chất lượng trên dev đạt ngưỡng sàng lọc Δ và LB, (b) guardrails wrong/ungrounded và refusal, (c) K0 đạt §6 và chạy thật xác nhận. Với chi phí gần nhau, ưu tiên policy đơn giản hơn (đề xuất tie ≤5% token, rồi p95 thấp hơn). Nếu không có ứng viên, giữ C, báo cáo không tìm được cải tiến đạt tiêu chí; không tiến hành kiểm định C vs chính nó. Dev CI chỉ là screening, không phải inferential evidence sau selection.

Một ứng viên chính duy nhất được khóa trước mở test. Held-out chạy C và ứng viên chính thật, 2 lượt/câu; F và static tốt nhất chỉ nếu ngân sách cho phép và đã đăng ký trước, dedup nếu trùng ứng viên. Không thêm lượt vì kết quả không như mong muốn. Nếu lỗi hạ tầng, dùng chính sách retry toàn batch đã đăng ký, lưu cả lỗi; báo cáo intention-to-run và failure rate. Không bỏ câu service_error khỏi mẫu số chất lượng chính một cách tùy tiện.

Primary metric: tỷ lệ câu có đáp án được trả lời đúng hoàn toàn **và có căn cứ** (rubric khóa), trung bình hai lượt trên mỗi câu. Báo cáo correctness riêng để so với số liệu cũ. Câu partial không tính full success; no-answer đánh giá riêng. Secondary: tổng prompt tokens, end-to-end p50, p95 guardrail, wrong/ungrounded, false abstention, abstention recall, retrieval group coverage và cost/call count. Không đổi metric chính sau test.

- δ đề xuất 0,08 (8 điểm phần trăm tuyệt đối), cần chủ dự án và người hướng dẫn duyệt vì tương đương chấp nhận khoảng 8 câu đúng ít hơn trên 100 câu. Không tự chọn 0,10 để tăng power. Nếu không có lý do giáo dục thuyết phục, dùng estimation Δ+CI thay vì tuyên bố NI. Đề xuất primary v3-test, N external-style riêng; gộp chỉ nếu target mixture/weights đăng ký trước và có lý do. Cỡ mẫu nhỏ có thể inconclusive.
- Paired cluster bootstrap 10.000 lần, seed cố định, nhóm liên thông như §5; lấy trung bình hai lượt/câu, không nhân đôi n. Resample clusters giữ paired outcomes, statistic question-weighted; báo cáo số cụm, CI sensitivity với question bootstrap; câu không đáp án CI riêng. Nếu gộp tập thì stratify theo tập; nếu tài liệu chung tạo phụ thuộc xuyên tập thì xử lý cụm chung hoặc giữ riêng.
- LB=percentile 5%, UB=95% (mỗi cận một phía 95%). NI nếu LB > -δ; inferior nếu UB < -δ; còn lại inconclusive. Báo cáo cả 95% two-sided CI nếu cần, không nhầm hai cận trên là CI hai phía 95%. n≈6,19*p_d/δ² chỉ planning approximation khi hiệu thật gần 0, chưa tính cluster design effect và judge error; cập nhật sau pilot trước mở test. Không nới δ sau dev để cứu kết quả.
- AC2 mục tiêu prompt token ≤50% C, p50 ≤60% C, p95 ≤C+1s; đo cùng máy/config, randomize/interleave, warm/cold, cache policy, network conditions. Đây là engineering targets, không bảo đảm.
- AC3 wrong/ungrounded trên mọi câu và answered ≤C+0,03 (cùng mẫu số, CI). AC4 false abstention ≤C+0,05; abstention recall kèm CI, không tuyên bố equivalence từ mẫu nhỏ. AC5 mọi call có usage hoặc missing_reason. Báo cáo actual budget/service failures và citation error. Chỉ gọi thành công khi các tiêu chí đăng ký trước đạt; phân biệt mục tiêu chưa đạt và CI không đủ.

## 8. Ngân sách và quản trị dữ liệu

REVISION ước tính 10–13M prompt tokens cho toàn protocol (gồm judge), chưa đo giá thực tế. Không phải quota đã được phê duyệt. M0 không API; E1 cũ zero API; các phần mới cần dự toán call/token. Ưu tiên M0/M1, replay cũ, sau đó lô pilot nhỏ để đo judge và generation usage; mỗi lô cần duyệt trần tiền/token và stop rule; nếu ngân sách cạn dừng, không tự chuyển provider hay dùng model đắt hơn. Giảm số cấu hình/lượt trên dev nếu cần theo protocol cập nhật trước test, không giảm selectively theo kết quả test.

Cost = sum theo model [(input-cached)*p_in + cached*p_cached + output*p_out + embedding_tokens*p_emb], quy đổi đúng đơn vị triệu token; usage thiếu ghi unknown. Report chat HTTP calls, embedding requests/texts, judge, failed calls, cache hits riêng. Điểm hòa vốn K0 không history/repair: F′≈1200, D_L≈4234, D_W≈2785; K0-L rẻ hơn L nếu escalation<71,7%; K0-W rẻ hơn W nếu <56,9%. Chỉ là ước tính dev, không dự đoán giá thực. Không hardcode đơn giá chưa xác minh.

192/192 tài liệu được báo cáo chưa xác nhận usage_permission. Phải xác nhận quyền xử lý, gửi nội dung tới **bất kỳ provider nào kể cả OpenAI**, điều khoản retention, dữ liệu sinh viên và access control trước paid runs/public release; không coi provider đang dùng là đã được phép. Local audit với dữ liệu được phép vẫn khả thi. Không xuất raw học liệu hoặc thông tin sinh viên ra report công khai. UI loopback không phải auth.

## 9. Roadmap và deliverables

| Khối | Công việc | Deliverable / gate |
|---|---|---|
| M0 (tuần 1) | Instrumentation, mock, freeze C | `RAG_M0_IMPLEMENTATION_REPORT.md`, tests; zero API |
| M1 (tuần 1–2) | Human validation, split, literature review, preregistration | benchmark manifest, rubric, `RAG_EXPERIMENT_PROTOCOL.md`; owner approval |
| M2 (tuần 2–3) | Retrieval-only/replay, pilot accounting | `RAG_DEV_RETRIEVAL_REPORT.md`; budget gate |
| M3 (tuần 3–5) | Dev E2–E7, chọn policy | `RAG_DEV_EXPERIMENT_REPORT.md`, frozen candidate manifest |
| M4 (tuần 5–7) | Held-out one campaign, write results | `RAG_FINAL_EVALUATION.md`, reproducibility artifacts, recommendation |

Lịch 5–7 tuần là ước lượng. Ingestion spacing/PUA/OCR chỉ nhánh song song trên snapshot riêng, đo BM25 trước; không đổi corpus chính giữa các policy. Không triển khai graph/hierarchy hay thay UI default trước kết quả và quyết định owner. Nếu thời hạn đồ án ngắn, giữ C/L/W + F/F′ diagnostic, bỏ optional, báo cáo kết quả estimation nếu không đủ power.

## 10. Quyết định chủ dự án cần phê duyệt

| ID | Cần quyết | Đề xuất (chưa phê duyệt) |
|---|---|---|
| D1 | Model, đơn giá, mục tiêu | Giữ gpt-4o-mini hiện có, token/latency chính; xác nhận giá thực |
| D2 | Đề cương | Giữ truy xuất bổ sung, thêm 'có chọn lọc' nếu GVHD đồng ý |
| D3/D9 | Người duyệt và tập N | Chủ dự án + bạn học/GV; 30–40 câu tự nhiên |
| D4 | δ, primary population, guardrails | 0,08 nếu có căn cứ giáo dục; v3-test primary, N riêng; nếu không đủ power báo cáo inconclusive/estimation |
| D5 | UI default | Giữ C cho tới khi có kết quả và phê duyệt |
| D6 | Quyền học liệu/provider/privacy | Xác nhận trước gửi dữ liệu ra ngoài |
| D7 | Hạn đồ án, ngân sách | Chủ dự án ghi con số và deadline, duyệt từng lô |
| D8 | Split | 35/65 theo nhóm liên thông, không ép tỷ lệ nếu mất độc lập |

Không yêu cầu quyết định thuật toán thắng bây giờ. Không mặc định phê duyệt các con số trên.

## 11. Handoff cho Claude Code — bước tiếp theo

Đọc MASTER và REVISION, kiểm tra code tại HEAD hiện tại. Chỉ kiểm tra các sửa đổi logic §2, mapping M0 và tính khả thi của split/budget; không mở nội dung held-out. Xuất `RAG_M0_READINESS.md` gồm: accepted/modify/blocker cho từng điểm; file/function cần sửa; mock test plan; dự kiến schema migrations; baseline compatibility; những quyết định owner còn thiếu. Nếu có lỗi thiết kế nghiêm trọng, đề xuất patch protocol ngắn có bằng chứng. Không mở thêm vòng phản biện rộng.

Chưa sửa source, DB, config, dataset, index hoặc gọi API nếu user chưa cấp phép. Khi user duyệt M0, triển khai riêng M0 trên branch nghiên cứu, mock/offline, không mở test, không chạy paid eval; xuất implementation report và dừng tại gate. Không làm toàn roadmap trong một lần. Sau M0/M1 được nghiệm thu, xin duyệt ngân sách E1/E2 tương ứng.

## 12. Cơ sở và giới hạn

Nguồn nội bộ: `RAG_TECHNICAL_AUDIT.md`; `RAG_RESEARCH_PLAN_FOR_REVIEW.md`; `RAG_RESEARCH_PLAN_CRITIQUE.md` §§3,6–8; `RAG_RESEARCH_PLAN_RESPONSE.md` §§3,5–8; `RAG_RESEARCH_PLAN_REVISION.md` §§1–10, đặc biệt evidence index §11 (các file nguồn này đã gỡ khỏi cây làm việc ngày 01/12/2026, DEC‑12; xem bằng `git show 86d5b0a:<tên file>`). REVISION sửa các sai lệch audit trước; mọi số đo ở đây do Claude báo cáo, chưa được ChatGPT tái lập trên source code. Không có benchmark held-out đã chạy. Chưa xác minh giá API, novelty, quyền học liệu, RAM hay deadline. Protocol này thay thế các đề xuất cũ nếu mâu thuẫn, nhưng các thay đổi cuối của ChatGPT cần Claude kiểm tra kỹ thuật và chủ dự án phê duyệt. Không phải báo cáo kết quả nghiên cứu.
