# RAG FINAL RESEARCH REPORT — Selective Retrieval Escalation

**Ngày:** 01/12/2026 · **Nhánh:** `research/m0` · **Protocol:** LOCKED v1 · **Đóng băng:** `freeze-6ae00d2c83fda2f4`

Số liệu đầy đủ: `RAG_EXPERIMENT_RESULTS.md`. Kiến trúc: `RAG_FINAL_ARCHITECTURE.md`. Tái lập: `RAG_REPRODUCIBILITY_GUIDE.md`.

## Tóm tắt

Câu hỏi đặt ra: chatbot hỏi đáp học liệu có thể dùng policy truy xuất rẻ hơn policy hiện tại (C) mà không làm giảm độ đúng có căn cứ quá δ = 8 điểm phần trăm hay không.

**Trên tập phát triển (dev):**
- Hai policy tĩnh qua sàng lọc là L và W12.
- W12 rẻ nhất nên được khoá làm ứng viên.
- W12 giảm 65% prompt token và 40% độ trễ trung vị.
- Chênh lệch gc so với C là −1,0 pp.

**Trên tập giữ riêng (held‑out, 79 câu có đáp án, 62 cụm):**
- W12 vẫn giảm 65% prompt token và 46% độ trễ trung vị.
- gc của W12 là 85,4%, của C là 91,1%: Δ = −5,7 pp, khoảng một phía [LB5 −12,2; UB95 +0,7] pp.
- **Kết quả là inconclusive:** dữ liệu không đủ để kết luận W12 không kém hơn C, và cũng không đủ để kết luận W12 kém hơn C quá δ.
- p_d = 0,18, nên cần khoảng 172 câu có đáp án. Protocol đã công bố trước khả năng này (§8.3).

**Không tuyên bố thành công.** Ứng dụng giữ **C** làm policy mặc định.

**Phân loại kết quả:** held‑out là *exploratory, đã đăng ký trước* (DEC‑07). Mọi phát biểu về chất lượng là theo judge tự động `gpt-4o-mini`, chưa hiệu chuẩn với người (Phụ lục A).

## 1. Bối cảnh và câu hỏi nghiên cứu

C là đường ống hiện tại:
1. pool hybrid 20;
2. mở rộng 2 truy vấn và gộp RRF;
3. LLM chọn tối đa 5 đoạn;
4. tối đa 2 vòng bổ sung coverage.

C trả lời tốt nhưng tốn khoảng 6.000 prompt token và 10 s mỗi câu. Giả thuyết là phần lớn câu không cần toàn bộ đường ống. Cụ thể: bỏ coverage (L), bỏ cả bước chọn và lấy thẳng top‑12 (W12), hoặc trả lời nhanh trước rồi chỉ leo thang khi bộ sinh tự báo thiếu bằng chứng (K0).

| Mã | Câu hỏi | Trả lời |
|---|---|---|
| RQ1 | Có policy rẻ hơn mà không kém hơn C về gc không? | **Chưa kết luận được.** W12 rẻ hơn rõ rệt; NI trên held‑out là inconclusive (§3) |
| RQ2 | K0 thích ứng có tốt hơn đối chứng tĩnh tối ưu không? | **Không, trên dev.** K0_L và K0_W có gc thấp hơn L và W12, đồng thời trượt tiêu chí độ nhạy (§2.2) |
| RQ3 | Trường `coverage` tự báo có nhận ra ca thiếu bằng chứng không? | **Không đủ tin cậy:** độ nhạy 0,381 (16/42), CI [0,25; 0,53], ngưỡng 0,8 |
| RQ4 (phụ) | Việt–Anh ảnh hưởng truy xuất ra sao? | Mô tả: lỗi top‑5 tập trung ở câu có bằng chứng tiếng Anh; dense mạnh hơn BM25. Không suy diễn nhân quả |

## 2. Phương pháp

### 2.1. Benchmark (Phase 1)

- **Nguồn câu hỏi:** v3 gồm 156 câu do Claude soạn khi đọc chunk.
- **Kiểm chứng:** tự động bằng `auto-validation-v1.1` (DEC‑02, DEC‑09), không có người duyệt. Kết quả 156/156 accept.
- **Chia:** `document_disjoint` với seed 20261130. Dev có 66 câu; test (held‑out) có 90 câu, trong đó 79 có đáp án, 72 cụm.
- **Lưu trữ held‑out:** để ngoài workspace, chỉ truy cập qua Held‑out Guard theo `freeze_id`.
- **Không có tập N** do người viết (DEC‑06).

### 2.2. Thực nghiệm

1. **E1** (offline, 0 API) phân tích log truy xuất.
2. **M2‑c** chạy pilot kế toán.
3. **E2, E3, E5** chạy C, L, W12, F, F_v3 trên dev: 162 câu, 2 lượt mỗi policy.
4. **E6** dựng K0 bằng replay.
5. **Sàng lọc §7** chọn ứng viên rẻ nhất đạt cả ba điều kiện:
   - LB5 > −δ;
   - AC3: sai/không căn cứ ≤ C + 3 pp;
   - AC4: từ chối sai ≤ C + 5 pp.

   Riêng K0 phải thêm độ nhạy ≥ 0,8 và lỗi trên các câu được chấp nhận nhanh ≤ tham chiếu + 5 pp.
6. **Khoá ứng viên** một lần (`candidate_lock.json`), trước mọi lượt held‑out.
7. **M4:** chủ dự án tự chạy trong terminal riêng. C và W12, mỗi policy 2 lượt, thứ tự đối trọng. Agent chỉ nhận bản xuất chứa ID và số.

### 2.3. Phân tích

Bootstrap cụm cặp, 10.000 lần lấy mẫu, seed 20261130. Phân loại:
- **NI** nếu LB5 > −δ;
- **kém hơn** nếu UB95 < −δ;
- còn lại là **inconclusive**.

Thành công khi đạt cả NI, AC3, AC4 và AC5. AC2 về token và độ trễ là mục tiêu kỹ thuật, báo cáo riêng.

## 3. Kết quả chính

| | Dev: C | Dev: W12 | Held‑out: C | Held‑out: W12 |
|---|---:|---:|---:|---:|
| gc | 86,7% | 85,7% | 91,1% | 85,4% |
| Δ [LB5; UB95] | | −1,0 [−5,5; +3,1] | | **−5,7 [−12,2; +0,7]** |
| Sai/không căn cứ | 1,0% | 1,7% | 0 | 0 |
| Từ chối sai | 0 | 0,7% | 0,6% | 4,4% |
| Prompt token/lượt | 6.078 | 2.101 (−65%) | 6.418 | 2.231 (−65%) |
| p50 | 9,9 s | 5,9 s | 10,1 s | 5,5 s |
| p95 | 12,6 s | 8,7 s | 17,4 s | 26,2 s |

**Cách đọc theo §13 (inconclusive):**
- Dữ liệu không đủ để kết luận. Δ = −5,7 pp, [LB5 −12,2; UB95 +0,7], 62 cụm, p_d = 0,18.
- Không phát biểu W12 "không kém hơn" C, cũng không phát biểu W12 "kém hơn" C.

**Những điều quan sát được, không phải kết luận kiểm định:**
- **Ước lượng điểm xấu hơn so với dev:** −5,7 pp trên held‑out so với −1,0 pp trên dev. W12 thua 10 câu và thắng 4. Tỷ lệ sai hoặc không căn cứ của cả hai policy là 0. Vì vậy toàn bộ phần giảm gc đến từ việc **không trả lời**:
- phần lớn là W12 **từ chối nhiều hơn**: 4,4% so với 0,6%;
- phần còn lại là citation bị từ chối (2,2% so với 1,1%) và lỗi dịch vụ. Điều này khớp với E1, nơi W12 có context nhiều nhiễu.
- **An toàn (AC3) giữ nguyên:** không policy nào đưa ra câu trả lời sai hoặc không căn cứ trên held‑out.
- **AC4 đạt theo ước lượng điểm nhưng sát ngưỡng:** 4,43% so với giới hạn 5,63%. Cận trên Wilson là 8,9%.
- **Chi phí đạt mục tiêu ổn định:** token còn 35% so với C, p50 còn 54%.
- **p95 không đạt AC2:** đuôi tập trung ở lượt W12‑1, có 6 lượt trên 30 s dù chỉ có 1–2 request. Dạng này giống độ trễ phía provider hơn là chi phí của W12, nhưng chưa được kiểm chứng. Không chạy lại (§13.5).

## 4. Kết luận

1. **Policy mặc định giữ C.** Không ứng viên nào đạt tiêu chí thành công đã đăng ký trước.
2. **W12 là đánh đổi có đo lường, chưa phải thay thế đã kiểm chứng.**
   - Chi phí và độ trễ trung vị giảm khoảng một nửa đến hai phần ba.
   - Không thấy tăng câu trả lời sai.
   - Có dấu hiệu từ chối nhiều hơn.
   - Mức suy giảm gc thực sự có thể nằm trong khoảng từ +0,7 pp đến −12,2 pp.

   Nếu muốn dùng W12 làm chế độ tiết kiệm, phải ghi rõ giới hạn này.
3. **K0, tức leo thang dựa trên tín hiệu tự báo, không khả thi với bộ sinh hiện tại.** Tín hiệu `coverage` bỏ sót 62% ca thiếu bằng chứng.
4. **L là ứng viên chất lượng tốt nhất trên dev.** gc 89,1%, LB5 +0,6 pp, rẻ hơn C 35%. Theo luật chọn đã đăng ký, L không được đưa lên held‑out vì W12 rẻ hơn. Đây là giả thuyết cho vòng sau, không phải kết luận.

## 5. Giới hạn và sai lệch so với protocol

| Mã | Nội dung | Ảnh hưởng |
|---|---|---|
| L‑1 | v3 do Claude soạn và được kiểm chứng tự động, không có người duyệt | Held‑out chỉ là exploratory (DEC‑07) |
| L‑2 | Cô lập held‑out dựa trên quy trình (thư mục ngoài workspace, chủ dự án tự chạy, export chỉ ID và số), không phải môi trường cô lập kỹ thuật. Cùng một agent soạn v3 và tối ưu policy | Không tuyên bố test độc lập tuyệt đối |
| L‑3 | Không có tập N, không có tập challenge độc lập | Một quần thể duy nhất |
| Judge | `gpt-4o-mini` chấm cả grounded và correctness, chưa hiệu chuẩn với người, κ không đo được | Không tuyên bố NI về chất lượng giáo dục thực tế |
| Cỡ mẫu | 79 câu có đáp án, 62 cụm; cần khoảng 172 | Inconclusive là kết cục được dự báo trước |
| S‑1 | Sự cố E5: một tiến trình trùng ở lô F đầu, cộng một lô dang dở bị chạy lại. Khoảng 29 nghìn token vào nằm ngoài sổ, phần judge chưa xác minh | Không ảnh hưởng tệp kết quả. Độ trễ lô F đầu có thể bị nhiễu |
| S‑2 | Ứng dụng Streamlit của chủ dự án chạy song song trong E2–E5. Tải máy trong M4 không được kiểm soát | Độ trễ là đo thực tế, không phải điều kiện phòng thí nghiệm |
| S‑3 | DB nguồn đổi sha (`9ba3832a`) do dùng ứng dụng. Bản sao held‑out có sha `56adb402…` trùng bản sao dev, snapshot không đổi | Không ảnh hưởng dữ liệu truy xuất |
| S‑4 | 1 lỗi dịch vụ trên dev, 4 trên held‑out. Tất cả có lý do ghi trong ledger | Đều dưới ngưỡng dừng 5% |

## 6. Hướng tiếp theo (đề xuất, không thực hiện)

1. **Tăng cỡ held‑out.** Cần một tập mới khoảng 180 câu có đáp án hoặc hơn, phân tán qua nhiều cụm, do một đơn vị khác agent tối ưu soạn hoặc duyệt. Không tái dùng v3‑test, vì tập này đã được mở.
2. **Hiệu chuẩn judge với người** trên một mẫu câu (κ ≥ 0,6) trước khi phát biểu về chất lượng giáo dục.
3. **Thử L trên held‑out mới** làm ứng viên chất lượng, và thử W12 kèm biện pháp giảm từ chối sai.
4. **Kiểm tra đuôi độ trễ** với timeout và retry phía client trong điều kiện tải có kiểm soát.
5. **Dense đơn thuần so với hybrid:** E1 gợi ý dense tốt hơn trên v2. Cần thực nghiệm có đăng ký trước.
