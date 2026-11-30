# RESEARCH DECISIONS

Mỗi quyết định ghi: ngày, nội dung, căn cứ, người quyết.
- "Tự chủ" = Claude quyết theo uỷ quyền ngày 30/11/2026.
- "Chủ dự án" = cần chủ dự án quyết.

Thay đổi một quyết định đã khoá phải thêm dòng mới, không sửa dòng cũ.

| ID | Ngày | Quyết định | Căn cứ | Ai quyết |
|---|---|---|---|---|
| DEC-01 | 30/11 | API trả phí = 0 cho tới khi có ngân sách và quyền D6 | Mandate §Budget governance | Chủ dự án (ràng buộc) |
| DEC-02 | 30/11 | Thay người duyệt toàn bộ v3 bằng kiểm chứng tự động nhiều lớp `auto-validation-v1` (xem dưới). Không gọi đây là người duyệt | Mandate Phase 1 | Chủ dự án (yêu cầu) + Tự chủ (thiết kế) |
| DEC-03 | 30/11 | Không có reviewer LLM độc lập vì chưa có provider/ngân sách được cấp. Agreement giữa các reviewer tự động: không đo được, ghi là giới hạn | DEC-01 | Tự chủ |
| DEC-04 | 30/11 | Chia v3 theo phương án A `document_disjoint`, seed 20261130 | Test sạch nhất; M1 report §2.3 | Tự chủ (D8) |
| DEC-05 | 30/11 | δ = 0,08; chỉ số chính `gc` = answered ∧ grounded ∧ correct; judge `--judge-evidence cited` cho mọi policy; câu chữ prompt v3‑fast giữ nguyên `rag.SYSTEM_PROMPT_V3_FAST` | Protocol §4–§8 (đề xuất ở M1), chưa có kết quả nào được xem | Tự chủ (D4/M‑9/M‑5/D12); chủ dự án có thể sửa **trước** lô trả phí đầu tiên, ghi thành phụ lục |
| DEC-06 | 30/11 | Không có tập N do người viết. Không tự sinh tập "câu hỏi tự nhiên". Một "synthetic challenge set" chỉ được thêm nếu do một đơn vị **khác agent tối ưu policy** tạo ra (model hoặc người khác), qua manifest riêng, trước M4 | Mandate Phase 1; tính độc lập | Tự chủ |
| DEC-07 | 30/11 | Kết quả held‑out v3 được phân loại là **exploratory, đã đăng ký trước**, không phải confirmatory độc lập. Lý do: v3 do Claude soạn khi đọc chunk; được kiểm chứng tự động; cùng một agent có quyền đọc máy | Mandate Phase 4 | Tự chủ |
| DEC-08 | 30/11 | Đưa nội dung held‑out ra ngoài workspace: chuyển `data/benchmark/test_v3_draft.json` và `output/duyet_test_v3.html` vào `%USERPROFILE%\RAG_HELDOUT\` (không xoá; file vẫn còn trong lịch sử git cục bộ). Legacy guard dùng digest hằng số | Cô lập; không phá huỷ dữ liệu | Tự chủ |

## auto-validation-v1 (đăng ký trước khi chạy trên v3)

**Đầu ra:** chỉ ID, mã cờ và số. Không in nội dung câu hỏi.

**Hiệu chỉnh trước trên dev** (v2, debug, diagnostic, dialogue):
- Nếu một kiểm **cứng** loại > 10% câu dev vốn hợp lệ, được sửa kiểm đó **một lần**, ghi lý do, rồi khoá.
- Không sửa sau khi đã chạy trên v3.

### Kiểm cứng (trượt → quarantine, không vào benchmark)

| Mã | Kiểm |
|---|---|
| A1 | Schema (`benchmark.validate_dataset`) |
| A2 | Mọi nhãn bằng chứng: sha256 là phiên bản có trong snapshot đang hoạt động; file nguồn tồn tại và hash khớp |
| A3 | Mọi (sha, trang) có chunk trong snapshot |
| A4 | Mọi cụm `contains` (nếu có) xuất hiện trong chữ của trang đó, sau khi bỏ dấu, hoa/thường và khoảng trắng |
| A5 | Câu có đáp án: mỗi nhóm bằng chứng có ít nhất một trang thuộc môn trong phạm vi `subject_ids` của câu (nếu không, câu không truy xuất được vì lỗi phạm vi) |
| A6 | Câu có đáp án: độ phủ từ nội dung của đáp án mẫu trong chữ các trang bằng chứng ≥ 0,2. **Chỉ áp dụng khi đáp án và bằng chứng cùng ngôn ngữ**; khác ngôn ngữ thì thành cờ mềm `support_unchecked_crosslingual` |
| A7 | Câu không đáp án: không từ nào trong `absence_checked_terms` xuất hiện trong chữ của môn trong phạm vi. Nếu xuất hiện, có thể kho có đáp án nên quarantine; **không** tự coi là không có đáp án |
| A8 | Câu hỏi có ≥ 4 từ chữ cái |

### Cờ mềm (ghi lại, không loại)

| Cờ | Ý nghĩa |
|---|---|
| `deictic_reference` | Đại từ chỉ trỏ đứng đầu câu, không có lịch sử |
| `lexical_copy` | ≥ 80% 5‑gram từ của câu hỏi có trong trang bằng chứng |
| `answer_in_question` | ≥ 60% từ nội dung của đáp án có trong câu hỏi |
| `toc_like_evidence` | Trang bằng chứng giống mục lục |
| `near_duplicate_internal` | Gần trùng câu khác trong v3 |
| `near_duplicate_dev` | Gần trùng câu dev cũ (công cụ chia sẽ đưa sang dev) |
| `seen_document` | Dùng tài liệu đã xuất hiện ở dev |
| `support_unchecked_crosslingual` | Đáp án và bằng chứng khác ngôn ngữ, không kiểm được A6 |

### Quyết định và phân loại

- **Quyết định:** accept nếu không trượt kiểm cứng nào. `primary_eligible = (không có cờ deictic_reference)`.
- **Loại câu:** chỉ từ cấu trúc nhãn (single_fact / single_passage_multi_fact / multi_passage / unanswerable). `reasoning_multi_hop` không phát hiện được tự động nên ghi `unknown_reasoning`.
- **Không dùng hiệu năng của hệ thống RAG** (ví dụ gold có được truy xuất hay không) để lọc câu, vì làm vậy tạo thiên lệch chọn mẫu.

## Sửa đổi trước khi chạy trên v3

| ID | Ngày | Quyết định | Căn cứ | Ai quyết |
|---|---|---|---|---|
| DEC-09 | 30/11 | Nâng `auto-validation-v1` lên **v1.1**, hai thay đổi, đều chốt **trước** khi chạy trên v3: (1) A6 trượt nếu độ phủ unigram < 0,2 **hoặc** độ phủ bigram âm tiết < 0,05; (2) A6 chỉ áp khi ngôn ngữ của đáp án **trùng hẳn** ngôn ngữ bằng chứng, nếu không thì gắn cờ mềm `support_unchecked_crosslingual` | Hiệu chỉnh trên dev (96 câu). (1) Tiêm đáp án giả cùng ngôn ngữ: unigram một mình chỉ bắt 69/88; thêm bigram thì 0 câu hợp lệ trượt và 83/83 đáp án giả bị bắt. (2) Dev T2 (đáp án tiếng Việt chứa thuật ngữ Anh, gán "mixed"; bằng chứng tiếng Anh) là báo động giả. Kết quả: 0/96 dev trượt. Giới hạn: 17/96 câu dev khác ngôn ngữ không kiểm được A6 | Tự chủ |

## Gỡ blocker

| ID | Ngày | Quyết định | Căn cứ | Ai quyết |
|---|---|---|---|---|
| DEC-10 | 30/11 | Gỡ BL‑1 và BL‑2. D6 = cho phép gửi chunk học liệu và câu hỏi benchmark tới OpenAI (gpt‑4o‑mini, text‑embedding‑3‑small). Ngân sách: chủ dự án trả lời "bao nhiêu cũng được"; agent ghi trần an toàn 30M token (dự toán 10,7M) để runner vẫn tự dừng khi bất thường. Không đổi model, không chạy lại test vì kết quả xấu | Trả lời trực tiếp của chủ dự án | Chủ dự án |

## Kết thúc

| ID | Ngày | Quyết định | Căn cứ | Ai quyết |
|---|---|---|---|---|
| DEC-11 | 01/12 | Giữ **C** làm policy mặc định của ứng dụng. Không thay bằng W12. Không chạy lại M4, không đưa L lên v3‑test | M4: W12 − C = −5,7 pp [LB5 −12,2; UB95 +0,7], 62 cụm, inconclusive (§8.1); thiếu điều kiện thành công §8.1; §13.5 cấm chạy lại hoặc thêm lượt | Tự chủ, theo luật đã đăng ký trước |
| DEC-12 | 01/12 | Gỡ khỏi cây làm việc các tài liệu kế hoạch và hướng dẫn đã bị thay thế: `RAG_RESEARCH_PLAN_FOR_REVIEW/CRITIQUE/RESPONSE/REVISION.md`, `RAG_TECHNICAL_AUDIT.md`, `RAG_BENCHMARK_OWNER_GUIDE.md`, `RAG_M1_PREPARATION_REPORT.md`. Vẫn xem được bằng `git show 86d5b0a:<tên file>` | Chủ dự án yêu cầu "xoá hết các file không còn sử dụng đến"; giữ HTML báo cáo tiến độ theo yêu cầu | Chủ dự án |
| DEC-13 | 01/12 | Gom 16 tài liệu nghiên cứu từ thư mục gốc vào `research/`. Merge vào `main` bằng **một commit squash** và chỉ push `main`. Nhánh `research/m0` giữ cục bộ, không push, vì lịch sử của nó chứa bản nháp v3 có toàn bộ câu held‑out (`fe7c1d3`, DEC‑08). Các hash commit trong báo cáo (`fec65f6`, `c248518`, `86d5b0a`, …) chỉ tra được trên máy này | Chủ dự án yêu cầu push, merge main và "chỉ để khoảng 4 file"; ràng buộc không đưa held‑out vào repository | Chủ dự án + Tự chủ (cách merge) |
