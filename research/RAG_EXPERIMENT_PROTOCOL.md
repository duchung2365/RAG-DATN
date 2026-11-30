# RAG EXPERIMENT PROTOCOL — LOCKED v1 (đăng ký trước, 30/11/2026)

**Trạng thái: LOCKED v1.** Khoá theo uỷ quyền tự chủ ngày 30/11/2026. Thời điểm khoá:
- chưa có lượt chạy trả phí nào của E2–E7;
- chưa ai xem kết quả held‑out;
- benchmark đã được kiểm chứng và chia (Phụ lục A).

Các mục ghi **[CHỜ DUYỆT]** trong thân bài đã được chốt ở **Phụ lục A**. Phụ lục A có hiệu lực cao hơn thân bài.

Commit của tài liệu được ghi trong trường `note` của manifest đã đóng băng.

**Quy tắc sửa đổi:**
- Chủ dự án được sửa δ, chỉ số chính, phạm vi judge và câu chữ prompt v3 **trước lô trả phí đầu tiên**, bằng một phụ lục có ngày.
- Sau lô trả phí đầu tiên, mọi thay đổi ghi thành phụ lục kèm lý do.
- Thay đổi sau khi mở held‑out chỉ được báo cáo là phân tích khám phá, không thay kết luận chính.

**Căn cứ:** `RAG_MASTER_RESEARCH_PLAN.md`, `RAG_M0_READINESS.md` (M‑1…M‑10), `RAG_M0_IMPLEMENTATION_REPORT.md`.

**Hạ tầng:** nhánh `research/m0`; policy `POLICY_VERSION = m0-1`; công cụ benchmark `code/benchmark.py`.

---

## 1. Câu hỏi nghiên cứu

| Mã | Câu hỏi | Phân tích chính |
|---|---|---|
| RQ1 | Có policy nào giảm prompt token và độ trễ mà vẫn **không kém hơn** C về độ đúng có căn cứ không? | Kiểm định non‑inferiority trên held‑out (§8) |
| RQ2 | Policy thích ứng (K0) có tốt hơn đối chứng tĩnh đã tối ưu (L, W12) xét chất lượng và chi phí không? | Sàng lọc trên dev (§7); held‑out chỉ xác nhận ứng viên chính |
| RQ3 | Trường `coverage` tự báo của bộ sinh có nhận diện được ca thiếu bằng chứng không? | Độ nhạy, báo động giả, confident‑wrong trên dev (§4.3) |
| RQ4 (phụ) | Truy vấn Việt–Anh ảnh hưởng ra sao tới truy xuất lexical/dense? | Mô tả; E4 tùy chọn; không suy diễn nhân quả ngoài BM25 |

**Không thuộc phạm vi:** GraphRAG, agentic, fine‑tuning, đổi model hoặc provider, đổi corpus.

## 2. Dữ liệu và vai trò

| Tập | Vai trò trong manifest | Dùng để | Ghi chú |
|---|---|---|---|
| `test_independent.json` (v2, 32 câu) | `dev` | Phát triển, sàng lọc | Nhãn `split=test` trong file **không** có nghĩa là held‑out (M‑8) |
| `questions.json` (26), `rag_next_diagnostic.json` (30), `rag_next_dialogue.json` (8) | `dev` | Như trên | Diagnostic có 7 câu "trang N" (4 có đáp án, 3 không) |
| v3‑dev (sau duyệt và chia) | `dev` | Như trên; hiệu chuẩn judge | Theo §2.1 |
| v3‑test (sau duyệt và chia) | `heldout` | **Một lần** xác nhận | Lưu ngoài workspace |
| N (30–40 câu người viết) | `external_n` | Xác nhận, báo cáo riêng | Không bao giờ dùng để chỉnh |

### 2.1. Chia v3

Chia theo cụm liên thông bằng `benchmark.py split`:
- tài liệu dùng chung, câu đa tài liệu và câu gần trùng (Jaccard 5‑gram ký tự ≥ 0,6) nằm cùng cụm;
- câu không đáp án gom theo môn.

**[CHỜ DUYỆT D8]** Có hai phương án:

| Phương án | Cách chia | Ước tính trên bản nháp |
|---|---|---|
| **(A) `document_disjoint`** (đề xuất) | Mọi cụm có tài liệu đã xuất hiện ở dev cũ, hoặc gần trùng với câu dev cũ, vào v3‑dev | Khoảng 59 dev / 79 test, test phủ 13/17 môn. Số cuối phụ thuộc vào câu bị loại khi duyệt |
| **(B) `stratified`** | Phân tầng theo môn, tỷ lệ test 65%, seed cố định | Báo cáo riêng tầng "tài liệu đã thấy" |

Seed mặc định `20261130`. Báo cáo chia chỉ chứa ID, cụm và số đếm.

### 2.2. Tính đủ điều kiện

Một câu thuộc quần thể chính khi:
- đã được người duyệt và `primary_eligible=true`, nghĩa là `corpus_answerable ≠ uncertain` và câu rõ ràng;
- với chỉ số chính: câu có đáp án (`corpus_answerable ∈ {yes, partial}`).

Câu không đáp án chỉ dùng cho các chỉ số về từ chối.

## 3. Điều kiện cố định

| Tham số | Giá trị | Nguồn |
|---|---|---|
| Snapshot | `6916b5ee0f4f455e80e66145eae6f421`, chunks `672d8272…`, FAISS `645ef590…` | DB, manifest |
| Model sinh / judge | `gpt-4o-mini` / `gpt-4o-mini`, temperature 0 khi sinh ở retry/policy và khi chấm | `config.py`, `rag.py`, `evaluate.py` |
| Embedding | `text-embedding-3-small`, 1536 chiều | `retrieval.py` |
| Retrieval | Hybrid BM25 `vi-fold` + dense, RRF k=60; pool 20; `top_k` 5; context 4.000 (đơn vị cl100k) | `rag.py`, `config.py` |
| Policy | C (`C_ref`), L, W12, F, F_v3, K0_L, K0_W (`POLICIES`, `m0-1`) | `rag.py` |
| Prompt | v2 `grounded-json-v2`; v3‑fast (khác v2 đúng một dòng) **[CHỜ DUYỆT câu chữ dòng v3, D12]**; hash ghi trong provenance của mọi báo cáo | `evaluate.code_provenance` |
| Memo embedding | Bật cho **mọi** policy, kể cả C (`C_ref`); phạm vi một truy vấn | OD‑2 |
| Ngân sách mỗi truy vấn | Chat ≤ 6 và repair ≤ 1 (bắt buộc cho policy mới); embedding ≤ 4 và 9.000 prompt token chỉ ghi nhận | M‑2 |
| Lượt | 2 lượt/câu cho mỗi policy chính; đơn vị phân tích là **câu** | §8 |

`C_original` (đường mặc định của app) **không** chạy trong thí nghiệm. Mọi so sánh dùng `C_ref`.

## 4. Chỉ số

### 4.1. Chỉ số chính: độ đúng có căn cứ (grounded correctness)

Với mỗi lượt *r* của câu *q* có đáp án:

```
gc(q, r) = 1  nếu  status = "answered"
               và  judge_grounded.verdict = "grounded"
               và  judge_correctness.verdict = "correct"
         = 0  trong mọi trường hợp khác
```

"Mọi trường hợp khác" gồm: từ chối, `citation_rejected`, `service_error`, `budget_stop`, `partially_correct`, `partially_grounded`, và judge lỗi sau khi đã thử lại (§10).

Điểm của câu là `GC(q) = trung bình gc(q, r)` trên 2 lượt. Chỉ số chính của policy là trung bình `GC(q)` trên quần thể chính.

**Lý do dùng tổ hợp của hai judge:**
- judge grounded kiểm việc mỗi phát biểu được trích dẫn có trong đoạn tương ứng;
- judge correctness kiểm đúng ý so với đáp án tham khảo, không xét nguồn.

Yêu cầu cả hai là cách chấm bảo thủ. **[CHỜ DUYỆT M‑9]** Phương án thay thế là chỉ dùng verdict grounded. Dù chọn cách nào cũng phải chốt trước E2; cách còn lại được báo cáo như phân tích độ nhạy.

### 4.2. Chỉ số phụ và guardrail

| Nhóm | Chỉ số | Mẫu số |
|---|---|---|
| Chất lượng | `correct_rate` (chỉ correctness), `grounded_rate`, tỷ lệ một phần | Câu có đáp án |
| Guardrail AC3 | wrong/ungrounded = `answered` mà verdict `wrong_or_ungrounded` hoặc correctness `incorrect` | (a) mọi câu có đáp án; (b) câu `answered`. Báo cáo cả hai |
| Guardrail AC4 | Từ chối nhầm = từ chối ở câu có đáp án; recall từ chối ở câu không đáp án | Theo tập |
| Chi phí (online) | Chat input token (gồm cached; cached báo cáo riêng), output token, số chat request, embedding request/text/token, memo hit | Ledger `online`. Judge **không** tính |
| Độ trễ | p50 và p95 end‑to‑end, chỉ đo trên lượt chạy thật; xen kẽ thứ tự policy | Mọi câu |
| Độ tin cậy | Tỷ lệ `citation_rejected`, `service_error`, `budget_stop`, judge lỗi, usage thiếu | Mọi lượt |
| Truy xuất | `context_gold_coverage`, `fast_context_gold_coverage`, số chunk bị bỏ, `page_request.in_context` | Câu có đáp án |
| K0 | Tỷ lệ leo thang; deep cứu được (fast sai → cuối đúng); deep làm hỏng (fast đúng → cuối sai); tỷ lệ degraded | Câu có đáp án |

### 4.3. Tín hiệu tự báo (RQ3; F_v3 và K0)

- Quy ước: "trượt" là `fast_context_gold_coverage < 1` (proxy); "sai" là `gc = 0`.
- Các chỉ số:
  - P(leo thang | trượt), P(leo thang | đủ);
  - P(sai | chấp nhận fast), tính **trên đúng tập câu được chấp nhận fast**, và so với C trên **cùng** tập câu đó;
  - P(sai và chấp nhận fast) trên mọi câu;
  - tỷ lệ coverage không hợp lệ.
- Mọi tỷ lệ báo cáo kèm Wilson CI 95%. Mẫu số bằng 0 thì ghi N/A, không coi là đạt.

## 5. Judge, phạm vi evidence và hiệu chuẩn

- **Rubric:**
  - Grounded: `JUDGE_SYSTEM` cộng prompt chấm trong `evaluate._judge_prompt`.
  - Correctness: `CORRECTNESS_SYSTEM` (`reference-correctness-v1`).
  - Hash của cả hai ghi trong mỗi báo cáo. Không sửa rubric sau khi đăng ký.
- **Phạm vi evidence [CHỜ DUYỆT M‑5]:** đề xuất `--judge-evidence cited` (judge chỉ thấy các đoạn được trích dẫn) cho **mọi** policy. Lý do:
  - W12 đưa khoảng 12 đoạn vào context, C khoảng 5–7. Nếu judge thấy toàn bộ context thì cả nhiệm vụ chấm lẫn chi phí chấm đều khác nhau giữa các policy (gây nhiễu).
  - Groundedness chỉ cần các đoạn được trích dẫn.
  - Vì số liệu cũ dùng `all`, C phải chạy lại với rubric mới; số cũ không dùng để so.
- **Che policy:** prompt chấm không có tên policy hay cấu hình. Thứ tự chấm theo thứ tự câu, không theo policy.
- **Hiệu chuẩn, chỉ trên dev (sau E2/E3):**
  - Lấy khoảng 60 output dev, phân tầng theo policy × verdict. Ưu tiên các câu mà hai policy cho kết quả khác nhau (discordant).
  - Người chấm dùng cùng rubric, không thấy policy hay verdict của judge.
  - Báo cáo Cohen κ cho `gc`, tỷ lệ đồng ý, và bất đồng dương/âm.
  - κ ≥ 0,6 là ngưỡng sàng lọc, không bảo đảm validity.
  - Nếu κ < 0,6: chỉ được sửa rubric **trên dev, trước khi đóng băng**, rồi hiệu chuẩn lại. Nếu vẫn không đạt: dùng người chấm cho các cặp discordant trên held‑out (nếu đủ công), hoặc báo cáo giới hạn và **không tuyên bố NI**.

## 6. Thứ tự thực nghiệm (mỗi lô cần duyệt ngân sách riêng)

| Bước | Nội dung | Dữ liệu | Lượt | Điều kiện để chạy |
|---|---|---|---|---|
| M1 | Duyệt v3, chia, tập N, manifest, đóng băng; duyệt protocol | — | — | Chủ dự án |
| M2‑a | E1 retrieval‑only từ log cũ (0 API) | v2, debug | — | Sau M1 |
| M2‑b | E1 phần mới (expand + embedding cho tập dev mới) | Dev mới | 1 | Duyệt lô |
| M2‑c | **Pilot kế toán:** 10 câu dev × `C_ref`, kèm judge | Dev | 1 | Duyệt lô; đo usage và judge thật để cập nhật §9 |
| M3‑1 | E2: `C_ref` và L | Toàn dev | 2 | Sau pilot |
| M3‑2 | E3: W12 | Toàn dev | 2 | |
| M3‑3 | E5: F và F_v3 | Toàn dev | 2 | |
| M3‑4 | E6: replay K0_L, K0_W (0 API) | Dev | — | |
| M3‑5 | E7: K0 thật, khoảng 40 câu dev phân tầng (chọn mẫu **trước** khi xem output) | Dev | 1 | Chỉ khi có K0 qua sàng lọc replay |
| M3‑6 | Hiệu chuẩn judge (§5) | Dev | — | Công người |
| M3‑7 | Chọn ứng viên theo §7; đóng băng manifest ứng viên | — | — | |
| M4 | Held‑out: `C_ref` và ứng viên chính (cùng F/tĩnh tốt nhất nếu đã đăng ký và đủ ngân sách) | v3‑test, N | 2 | Chủ dự án tự chạy (§11) |

Không được thêm lượt, thêm policy hay đổi tham số sau khi xem kết quả held‑out.

## 7. Luật sàng lọc và chọn ứng viên trên dev

Ứng viên: {L, W12, K0_L, K0_W}. So với `C_ref` trên cùng các câu dev, dùng bootstrap cụm (§8.2). Một ứng viên **qua sàng lọc** khi đạt đồng thời:

1. **Chất lượng:** LB5 của Δ = GC(ứng viên) − GC(C_ref) **> −δ**. Không đạt thì ghi "không qua sàng lọc", **không** gọi là kém hơn (inferior).
2. **AC3:** wrong/ungrounded (ước lượng điểm) ≤ C + 0,03, với **cả hai** mẫu số.
3. **AC4:** từ chối nhầm ≤ C + 0,05.
4. **Riêng K0:**
   - P(leo thang | trượt) ≥ 0,8 (ước lượng điểm, kèm CI);
   - P(sai | chấp nhận fast) ≤ P_C(sai trên cùng tập câu) + 0,05;
   - E7 thật: độ khớp quyết định giữa replay và chạy thật ≥ 90%. Nếu thấp hơn: không dùng replay để chọn; phải chạy K0 thật trên dev (lô riêng) hoặc loại K0.

Trong các ứng viên qua sàng lọc, chọn ứng viên có **prompt token trung bình thấp nhất**. Nếu chênh lệch ≤ 5%, ưu tiên policy đơn giản hơn (tĩnh trước thích ứng; ít chat request hơn), rồi đến p95 thấp hơn.

Nếu không ứng viên nào qua sàng lọc: không chạy kiểm định NI trên held‑out, và báo cáo "không tìm được policy rẻ hơn mà đạt tiêu chí" (§13).

CI trên dev chỉ là công cụ sàng lọc sau khi đã chọn, **không phải bằng chứng suy luận**.

## 8. Kiểm định trên held‑out

### 8.1. Non‑inferiority

**δ = 0,08 [CHỜ DUYỆT D4].** Diễn giải: chấp nhận mất tối đa khoảng 8 câu đúng có căn cứ trên mỗi 100 câu. Nếu không có lý do giáo dục cho δ, phát biểu chính chuyển sang ước lượng Δ kèm CI; quyết định này phải chốt **trước** M4.

Với Δ = GC(ứng viên) − GC(C_ref):
- **NI** nếu LB5 > −δ;
- **kém hơn** nếu UB95 < −δ;
- còn lại là **inconclusive**.

Ở đây LB5 và UB95 là phân vị 5% và 95% của bootstrap; mỗi cận là cận một phía 95%. Kiểm thử ranh giới: `classify_noninferiority`, test S3.

Tuyên bố thành công khi đạt cả ba:
- NI;
- AC3 và AC4 trên held‑out (ước lượng điểm, báo kèm CI);
- AC5: mọi lệnh gọi có usage hoặc `missing_reason`.

AC2 (prompt token ≤ 50% C; p50 ≤ 60% C; p95 ≤ p95(C) + 1 s) là **mục tiêu kỹ thuật**, báo cáo riêng.

### 8.2. Bootstrap theo cụm

Dùng `evaluate.paired_cluster_bootstrap` với 10.000 lần lấy mẫu, seed `20261130`.
- **Cụm:** trường `cluster` mà công cụ chia ghi vào v3‑test. Tập N gom cụm bằng `benchmark.cluster_questions` (theo tài liệu bằng chứng).
- **Tầng:** v3‑test và N **[CHỜ DUYỆT D4: báo cáo riêng hay gộp]**. Nếu gộp, phải đăng ký trước trọng số theo số câu.
- **Báo cáo:** số câu, số cụm, Δ, LB5/UB95, CI hai phía, và bản bootstrap theo câu để kiểm độ nhạy.

### 8.3. Cỡ mẫu và khả năng inconclusive (công bố trước)

Công thức lập kế hoạch: n ≈ 6,19·p_d/δ², chưa tính design effect của cụm.

| Tỷ lệ câu cho kết quả khác nhau (p_d) | n cần với δ = 0,08 |
|---|---:|
| 0,15 | 145 |
| 0,25 | 242 |

Theo phương án A, v3‑test có khoảng 79 câu, cộng N khoảng 30–40 câu. **Rất có thể kết quả là inconclusive nếu p_d > 0,10.** Đây là kết cục hợp lệ và không được "cứu" bằng cách nới δ, thêm lượt hay đổi tập. p_d được cập nhật từ dev **trước** M4, chỉ để báo cáo khả năng.

## 9. Ước tính ngân sách (token; đơn giá do chủ dự án điền)

Đơn vị prompt token mỗi câu mỗi lượt, đo trên dev v2 ở các vòng trước:

| Hạng mục | Giá trị |
|---|---|
| C | 6.015 |
| L | ≈ 4.234 |
| W12 | ≈ 2.785 |
| F / F_v3 | ≈ 1.160 / 1.200 |
| Judge (grounded + correctness) | ≈ 1.650 với phạm vi `all`, chưa đo; ít hơn với `cited` |

Pilot M2‑c thay các số này bằng usage thật.

| Lô | Câu × lượt | Prompt token ước tính |
|---|---|---:|
| E1 phần mới | Khoảng 70 câu dev mới, expand + embedding | ≈ 0,03M (gồm khoảng 25k embedding) |
| Pilot M2‑c | 10 × 1 × C | ≈ 0,08M |
| E2 (C, L) | 160 × 2 × 2 policy | ≈ 4,3M |
| E3 (W12) | 160 × 2 | ≈ 1,4M |
| E5 (F, F_v3) | 160 × 2 × 2 | ≈ 1,8M |
| E7 (K0 thật) | 40 × 1 | ≈ 0,2M |
| **Dev tổng** | | **≈ 7,8M** |
| M4 (C + ứng viên) | ≈ 115 × 2 × 2 | ≈ 2,5–2,9M |
| **Toàn protocol** | | **≈ 10–11M** (thêm khoảng 1,5M nếu chạy cả F và tĩnh tốt nhất ở M4) |

**Chi phí** = Σ theo model [(input − cached) · p_in + cached · p_cached + output · p_out] + embedding · p_emb, tính trên mỗi triệu token và lấy từ ledger.
- Đơn giá **[CHỜ DUYỆT D1/D7]** phải xác minh tại thời điểm chạy.
- Không ghi đơn giá chưa xác minh vào protocol.
- Usage thiếu ghi là `unknown`, không quy về 0.

**Kiểm soát lô:**
- Mỗi lô có trần token = 1,2 × ước tính.
- Vượt trần, hoặc `service_error` > 5% lượt, thì dừng lô và xin duyệt lại.
- Không tự đổi provider hoặc model.

## 10. Xử lý lỗi

| Loại | Xử lý | Trong mẫu số chính |
|---|---|---|
| `service_error` (timeout, HTTP, JSON lỗi) | Sau khi lô xong, chạy lại **một vòng** chỉ các câu lỗi, cùng cấu hình, trong một lô riêng. Lưu cả lần lỗi | Còn lỗi sau vòng chạy lại thì tính `gc = 0` (intention‑to‑run). Báo cáo tỷ lệ lỗi theo policy |
| Judge lỗi | Thử lại tối đa 2 lần, cùng prompt | Còn lỗi thì tính `gc = 0` cho lượt đó. Kèm phân tích độ nhạy loại các lượt này |
| `citation_rejected`, `budget_stop` | Không chạy lại; đây là hành vi của policy | `gc = 0` |
| `IntegrityError` | **Dừng toàn chiến dịch.** Kiểm snapshot/hash; chỉ chạy lại khi khôi phục đúng hash trong manifest | Lô bị huỷ, báo cáo |
| Held‑out Guard từ chối | Không chạy. Sửa manifest/đường dẫn theo quy trình; không sửa guard để lách | — |
| Model hoặc API thay đổi giữa chừng | Dừng, báo cáo. Không trộn kết quả hai model | — |

## 11. Cô lập held‑out (guard theo protocol, **không phải sandbox bảo mật**)

1. **Thư mục:** file held‑out (v3‑test, N), trang duyệt, DB bản sao held‑out và artifact M4 nằm trong một thư mục **ngoài workspace** do chủ dự án chọn (ví dụ `%USERPROFILE%\RAG_HELDOUT\`). Công cụ từ chối ghi nội dung được bảo vệ vào trong repository.
2. **DB:**
   - Dev dùng `runtime/research/dev.sqlite3`, là bản sao tạo bằng `benchmark.py research-db`; DB ứng dụng không bị ghi.
   - Held‑out dùng một bản sao riêng ngoài workspace (`--role heldout`).
3. **Manifest:** `benchmark.py manifest` → chủ dự án duyệt → `freeze`. Manifest chỉ chứa hash, ID, vai trò và `question_sha256`.
   - Chưa đóng băng (`frozen=false`) thì không chạy được vai trò held‑out.
   - Chạy `preflight` trước **mọi** lượt nghiên cứu.
4. **Người chạy M4:** chủ dự án chạy `evaluate.py --research --role heldout --freeze-id …` **trong terminal của mình**, không qua coding agent. Agent chỉ nhận lại kết quả ở mức số liệu theo ID (không có văn bản câu hỏi hay câu trả lời) để tính thống kê, sau khi ứng viên đã khoá. Phân tích lỗi định tính trên held‑out do người làm.
5. **Rủi ro còn lại, công bố trung thực:**
   - Bản nháp v3 nằm trong lịch sử git cục bộ (commit `fe7c1d3`) và do Claude soạn khi đọc chunk. Vì vậy việc agent không đọc v3 dựa trên kỷ luật quy trình, không phải rào cản kỹ thuật.
   - Tập N do người viết là kiểm chứng độc lập thật sự.
   - Không push nhánh chứa bản nháp lên remote công khai.
   - Việc viết lại lịch sử git là quyết định của chủ dự án (§14).

## 12. Giới hạn của replay

Replay (`evaluate.replay_k0`):
- chỉ dùng để **sàng lọc**;
- chỉ dùng các cặp `replayable=true` (cùng snapshot, model, `policy_version`, lượt, effective query);
- pool lệch được báo cáo qua `pool_match` và `pool_overlap`;
- không mô phỏng độ trễ; độ trễ và chi phí thật chỉ lấy từ E7 và M4.

Thiếu trường thì không replay, không suy đoán.

## 13. Điều kiện dừng và báo cáo kết quả âm hoặc inconclusive

**Dừng khi gặp một trong các trường hợp:**
1. Pilot cho chi phí > 1,5 × ước tính. Tính lại §9 và xin duyệt.
2. Không ứng viên nào qua sàng lọc. Dừng trước M4; viết báo cáo âm.
3. κ < 0,6 và không đủ công chấm người. Không tuyên bố NI; chỉ báo cáo ước lượng.
4. Có `IntegrityError`, hoặc ngân sách đã duyệt cạn.
5. Sau M4: không chạy lại, không thêm lượt.

**Cách viết kết luận cho từng kết cục:**

| Kết cục | Được phép viết | Không được viết |
|---|---|---|
| NI và AC3/AC4 đạt | "Policy X không kém hơn C quá δ = … trên tập …, với chi phí …" | "Tương đương", "tốt hơn" (trừ khi LB5 > 0) |
| Inconclusive | "Dữ liệu không đủ để kết luận; Δ = … [LB5; UB95]", kèm số cụm và p_d | Bất kỳ khẳng định không kém hơn hay kém hơn nào |
| Inferior | "Policy X kém hơn C quá δ" | — |
| Không có ứng viên | "Trên dev, không policy rẻ hơn nào đạt tiêu chí sàng lọc", kèm bảng chỉ số dev | Kết luận về held‑out |

**Mọi báo cáo phải có:**
- tỷ lệ lỗi;
- chi phí theo ledger (judge tách riêng);
- số lượt và số cụm;
- các sai lệch so với protocol;
- commit, manifest và `freeze_id`.

## 14. Các mục chờ chủ dự án duyệt

| ID | Nội dung | Đề xuất |
|---|---|---|
| D4 | δ; báo cáo v3‑test và N riêng hay gộp | 0,08; báo cáo riêng, v3‑test là chính |
| M‑9 | Định nghĩa chỉ số chính | Tổ hợp hai judge (§4.1) |
| M‑5 | Phạm vi evidence của judge | `cited` cho mọi policy |
| D12 | Câu chữ dòng JSON của prompt v3‑fast | Giữ như `rag.SYSTEM_PROMPT_V3_FAST`, hoặc sửa trước E5 |
| D8 | Cách chia v3 | Phương án A (`document_disjoint`) |
| D1/D7 | Đơn giá, trần ngân sách từng lô | Chủ dự án điền |
| D6 | Quyền học liệu và gửi dữ liệu tới provider | Chủ dự án quyết |
| D3/D9 | Người duyệt, tập N | Chủ dự án và 1 người kiểm thứ hai |
| D13 (mới) | Rủi ro bản nháp v3 trong lịch sử git | Chấp nhận và công bố; không push công khai |

---

## Phụ lục A — Các lựa chọn đã khoá (v1, 30/11/2026)

| Mục | Giá trị khoá | Quyết định |
|---|---|---|
| D4 | δ = 0,08. v3‑test là quần thể chính; không có tập N | DEC-05, DEC-06 |
| M‑9 | Chỉ số chính `gc` = answered ∧ grounded ∧ correct; báo cáo verdict grounded riêng như phân tích độ nhạy | DEC-05 |
| M‑5 | `--judge-evidence cited` cho mọi policy; chạy lại C với rubric này | DEC-05 |
| D12 | Prompt v3‑fast = `rag.SYSTEM_PROMPT_V3_FAST` tại commit khoá (sha256 ghi trong provenance) | DEC-05 |
| D8 | Phương án A `document_disjoint`, seed 20261130 | DEC-04 |
| Kiểm chứng benchmark | Tự động `auto-validation-v1.1`, **không có người duyệt**; không có reviewer LLM độc lập | DEC-02, DEC-03, DEC-09 |
| Phân loại held‑out | **Exploratory, đã đăng ký trước**, không phải confirmatory độc lập | DEC-07 |
| Hiệu chuẩn judge (§5) | Không có người chấm. κ với người **không đo được**. Không tuyên bố NI về chất lượng giáo dục thực tế; NI chỉ là NI theo judge tự động | Mandate Phase 3 |

### Kết quả chuẩn bị benchmark

Chỉ ghi ID và số; chi tiết ở `experiments/20261130_v3_auto_validation.json` và `experiments/20261130_v3_split_report.json`.

**Kiểm chứng tự động v3:**
- 156/156 câu accept, 0 lỗi cứng.
- Cờ mềm: `seen_document` 56, `support_unchecked_crosslingual` 36 (không kiểm được hỗ trợ từ vựng), `answer_in_question` 4, `near_duplicate_internal` 2, `toc_like_evidence` 2.
- 0 câu gần trùng với dev cũ.

**Chia:**

| Phía | Câu | Có đáp án | Không đáp án | Cụm |
|---|---:|---:|---:|---:|
| v3‑dev (`data/benchmark/v3_dev.json`) | 66 | 59 | 7 | 27 |
| v3‑test (ngoài workspace) | 90 | 79 | 11 | 72 |

- 0 tài liệu của dev cũ nằm trong test; 0 tài liệu nằm ở cả hai phía; cụm lớn nhất 14 câu.
- Test phủ 13 môn; 4 môn (it3040, it3070, it3080, it3100) chỉ có ở dev.

**Lưu trữ held‑out:**
- `%USERPROFILE%\RAG_HELDOUT\` chứa: bản nháp v3, bản đã kiểm chứng, v3‑test, báo cáo chia, trang duyệt cũ.
- Đã bỏ bản nháp v3 khỏi cây làm việc của nhánh nghiên cứu (vẫn còn trong lịch sử git cục bộ).
- Legacy CLI chặn các file này theo sha256.

### Ảnh hưởng tới §8.3 (cỡ mẫu)

- 79 câu có đáp án ở v3‑test, không có N.
- Theo kế hoạch: NI với δ = 0,08 cần p_d ≲ 0,08.
- **Inconclusive là kết cục có khả năng cao** và được công bố trước.
