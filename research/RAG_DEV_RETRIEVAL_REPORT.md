# RAG DEV RETRIEVAL REPORT — E1 (offline, 0 API)

**Nguồn:**
- `experiments/20261130_e1_offline_retrieval.json`, sinh bởi `code/offline_analysis.py`;
- log sẵn có `20261129_retrieval_scope_and_bm25_analyzer.json` và `20261130_answer_quality_focused_retrieval.json`;
- BM25 `vi-fold` tính lại cục bộ.

**Điều kiện:** snapshot `6916b5ee…`; **chỉ dữ liệu dev** (v2, debug, diagnostic, dialogue, v3‑dev). Held‑out không được đọc.

**Đơn vị đo:** "độ phủ nhóm@k" là tỷ lệ nhóm bằng chứng bắt buộc có ít nhất một trang gold trong top‑k, lấy trung bình trên câu có đáp án.

**Kiểm chứng chéo:** BM25 tính lại cục bộ trên v2 cho @5 = 0,613, khớp đúng số đã log.

**Giới hạn:** cỡ mẫu nhỏ (25–59 câu mỗi tập); nhãn ở mức trang; kết quả chỉ mô tả, không phải kiểm định.

## 1. BM25, dense và hybrid (top‑10 đã log, cùng snapshot)

| Tập (câu có đáp án) | Phương pháp | @1 | @5 | @10 |
|---|---|---:|---:|---:|
| diagnostic (25) | BM25 | 0,60 | 0,82 | 0,86 |
| | dense | 0,70 | **0,96** | 0,96 |
| | hybrid (RRF) | **0,82** | 0,92 | 0,92 |
| test v2 (31, dev) | BM25 | 0,35 | 0,61 | 0,71 |
| | dense | **0,65** | **0,77** | **0,81** |
| | hybrid (RRF) | 0,52 | 0,74 | 0,74 |

- **BM25 và dense rất khác nhau.** Jaccard top‑5 trung bình là 0,35 (diagnostic) và 0,23 (v2). Gold ở @10 tìm được bởi: cả hai nhánh 22+22 câu, chỉ dense 2+3, không nhánh nào 1+6.
- **Không câu nào chỉ BM25 tìm được.** Trên v2, hybrid (RRF k=60) ở @5 và @10 **kém dense đơn thuần**.

  Đây là giả thuyết cho nghiên cứu sau, **không** đổi trong protocol đã khoá. Policy giữ hybrid để so được với C.

## 2. Lỗi truy xuất ban đầu (hybrid top‑5 không có gold)

| Tập | Lỗi / câu có đáp án | Theo ngôn ngữ bằng chứng của câu lỗi | Phân bố ngôn ngữ của toàn tập |
|---|---|---|---|
| diagnostic | 2/25 | en 2 | vi 19, en 6 |
| v2 | 8/31 | en 4, vi 2, mixed 2 | vi 18, en 8, mixed 5 |

**Tỷ lệ lỗi cao ở câu có bằng chứng tiếng Anh**: v2 lỗi 4/8 câu tiếng Anh, so với 2/18 câu tiếng Việt. Khớp với phân tích vòng 2.

## 3. Đóng góp của từng bước trong C (trace v2 ×2 lượt, debug ×1)

| Giai đoạn | v2 rep1 | v2 rep2 | debug |
|---|---:|---:|---:|
| Hybrid ban đầu @5 (context của F) | 0,742 | 0,742 | — |
| Sau expand + RRF, @5 | 0,774 | 0,774 | 0,95 |
| Sau expand + RRF, @12 (context của W12) | 0,871 | 0,871 | 1,00 |
| Sau expand + RRF, @20 | 0,968 | 0,968 | 1,00 |
| **Sau select, @5 (context của L)** | **0,968** | **0,968** | **1,00** |
| Coverage thêm trang gold | 0 câu | 0 câu | 0 câu |
| Tỷ lệ câu mà vòng coverage có thêm chunk | 0,61 | 0,58 | 0,70 |

Diễn giải ở mức mô tả:
- Expand chỉ tăng @5 thêm +0,03, nhưng đưa gold vào top‑20 (+0,13 so với pool 20 ban đầu là 0,839, theo REVISION §3.4).
- **Select là bước đóng góp lớn nhất ở @5** (+0,19).
- Coverage không thêm trang gold nào trên dev này, nhưng vẫn thêm chunk vào context ở 58–70% số câu, tức là tốn token (xem §5).
- Lưu ý: "không thêm trang gold" không chứng minh coverage vô ích với câu nhiều ý. v2/debug chủ yếu là câu một nhóm. Chỉ E2 mới trả lời được câu hỏi này.

## 4. Truy xuất theo trang ("trang N", diagnostic)

| Câu | Có đáp án | Gold đúng trang yêu cầu | BM25 thường @5 | BM25 lọc trang @5 |
|---|---|---|---:|---:|
| K01 | có | có | 0 | **0** (BM25 không thấy chunk nào khớp từ khóa trên trang 33) |
| K02, K06, B03 | có | có | 1 | 1 |
| K05, B04, B06 | không | — | — | — |

- Lọc trang bằng BM25 thất bại khi trang không chứa từ khóa của câu hỏi (K01).
- Trong C/L, nhánh trang dùng **hybrid**, nên nhánh dense vẫn trả các chunk của trang đó. Phân tích này chỉ chứng minh BM25 một mình là chưa đủ.
- Lọc trang trả về chunk từ 1–4 tài liệu, vì không giới hạn theo tài liệu (giới hạn M‑3 đã biết).

## 5. Token và nhiễu của context (đếm cl100k, đúng định dạng khối `[E#]` và ngân sách 4.000)

| Context | Trung vị token (v2) | Max | Độ phủ gold | Precision (tỷ lệ chunk là gold) | Chunk trùng bị bỏ | Bị bỏ vì ngân sách |
|---|---:|---:|---:|---:|---:|---:|
| F (hybrid top‑5) | 970 | 1.375 | 0,742 | 0,155 | 2 | 0 |
| L (select top‑5) | 875–894 | 1.341 | 0,968 | 0,229 | 1 | 0 |
| C (L + chunk coverage thêm, xấp xỉ) | 1.136 | 1.893–1.999 | 0,968 | 0,180 | 1–2 | 0 |
| W12 (fused top‑12) | 2.275 | 3.146 | 0,871 | **0,076** | 4–5 | 0 |

- Trên debug, W12 có trung vị 2.083 token, max 3.329, và 15 chunk trùng bị bỏ.
- Prompt hệ thống: v2 = 332 token, v3‑fast = 434 token (cl100k).

Hệ quả cho M3, ở mức **giả thuyết**:
- W12 có context gấp khoảng 2,5 lần L và 92% số chunk là nhiễu. Nguy cơ chính của nó là lỗi citation hoặc lạc ý, không phải thiếu gold.
- F rẻ nhất, nhưng thiếu gold ở khoảng 26% câu v2. Muốn K0 đạt thì self‑report phải bắt được các ca này (độ nhạy ≥ 0,8).
- Phần lớn token của C nằm ở **lệnh select (khoảng 2.900) và coverage (khoảng 1.750)**, không ở context sinh. Vì vậy L tiết kiệm được nhờ bỏ coverage; W12 và K0 tiết kiệm được nhờ bỏ select.

## 6. BM25 trên tất cả các tập dev (cục bộ)

| Tập | Có đáp án | @5 | @10 | @20 | @5 theo ngôn ngữ bằng chứng |
|---|---:|---:|---:|---:|---|
| v2 | 31 | 0,61 | 0,71 | 0,77 | vi 0,83 (18) · en 0,50 (8) · mixed 0,00 (5) |
| debug | 24 | 0,83 | 0,92 | 0,96 | vi 0,90 (20) · en 0,50 (4) |
| diagnostic | 25 | 0,82 | 0,86 | 0,92 | vi 0,97 (19) · en 0,33 (6) |
| dialogue | 8 | 0,63 | 0,63 | 0,75 | vi 0,83 (6) · en 0,00 (2) |
| **v3‑dev** | 59 | 0,80 | 0,81 | 0,90 | vi 0,87 (45) · en 0,54 (13) |

Theo loại câu ở v3‑dev (BM25 @5):

| Loại | Độ phủ | Số câu |
|---|---:|---:|
| `single_fact` | 0,83 | 29 |
| `single_passage_multi_fact` | 0,87 | 15 |
| `multi_passage` | **0,67** | 15 |

Câu nhiều đoạn khó hơn, đúng như dự kiến. Đây là nhóm có thể cần coverage, và E2 sẽ kiểm.

## 7. Việt–Anh, chỉ lexical (BM25, cùng câu hỏi, đổi truy vấn)

| Bằng chứng | n | Câu gốc: top‑5 / top‑20 | Từ khóa tiếng Việt do LLM viết | Truy vấn tiếng Anh do LLM viết |
|---|---:|---|---|---|
| en | 12 | 6 / 9 | 2 / 2 | **8 / 12** |
| vi | 34 | **29 / 31** | 23 / 31 | 9 / 13 |
| mixed | 5 | 0 / 3 | 1 / 3 | 3 / 3 |

- Truy vấn tiếng Anh giúp nhánh lexical khi bằng chứng là tiếng Anh, nhưng làm hại khi bằng chứng là tiếng Việt. Vì vậy cần giữ câu gốc trong RRF.
- Tác động lên nhánh dense **chưa đo**, vì cần API (E4, tùy chọn).

## 8. Kết luận E1 (mô tả, dev)

1. Select là thành phần truy xuất có giá trị nhất của C. Coverage không thêm gold trên dev hiện có nhưng vẫn tốn token. W12 thay select bằng context rộng hơn, đổi lại nhiều nhiễu hơn.
2. Nút thắt của bước truy xuất ban đầu là bằng chứng tiếng Anh và trang không có từ khóa trùng với câu hỏi.
3. Những câu hỏi chất lượng (độ đúng, citation, từ chối) **chỉ trả lời được bằng E2–E7**. Các thí nghiệm này cần ngân sách API và quyền D6 (BL‑1, BL‑2).
