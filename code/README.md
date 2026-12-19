# BÁO CÁO TIẾN ĐỘ VÀ HƯỚNG DẪN SỬ DỤNG

Ngày cập nhật tổng kết: **17/11/2026**; số liệu vận hành theo mốc công bố **16/11/2026**; benchmark lịch sử chốt **06/11/2026**; Word/PowerPoint **13/11/2026**, chưa cập nhật theo corpus mới.

## Sổ tay học liệu EduRAG — 14/12/2026

Giao diện cũ đặt tra cứu, thư viện và luyện tập ở các trang riêng. Luồng mới bắt đầu từ **Sổ tay theo môn**, với mỗi học phần trong danh mục tương ứng một sổ tay.

1. Mở sổ tay theo tên hoặc mã học phần. Khu **Nguồn** liệt kê các PDF đã công bố và cho phép giới hạn hỏi đáp vào những tài liệu đã chọn.
2. Gửi câu hỏi ở khu **Hỏi đáp** và mở ảnh trích dẫn để đối chiếu đúng trang PDF. Có thể tra cứu trên nhiều môn từ **Tất cả học liệu**.
3. Chọn tài liệu trong **Công cụ học** để mở thẳng phần tóm tắt, thẻ ghi nhớ hoặc tạo đề. Từ câu trả lời có bằng chứng, có thể tạo câu luyện tập và lưu câu trả lời AI vào ghi chú.

DB v4 lưu các cuộc trò chuyện mới theo sổ tay. Lịch sử trước lần cập nhật này vẫn nằm trong màn hình tra cứu chung. Ghi chú và hàng đợi ôn tập dùng chung toàn ứng dụng. Sổ tay dùng danh mục học phần hiện có. Nhập PDF, duyệt OCR và công bố tài liệu thực hiện trong **Quản lý**.

Thanh điều hướng bên trái có thể thu gọn thành một dải biểu tượng. Trên màn hình hẹp, dải biểu tượng là chế độ mặc định. Trang hỏi đáp gom lịch sử, nguồn và công cụ học vào một cột phụ. Sổ tay và Thư viện dùng lưới tự đổi số cột theo chiều rộng cửa sổ.

Chạy từ thư mục `code` bằng `.\.venv\Scripts\python.exe -m streamlit run app.py`.

## Nâng chất lượng trả lời và giao diện tra cứu — 30/11/2026

Nhánh `review-fixes`. DB, snapshot và nguồn không đổi; các phép đo chạy trên bản sao DB.

**Vai trò dữ liệu đổi:** test v2 đã được xem nhiều lần, nên ở bước này nó được dùng làm **tập phát triển**, cùng với debug/dev. Tập kiểm tra cuối sẽ là test v3 sau khi có người duyệt; v3 chưa được chấm và chưa ai xem số trên đó.

| Thay đổi | Nội dung |
|---|---|
| Tìm kiếm tập trung (`expand-select-v1`, mặc định ở `retry`/`verified`) | Lấy 20 ứng viên hybrid từ câu hỏi và từ 2 truy vấn do mô hình viết (từ khóa tiếng Việt, thuật ngữ tiếng Anh cho slide song ngữ), gộp bằng RRF, rồi mô hình chọn tối đa 5 đoạn trả lời trực tiếp và đặt lên đầu. ID chọn sai hoặc trùng bị bỏ. `evaluate.py --no-focus` để tắt |
| Sửa citation | Câu trả lời bị chặn vì citation có trạng thái riêng `citation_rejected`, không còn lẫn với lỗi dịch vụ. Chế độ `retry` viết lại một lần và được báo đúng quy tắc bị vi phạm. Văn bản bị chặn vẫn không được lưu |
| Prompt `grounded-json-v2` | Thêm yêu cầu nêu đủ các ý khi nguồn liệt kê nhiều ý |
| Sinh ổn định hơn | Ở `retry`/`verified`, câu trả lời sinh ở temperature 0 |
| Giao diện tra cứu | Câu hỏi hiện ngay kèm chỉ báo đang tìm, không tải lại trang. Nguồn hiện bằng ảnh thu nhỏ từng trang PDF; bấm vào mở đúng trang. Lượt chỉ tìm tài liệu ghi rõ và có nút "Trả lời câu này bằng AI". Ô nhắn tin chỉ có một viền mềm |

Độ đúng so với đáp án mẫu (gpt-4o-mini sinh và chấm), chế độ `retry`:

| Tập | Trước | Sau |
|---|---|---|
| test v2, 31 câu (nay là tập phát triển) | 19, 19 → **0,61** | 25, 27 → **0,84** |
| debug 20 câu | 0,85 | 0,90 |
| dev 4 câu | 0,75 | 1,00 |

- Trên test v2, so ghép cặp: **+0,23**, CI95 [0,10; 0,37]. Có 9 câu tốt lên và không câu nào kém đi. So với `baseline` cũ: +0,21, CI95 [0,05; 0,37].
- Grounded tăng từ 0,71 lên 0,94–0,97. Câu không có đáp án vẫn được từ chối đúng.
- Bóc tách từng phần (1 lượt): khi tắt tìm kiếm tập trung, độ đúng chỉ 0,65, xấp xỉ mức cũ. Phần lớn mức tăng đến từ tìm kiếm tập trung (+0,19, CI95 [0,05; 0,34]).
- Tỷ lệ tìm đúng trang (R@5) trên test v2: hybrid 0,742; chọn đoạn trên 20 ứng viên 0,839; thêm truy vấn mở rộng 0,968.
- Độ trễ trung vị tăng khoảng 2,5–3 giây (từ ~5 lên ~7,5 giây) vì thêm 2 lần gọi mô hình và 2 lần tìm kiếm.

Chi tiết: [experiments/20261130_answer_quality_focused_retrieval.json](../experiments/20261130_answer_quality_focused_retrieval.json).

## Sửa sau phản biện — 29/11/2026

Nhánh `review-fixes`. Không đổi DB, snapshot hay nguồn; mọi phép đo chạy trên bản sao DB.

| Việc | Thay đổi | Kiểm chứng |
|---|---|---|
| Mẫu số đánh giá | `grounded_rate`, `appropriate_refusal_rate` chia cho mọi câu của split; lượt lỗi, bị chặn, không chấm tính là thất bại. Tỷ lệ cũ giữ ở `*_of_graded` | Test cập nhật. Ví dụ test hybrid 25/11: 0,759 theo cách cũ, 0,71 theo cách mới |
| Khoảng tin cậy | Báo cáo có CI95 bootstrap (seed cố định) cho R@5, MRR, grounded/correct rate; có `paired_bootstrap` để so hai cấu hình trên cùng câu | Test |
| Tái lập | Mọi báo cáo `evaluate.py` ghi `git_head`, `git_dirty`, hash module | Test |
| Nguồn do AI viết | Đoạn `assistant_diagram_description`, `ocr_assistant_corrected` hiện cảnh báo "không phải nguyên văn"; OCR khác hiện chú thích | Test UI |
| Nhãn duyệt | Phân biệt "Đạt kiểm tra tự động" (142 tài liệu qua gate chữ native) với "Đã kiểm tra thủ công" | Test UI |
| Mạng | `.streamlit/config.toml` chỉ nghe 127.0.0.1 vì trang Quản lý chưa có đăng nhập | — |
| BM25 tiếng Việt | Analyzer mặc định `vi-fold`: câu không dấu so với văn bản bỏ dấu; câu có dấu giữ nguyên như cũ. `vi-bigram` là tùy chọn. Stopword đã thử và bỏ vì mất Q02 | Xem bảng dưới |
| Baseline đối chứng | `--mode long_context` (đưa cả môn vào prompt, không retrieval), `--mode closed_book` (không nguồn) và `--correctness` (chấm độ đúng theo đáp án, không xét citation) | Test; đã chạy trên test v2, xem bảng dưới |
| Bộ test mới | `data/benchmark/test_v3_draft.json`: 156 câu nháp (138 có đáp án, 18 không đáp án, 77 câu cần ≥2 nhóm bằng chứng, 4 câu liên môn) cho 17 môn | Nhãn kiểm bằng code. **Chưa được người duyệt, chưa xem số đo** |

R@5 trên test v2 (31 câu, CI95 khoảng ±0,15), đo một lần sau khi chọn `vi-fold` trên tập chẩn đoán:

| Điều kiện | BM25 cũ | BM25 `vi-fold` | Dense | Hybrid cũ | Hybrid `vi-fold` |
|---|---:|---:|---:|---:|---:|
| Có dấu, lọc môn | 0,613 | 0,613 | 0,774 | 0,742 | 0,742 |
| Có dấu, toàn kho | 0,548 | 0,548 | 0,677 | 0,710 | 0,710 |
| Không dấu, lọc môn | 0,484 | 0,613 | 0,484 | 0,419 | 0,516 |
| Không dấu, toàn kho | 0,290 | **0,548** | 0,387 | 0,323 | **0,516** |

Hai ô in đậm có chênh lệch ghép cặp với CI95 không chứa 0. Bỏ lọc môn làm giảm R@5 ở cả ba phương pháp: các số cũ chỉ đo khi đã lọc môn, nên cao hơn trải nghiệm mặc định của UI. Dense giảm mạnh khi câu không dấu. Chi tiết: [experiments/20261129_retrieval_scope_and_bm25_analyzer.json](../experiments/20261129_retrieval_scope_and_bm25_analyzer.json).

Độ đúng so với đáp án mẫu trên test v2 (31 câu có đáp án, gpt-4o-mini sinh và chấm, hybrid `vi-fold` cho RAG). Dừng ở 9/12 lượt vì máy hết RAM hai lần: `closed_book` 3 lượt, các chế độ còn lại 2 lượt:

| Cấu hình | Đúng từng lượt | Độ đúng TB | Grounded TB | Token prompt/lượt | Thời gian/lượt |
|---|---|---:|---:|---:|---:|
| `closed_book` (không tài liệu) | 9, 7, 7 | 0,25 | — | ~3 nghìn | 85 s |
| `long_context` (cả môn trong prompt) | 8, 8 | 0,26 | 0,35 | ~1,6 triệu | 1.184 s |
| RAG `baseline` | 21, 18 | **0,63** | 0,66 | ~29 nghìn | 166 s |
| RAG `retry` | 19, 19 | **0,61** | 0,73 | ~37 nghìn | 248 s |

So ghép cặp trên cùng 31 câu: RAG hơn `closed_book` khoảng +0,37 đến +0,38 và hơn `long_context` khoảng +0,35 đến +0,37, CI95 đều không chứa 0. `long_context` không hơn `closed_book` (+0,01, CI95 [−0,21; 0,24]): với khoảng 100k token, mô hình trả "không đủ bằng chứng" ở 18–19/31 câu. `retry` không hơn `baseline` (−0,02, CI95 [−0,13; 0,10]). Một số câu ghi `service_error` thực ra là câu trả lời bị chặn vì thiếu citation (2–4 câu/lượt RAG); chúng được tính là sai. Test v2 chỉ có 1 câu không đáp án, nên tỷ lệ từ chối đúng chưa có ý nghĩa. Chi tiết: [experiments/20261129_comparison_baselines_test_v2.json](../experiments/20261129_comparison_baselines_test_v2.json).

Còn mở (cập nhật 30/11):
- Duyệt bộ test v3, rồi đo lại trên đó. Đây sẽ là tập kiểm tra cuối.
- Judge chưa được đối chiếu với người chấm.
- Ingestion page-text vẫn dính chữ và còn ký tự PUA; sửa cần nạp lại corpus và embed lại.
- ~~`service_error` lẫn câu bị chặn vì citation~~ và ~~`retry` không sửa citation~~: đã sửa ngày 30/11, xem mục trên.

## Hỏi đáp tự động — 29/11/2026

Trong **Tra cứu**, chọn môn nếu muốn thu hẹp phạm vi và nhập câu hỏi. Khi **Trả lời bằng AI** bật, ứng dụng tự dùng Hybrid nếu có chỉ mục FAISS và khóa embedding. Khi thiếu một trong hai, ứng dụng tìm theo từ khóa. Khi tắt AI hoặc chưa có khóa sinh, ứng dụng tìm từ khóa và hiển thị các đoạn tìm được.

Luồng AI dùng tối đa bốn câu hỏi trước của cùng cuộc trò chuyện và phạm vi môn để làm rõ câu tiếp nối. Sau lần tìm đầu, nó kiểm tra xem đã đủ nguồn chưa và tìm thêm tối đa hai lần trong cùng snapshot. Nếu câu hỏi ghi rõ trang và lần đầu chưa tìm ra, lần tìm bổ sung có thể giới hạn vào trang đó. Câu trả lời kèm mã trích dẫn được chương trình đối chiếu với các đoạn nguồn. Bộ kiểm chứng nhận định riêng tiếp tục dùng trong thực nghiệm.

Lịch sử dùng để hiểu câu hỏi. Bằng chứng cho câu trả lời lấy từ snapshot học liệu đã chọn. Bộ kiểm tra khi hỏi thật chỉ nhận câu hỏi, câu trả lời và nguồn. Bộ chấm thực nghiệm mới nhận đáp án tham khảo.

Có thể chạy cấu hình AI mặc định trên kho có FAISS bằng `rag.py --generate --mode retry --method hybrid`. Thêm `--history` cho từng câu hỏi trước. `evaluate.py --answers` hỗ trợ `baseline`, `neighbors`, `retry` và `verified`, cùng tùy chọn `--history` cho bộ hội thoại và `--rerank-model` cho tập phát triển. Các chế độ dùng chung code tìm kiếm và kho học liệu. Xem [kế hoạch nâng cấp](../PLAN/RAG_NEXT_PLAN.html).

Trên bộ kiểm tra 32 câu, cấu hình mặc định đạt 23/31 câu có đáp án được AI chấm có căn cứ, ngang bản dùng bộ kiểm chứng riêng và hơn bản tìm một lần một câu. Độ trễ trung vị là 6,11 giây so với 7,72 giây của bản kiểm chứng. Trên bộ chẩn đoán, lần đo lại đạt 21/25 câu, so với 24/25 của lần đo trước. Câu phân loại Presto vẫn sai. [Kết quả đo lại](../experiments/20261125_rag_auto_selection.json) · [Các thử nghiệm trước](../experiments/20261125_rag_next_final.json).

## Bản trình bày dễ hiểu: đã làm được gì, còn thiếu gì? — 17/11/2026

### 1. Chúng ta đang xây dựng cái gì?

Chúng ta đang xây dựng một ứng dụng để người học hỏi kiến thức trong bài giảng của mình, thay vì phải tự mở nhiều PDF rồi tìm từng trang.

Ví dụ, người dùng chọn môn học và hỏi: “Compiler và interpreter khác nhau thế nào?”. Ứng dụng tìm những đoạn liên quan trong tài liệu của môn đó, đưa chúng cho AI viết câu trả lời, rồi hiển thị tài liệu và số trang để người dùng mở kiểm tra.

Cách làm “tìm tài liệu trước, dùng AI trả lời sau” được gọi là **RAG**. Thêm PDF vào kho không có nghĩa là huấn luyện lại AI; ta đang bổ sung nguồn mà ứng dụng có thể tìm và sử dụng khi trả lời.

**Hiện sản phẩm đã hỏi đáp được trên kho tài liệu đã xử lý. Việc chuẩn bị tài liệu khó để đưa vào kho vẫn cần nhiều bước đối chiếu.** Hai việc này có mức độ tự động hóa khác nhau.

### 2. Hiện có thể mở ứng dụng lên và làm những gì?

| Người sử dụng | Thao tác đang làm được |
|---|---|
| Người học | Chọn môn, gửi câu hỏi, bật/tắt trả lời AI, đọc câu trả lời, mở PDF ở trang liên quan, gửi góp ý |
| Người quản lý | Thêm tài liệu/môn, xem tài liệu đang chờ, kiểm tra chữ nhận dạng, sửa hoặc loại phần sai, duyệt rồi đưa vào tra cứu |

Giao diện đã có dạng chat, ô nhập ở dưới, danh sách cuộc trò chuyện và trang quản lý riêng. Ứng dụng đang chạy cục bộ, nghĩa là chạy trên máy của mình để dùng thử và trình diễn.

**Có giao diện chat chưa đồng nghĩa đã có khả năng nhớ ngữ cảnh hội thoại.** Hiện các tin nhắn cũ được hiển thị lại, nhưng phần trả lời vẫn xử lý từng câu hỏi độc lập. Ví dụ, sau câu “Compiler là gì?”, câu tiếp “Nó khác interpreter thế nào?” cần hệ thống hiểu “nó” là compiler. Khả năng dùng lượt trước để giải quyết câu tiếp như vậy chưa được triển khai đầy đủ. Lịch sử cũng chưa được khôi phục đầy đủ khi mất phiên mở ứng dụng.

### 3. Một PDF được biến thành nội dung tra cứu như thế nào?

Trước khi hỏi đáp, ứng dụng phải lấy được chữ trong PDF. Có ba tình huống:

| Tình huống | Cách lấy nội dung |
|---|---|
| PDF có chữ thật, thường bôi đen/sao chép được | Đọc trực tiếp lớp chữ có sẵn. Đây là “trích chữ native” |
| PDF là ảnh scan hoặc slide đã biến thành ảnh | Nhận dạng chữ từ ảnh bằng OCR |
| Một trang có cả chữ thật và hình chứa chữ | Giữ chữ đọc trực tiếp, bổ sung chữ nhận dạng từ phần ảnh |

**OCR cục bộ** nghĩa là nhận dạng chữ trên máy của mình. Hiện dùng Tesseract thông qua PyMuPDF/MuPDF, với bộ nhận dạng tiếng Việt và tiếng Anh lưu trên máy. Không gửi ảnh đến API OCR bên ngoài. Tuy nhiên, bước tạo dữ liệu tìm kiếm theo ý nghĩa và bước AI viết câu trả lời vẫn có sử dụng API; không phải toàn bộ ứng dụng đều chạy ngoại tuyến.

OCR chỉ cố chuyển hình ký tự thành chữ. Nó có thể nhầm chữ, mất dấu hoặc nhận sai ký hiệu. Đọc được chữ trong một sơ đồ cũng chưa chứng minh hiểu đúng mũi tên, quan hệ giữa các ô hoặc hàng/cột của bảng.

Sau khi lấy chữ, ứng dụng chia nội dung thành các đoạn nhỏ để tìm kiếm. Mỗi đoạn đi kèm tài liệu, trang và vị trí nguồn. Nội dung được duyệt và đưa vào kho tra cứu thì mới được dùng để trả lời.

Ở đây, **duyệt** là quyết định phần nội dung nào đủ điều kiện đưa vào tra cứu. **Công bố** là kích hoạt bản kho chứa nội dung đó để các câu hỏi mới có thể sử dụng.

### 4. Phần nào đang tự động, phần nào còn cần đối chiếu?

| Công việc | Mức tự động hiện tại |
|---|---|
| Đọc chữ có sẵn, chạy OCR khi phát hiện ảnh/nhiều nét vẽ, chia đoạn | Đã có chương trình thực hiện |
| Đánh dấu vùng OCR nghi vấn | Đã có quy tắc gợi ý, nhưng không bảo đảm bắt được mọi lỗi |
| Duyệt chữ có sẵn theo một số điều kiện kỹ thuật | Có cơ chế trong luồng nhập theo kế hoạch; không có nghĩa kiểm đúng mọi hình, bảng hoặc công thức |
| Tự duyệt đáng tin cậy nội dung OCR | Chưa có cơ chế hoàn thiện để dùng rộng rãi |
| Phục hồi ý nghĩa sơ đồ khó | KTLT/Presto có bước assistant xem ảnh, hiệu đính và viết mô tả riêng |
| Tìm đoạn liên quan và gọi AI trả lời sau khi người dùng gửi câu hỏi | Đã có |

Trong các lần vừa làm, “assistant đối chiếu” là quá trình mình dùng công cụ để xem ảnh nguồn, sửa nội dung và ghi quyết định nhận/loại. Người dùng không phải tự gõ lại từng vùng, nhưng **công việc đó chưa trở thành khả năng tự xử lý chung của ứng dụng khi nhận PDF mới**. Không được dùng kết quả này để tuyên bố OCR tự hiểu được mọi sơ đồ.

Ví dụ, thêm một tài liệu khó mới hiện vẫn có thể tạo nhiều vùng chờ kiểm tra. Đó là lý do hệ thống đã tự nhận dạng chữ nhưng chưa tự động hóa trọn vẹn việc nhập học liệu.

### 5. Kho hiện có bao nhiêu nội dung dùng được?

Số liệu theo lần công bố gần nhất ngày 16/11/2026:

| Số liệu | Hiểu như thế nào? |
|---|---|
| 19 môn được quản lý | Đã có trong danh mục của hệ thống |
| 17 môn có nội dung đang tra cứu | Các môn hiện có tài liệu đã đưa vào kho hoạt động |
| 192 tài liệu/version được đăng ký | Danh sách hệ thống đang quản lý; chưa phải tất cả đều dùng để trả lời |
| 145 PDF đang tra cứu | Đã được đưa vào bản kho hoạt động |
| 5.969 đoạn nội dung | Các phần nhỏ được tạo từ tài liệu để phục vụ tìm kiếm |
| 47 tài liệu chờ kiểm tra | Chưa được đưa vào kho hoạt động; không coi là nội dung chatbot đã sử dụng được |

Hai tài liệu vừa phục hồi là KTLT và Presto. Presto ở đây là bài giảng thuộc môn Big Data, nói về công cụ truy vấn dữ liệu bằng SQL.

| Tài liệu | Phần đã đưa vào tra cứu |
|---|---|
| KTLT | 75 đoạn ở 46 trang có nội dung |
| Presto | 51 đoạn ở 48 trang có nội dung |

Những con số này không có nghĩa mọi chi tiết trên mỗi trang đều đã được phục hồi. Có phần bìa, logo, nội dung mơ hồ hoặc bị cắt được loại rõ ràng. Chẳng hạn, câu SQL ở trang 42 Presto bị cắt trong ảnh nguồn; hệ thống không được tự đoán cho thành một câu đầy đủ rồi coi đó là nguyên văn tài liệu.

### 6. Câu trả lời AI được tạo ra thế nào, có phải chép nguyên văn không?

Sau khi nhận câu hỏi, ứng dụng tìm các đoạn tài liệu liên quan rồi đưa cho AI tổng hợp. AI có thể viết lại câu, ghép ý từ nhiều đoạn và thêm từ nối. Phần trả lời vì vậy thường không phải bản sao nguyên văn.

Các mã như `[E1]`, `[E2]` cho biết đoạn nào được dẫn làm nguồn. Người dùng mở phần Nguồn để đọc đoạn đó và mở PDF tương ứng.

**Có mã trích dẫn không tự bảo đảm mọi ý đều đúng.** Ví dụ, tài liệu nói “A và B có cách hoạt động khác nhau” mà AI viết “A luôn tốt hơn B” thì nhận định đó chưa được nguồn chứng minh, dù câu trả lời vẫn có thể gắn một mã nguồn hợp lệ. Kiểm tra sâu việc từng nhận định có được tài liệu hỗ trợ hay không vẫn là phần cần cải thiện.

Hệ thống đã có trường hợp từ chối khi thiếu căn cứ. Điều này là hành vi cần có, không phải lỗi cần khắc phục bằng cách buộc AI luôn trả lời.

### 7. Chúng ta đã chứng minh được những gì?

Hiện có ba loại kiểm tra khác nhau, không nên gộp thành một con số “độ chính xác”:

| Loại kiểm tra | Điều đã kiểm chứng | Điều chưa thể kết luận |
|---|---|---|
| Kiểm thử phần mềm | Lần gần nhất có 64 test +48 subtest đạt, kiểm các chức năng như lưu trạng thái, chat, duyệt và nguồn dữ liệu | Không có nghĩa AI trả lời đúng 100% |
| Đánh giá hỏi đáp trên bộ câu hỏi | Đã so sánh các cách tìm kiếm và chấm câu trả lời trên kho ở thời điểm trước | Không dùng nguyên điểm đó làm điểm của kho mới sau khi thêm KTLT/Presto |
| Thử trực tiếp KTLT/Presto | Đã có câu hỏi thật được trả lời kèm nguồn và câu thiếu căn cứ được từ chối | Vài câu thử đúng không đủ để kết luận toàn kho đều tốt |

Trong bộ đánh giá lịch sử ngày 06/11, kết quả câu trả lời được chấm có căn cứ là:

| Cách tìm tài liệu đưa cho AI | Kết quả trên 31 câu hỏi có thể trả lời |
|---|---:|
| Tìm theo từ khóa (BM25) | 19/31 |
| Tìm theo ý nghĩa (dense) | 21/31 |
| Kết hợp hai cách (hybrid) | 22/31 |

Phần chấm có sử dụng AI chấm theo tiêu chí và đối chiếu thủ công một số trường hợp, chưa phải toàn bộ được một nhóm người chấm độc lập. Các kết quả trên cần được trình bày cùng giới hạn này.

### 8. Còn thiếu gì, nói cụ thể bằng tình huống sử dụng?

**Thứ nhất, tài liệu mới vẫn có thể cần nhiều công đối chiếu.** Chúng ta chưa có cách tự quyết định đáng tin cậy rằng chữ OCR đã đúng để đưa vào kho. Bộ lọc hiện chỉ gợi ý vùng nghi vấn; vùng không bị đánh dấu vẫn có thể sai.

**Thứ hai, chưa hoàn thiện việc dùng ngay phần tốt của một tài liệu.** Ví dụ PDF có 50 trang, 45 trang đạt và 5 trang lỗi: hướng cần làm là cho hỏi trên 45 trang, ghi rõ phần còn thiếu và tiếp tục xử lý 5 trang kia. Hiện cơ chế giữ phần chưa chắc chắn riêng, đồng thời tự công bố phần đạt, chưa hoàn thiện. Đây là hướng đề xuất, chưa phải chức năng đã có.

**Thứ ba, chưa đo được rõ lợi ích tự động hóa.** Cần trả lời ba câu hỏi sau:

| Cần đo | Ý nghĩa và ví dụ |
|---|---|
| Giảm bao nhiêu công kiểm tra? | Đo thời gian và số vùng phải sửa. Ví dụ giả định trước cần 60 phút/file, sau còn 15 phút thì giảm 75%. Hiện chưa có số đo thực tế để công bố mức giảm như vậy |
| Máy cho qua nhầm bao nhiêu nội dung lỗi? | Lấy mẫu nội dung được tự chấp nhận, đối chiếu bản đúng, xem bao nhiêu phần vẫn sai. Đây là “tỷ lệ tự nạp sai”; vì OCR chưa được tự duyệt rộng rãi nên chưa có cơ sở tính đáng tin cậy, không thể nói bằng 0 |
| Kho mới trả lời tốt đến đâu? | Dùng bộ câu hỏi có câu trả lời và nguồn chuẩn để đánh giá sau khi thêm tài liệu. “Corpus mới” chỉ là cách gọi kho nội dung mới này; chưa đánh giá đầy đủ toàn kho sau khi thêm KTLT/Presto |

**Thứ tư, một số chức năng mở rộng chưa xong:**

| Cụm từ kỹ thuật | Nghĩa thực tế và phần chưa làm |
|---|---|
| Hỗ trợ Office | Nhập trực tiếp Word/PowerPoint và giữ nội dung phù hợp; luồng chính hiện vẫn là PDF |
| Tự nhận bố cục | Tự biết trang có một slide, bốn slide, nhiều cột, bảng hay sơ đồ và chọn cách đọc; hiện người nhập vẫn phải chọn kiểu bố cục |
| Xác thực | Có đăng nhập để biết ai đang dùng; chưa có hệ thống tài khoản hoàn chỉnh |
| Phân quyền | Người học chỉ tra cứu, người quản lý mới được sửa/duyệt/rút tài liệu; chưa có cơ chế kiểm soát quyền hoàn chỉnh |
| Triển khai nhiều người | Đưa ứng dụng lên máy chủ, phục vụ nhiều người đồng thời, giữ hội thoại riêng và kiểm soát truy cập; chưa hoàn thiện mức vận hành này |
| Tự cải tiến từ góp ý | Hệ thống nhận và duyệt góp ý được, nhưng chưa tự sửa phương pháp, đánh giá bản sửa và quyết định áp dụng |

Ngoài ra, quyền sử dụng học liệu chưa được xác nhận đầy đủ; cần xử lý trước khi chia sẻ hoặc phân phối rộng hơn.

### 9. Đầu ra nào đã có thể dùng cho đồ án?

| Đầu ra | Công dụng và vị trí |
|---|---|
| Ứng dụng và mã nguồn | Chạy thử, trình diễn và tiếp tục phát triển; mã trong `code/` |
| Kho dữ liệu đã xử lý | Nguồn gốc, chữ đã đọc, dữ liệu tìm kiếm, trạng thái và các bản kho đã công bố; trong `runtime/` |
| Bộ câu hỏi và kết quả thử nghiệm | So sánh phương pháp, tìm lỗi, kiểm chứng cải tiến; trong `data/benchmark/` và `experiments/` |
| Kế hoạch chính | [PROJECT_PLAN.md](../PLAN/PROJECT_PLAN.md) |
| Báo cáo Word | [Bản báo cáo biên tập](../output/Bao_cao_chi_tiet_RAG_20261113_bien_tap.docx) |
| Slide trình bày | [Bản trình bày chi tiết](../output/Bao_cao_tien_do_chi_tiet_20261113.pptx) |

Word và slide ngày 13/11 chưa cập nhật đầy đủ thay đổi mới về giao diện, OCR và kho tài liệu. Bản trình bày này dùng hồ sơ đã có để giải thích hiện trạng, không chạy lại hệ thống hoặc tạo thêm số đo.

### 10. Nâng lên “AI harness” thì phải thêm điều gì có ích?

Trong hướng đang bàn, **harness là bộ điều phối công việc cho AI**. Nó quản lý bước đang chạy, công cụ được phép dùng, kết quả kiểm tra, số lần thử lại và điều kiện dừng. Gắn tên harness hoặc thêm nhiều AI cùng chạy chưa tự tạo ra một hệ thống tốt hơn.

Với đồ án này, một nhiệm vụ cụ thể có thể là: “Thêm tài liệu mới và chuẩn bị để người học hỏi được”. Bộ điều phối được đề xuất sẽ:

1. Xem trang nào có chữ, trang nào là ảnh.
2. Chọn cách đọc phù hợp và lấy nội dung.
3. Kiểm tra; phần đọc kém thì thử lại bằng cách được phép, trong giới hạn số lần và chi phí.
4. Đưa phần đạt yêu cầu vào tra cứu, giữ phần chưa chắc chắn riêng.
5. Ghi lại đã làm gì, phần nào thất bại và cần người kiểm tra ở đâu.

Đây là năng lực chung ứng dụng cần tự thực hiện được trên tài liệu mới. Nó khác việc trong phiên làm việc vừa rồi mình chủ động chạy công cụ, xem ảnh và duyệt riêng KTLT/Presto. **Bộ điều phối như trên chưa được triển khai.** Muốn gọi đây là đóng góp đồ án, cần đo nó giảm bao nhiêu công, đưa nhầm bao nhiêu lỗi và có giữ được chất lượng hỏi đáp hay không.

Không phải mọi mục thiếu đều phải làm ngay. Hướng ưu tiên đang đề xuất là tự xử lý tài liệu mới và chỉ yêu cầu can thiệp ở phần có vấn đề; giữ hệ thống hỏi đáp hiện tại để so sánh trước/sau. Phạm vi cuối cùng vẫn cần đối chiếu yêu cầu của giảng viên, chưa thể kết luận đồ án thiếu hay đủ chỉ dựa vào tên “chatbot” hoặc “harness”.

### 11. Đoạn có thể dùng khi trình bày với giảng viên

“Em đã xây dựng ứng dụng hỏi đáp trên học liệu nhiều môn. Người học chọn môn, đặt câu hỏi, nhận câu trả lời do AI tổng hợp và mở lại trang tài liệu làm căn cứ. Kho đang hoạt động có 145 PDF thuộc 17 môn. Em cũng đã xây dựng phần quản lý tài liệu, nhận dạng chữ từ ảnh, lưu các bản kho và đánh giá một số phương pháp tìm kiếm.

Hạn chế chính là khi nhập tài liệu khó, hệ thống vẫn cần nhiều bước đối chiếu. Phần sơ đồ chưa được tự hiểu đầy đủ, giao diện chat chưa sử dụng ngữ cảnh nhiều lượt thật và việc có trích dẫn chưa bảo đảm từng ý đều đúng. Vì vậy, hướng em đề xuất là bổ sung bộ điều phối xử lý tài liệu: tự chọn cách đọc, kiểm tra, thử lại trong giới hạn và chỉ giữ phần có vấn đề để người dùng kiểm tra. Em sẽ đánh giá bằng thời gian can thiệp thủ công, tỷ lệ nội dung lỗi bị cho qua và chất lượng trả lời so với hệ thống hiện tại.”

---

## Presto đã được duyệt và đưa vào tra cứu (16/11/2026)

Đã xử lý `datamonhoc/BigData/4.6_presto_4.4m.pdf`, thuộc môn Big Data (`it4931`). OCR tự động chạy đủ 52 trang, tạo bản nháp 248 chunk với 221 vùng OCR (211 vùng bị đánh dấu). Bản thô còn nhận sai logo/chân trang và bỏ sót chữ trắng trên các ô màu, nên **không nạp nguyên bản thô hoặc tự duyệt theo số lượng chữ**. Đã đối chiếu ảnh đủ 52 trang, kết hợp 18 vùng chữ native với 33 mô tả sơ đồ/biểu đồ có nguồn. Các mô tả do assistant viết sau khi xem ảnh, gắn `assistant_diagram_description`; không coi là khả năng tự nhận quan hệ của engine OCR.

| Hiện trạng sau công bố Presto | Kết quả |
|---|---|
| Tài liệu toàn kho | **145 processed / 47 needs_review**, vẫn 192 version |
| Snapshot hoạt động | `6916b5ee0f4f455e80e66145eae6f421` (5 snapshot, giữ bản cũ) |
| Corpus hoạt động | **145 PDF / 5.969 chunk / 17 môn**, BM25 + dense FAISS + hybrid |
| Presto | **51 chunk / 48 trang có nội dung**, processed và đã vào snapshot |
| Embedding | Chỉ 51 đoạn mới / **4.929 token**; giữ nguyên theo ID toàn bộ 5.918 vector cũ |
| Kiểm tra sau dựng chỉ mục | Mọi chữ/vector cũ giữ được; độ lệch float32 lớn nhất `1,49e-8`; kết quả đầu truy vấn kiểm soát CSDL không đổi |

**Phạm vi nhận/loại:** loại trang 1/2 (bìa), 12 (ghép logo), 52 (kết thúc); loại logo/chân trang/nhiễu OCR. Phục hồi mô tả kiến trúc, bảy bước xử lý truy vấn, connector, planner/stage/task/split và so sánh MapReduce/Presto. Trang 20 giữ nguyên nội dung chú thích client nhận kết quả, không suy ra hướng trả dữ liệu từ mũi tên vẽ ngược chiều chú thích. Trang 42 chỉ nhận logical/distributed plan; không đoán phần điều kiện ON đã bị cắt để tạo câu SQL đầy đủ. Trang 48/49 đã đối chiếu nhãn số trên ảnh phóng to; các biểu đồ 45/46/47/50 chỉ nhận nhãn/cấu hình, không biến chiều cao cột không ghi số thành số liệu chính xác. Đây là nội dung bài giảng lịch sử, không phải phép đo mới hoặc đặc tả mọi phiên bản Presto hiện tại.

**Kiểm chứng:** validator nguồn/hash/offset và coverage đủ 52 quyết định đạt; thử import → duyệt → công bố trên DB sao chép trước, bốn truy vấn BM25 kiểm tra đều tìm đúng trang ở vị trí đầu. Hai lượt Hybrid + OpenAI trên snapshot thật: hỏi bước 6 Worker chạy task ở đâu → `answered`, dẫn trang 19 (run `fc472ceff628470c99c2301ef338e120`); yêu cầu chép đầy đủ SQL trang 42 → `insufficient_evidence` (run `37985f97a6674b1bb8fbb9fc212b82d3`). Đây là kiểm luồng và nguồn theo một file, không phải benchmark độc lập; không chạy lại hoặc cập nhật điểm benchmark cũ. Không thay code ứng dụng trong lần công bố này; bộ 64 test trước đó giữ nguyên, kiểm chứng mới là artifact/rehearsal/retrieval/generation nêu trên.

Đã backup trước khi nhập/công bố: `runtime/backups/state_before_presto_release_20261116.zip` (456.642.034 byte). PDF gốc và bản bất biến vẫn cùng SHA256 `27a90351a5b91841cfd11481c38caa61f6c712efcb3c62743371e6114b5eed39`; SQLite integrity đạt. [Hồ sơ công bố và run thật](../experiments/20261116_presto_release.json), [coverage/loại trừ](../runtime/ocr_trials/presto_20261116/artifact/coverage.json), [ghi chú nguồn](../runtime/ocr_trials/presto_20261116/artifact/source_notes.json). Để dùng: chọn môn Big Data ở thanh bên, bật Trả lời bằng AI rồi hỏi về Presto.

## Giao diện tra cứu và quản lý mới (16/11/2026)

Theo lựa chọn **mẫu 2** của người dùng, `app.py` chuyển sang phong cách [Aetheris của Backswitch](https://dribbble.com/shots/26538199-Aetheris-AI-chat-dashboard-esign): nền chuyển màu xanh/tím pastel, thanh bên sáng trong nhẹ, khối nội dung trắng bán trong, nút tím và biểu tượng trang trí bằng CSS. Không dùng ảnh mẫu làm nền hoặc tải tài nguyên thiết kế bên ngoài khi chạy. Theme trong `.streamlit/config.toml` dùng cùng bảng màu. Đây là áp dụng phong cách vào ứng dụng hiện có, không bổ sung các công cụ ảnh/video/code trong mẫu tham khảo.

Theo yêu cầu mới, trang tra cứu dùng bố cục chat cơ bản: tin nhắn người hỏi/trợ lý nối tiếp ở giữa, `st.chat_input` ở cuối trang (ngoài container để Streamlit cố định phía dưới). Toolbar ứng dụng phía trên hội thoại luôn hiển thị nút **Trả lời bằng AI** và cách tìm kiếm; chọn môn ở thanh bên. AI mặc định bật khi có khóa provider đã cấu hình, có thể tắt để chỉ tìm tài liệu; nếu thiếu khóa thì nút tắt/khóa và có trạng thái rõ, không ẩn tùy chọn. Dense/hybrid chỉ khả dụng khi có index và khóa embedding. Toolbar/menu Streamlit cũng được hiện lại bằng cách bỏ CSS ẩn và đặt `client.toolbarMode="auto"`. Có nút cuộc trò chuyện mới và danh sách 20 hội thoại gần đây trong phiên trình duyệt, mở lại không gọi backend lần nữa. Nguồn PDF nằm trong expander dưới từng câu trả lời; góp ý gắn riêng run ID để nhiều tin nhắn không trùng form. Thống kê thật ở thanh bên; câu hỏi gợi ý chỉ điền ô chat, không tự gửi. Giữ màu pastel, Segoe UI và các tab quản lý/OCR.

Lịch sử chat hiện lưu trong session Streamlit, chưa khôi phục sau khi mất phiên/khởi động lại. Mỗi câu hỏi vẫn được tra cứu độc lập bằng backend hiện có; chưa bổ sung cơ chế hiểu đại từ hoặc dùng các lượt trước làm ngữ cảnh. AppTest kiểm 2 lượt chat, tạo mới/mở lại, chuyển quản lý/tra cứu và góp ý đúng lượt, không sinh thêm query khi chỉ xem lịch sử; kiểm nút AI bật/tắt truyền đúng cờ generation bằng phản hồi giả lập, không gọi API trả phí. CSS có điều chỉnh màn hình hẹp, trạng thái focus và nền đặc khi yêu cầu giảm độ trong suốt; chưa kiểm trực quan trên Chrome.

Theo phản hồi về font và chữ dư: dùng Segoe UI có sẵn trên Windows (dự phòng Arial/sans-serif), tiêu đề đậm vừa, bỏ giãn chữ âm. Đã bỏ slogan sidebar, breadcrumb, lời chào và mô tả lặp ở đầu trang/ô tìm kiếm; chỉ giữ tiêu đề, nhãn chức năng, thống kê và thông báo cần cho thao tác. Kiểm lại 4 test Streamlit đạt và Ruff đạt; chưa kiểm trực quan trên Chrome.

Trang quản lý chia bốn tab **Kho học liệu / Nhập tài liệu / Duyệt & OCR / Góp ý**. Kho có bộ lọc môn, trạng thái và tên PDF, hiển thị riêng trạng thái duyệt và việc tài liệu có nằm trong snapshot đang tra cứu. Hàng đợi ưu tiên tài liệu chờ kiểm tra, cho tìm theo tên; OCR hiển thị ảnh nguồn và ô hiệu đính ở hai cột, tiến độ xác nhận/loại tính từ quyết định thực tế, bước duyệt toàn tài liệu đặt sau phần đối chiếu. Rút tài liệu giữ cấu hình dense đang dùng, yêu cầu khóa tương ứng để cập nhật chỉ mục.

Nâng cấp này không chạy lại OCR/corpus hoặc công bố snapshot. Kiểm tra **64 test +48 subtest đạt**, Ruff check đạt, đã định dạng code. Streamlit AppTest kiểm chat nhiều lượt, cờ AI bật/tắt, câu hỏi gợi ý không tạo query run, bộ lọc/không có kết quả và duyệt vùng OCR. Chưa kiểm tra trực quan trên Chrome: công cụ computer-use dừng vì không xác định được URL cửa sổ đủ chắc chắn.

## OCR tự động khi nhập PDF mới (16/11/2026)

Luồng UI/CLI/batch dùng chung `ingestion.py`, mặc định `--ocr auto`; có thể chọn `--ocr off` để chỉ lấy lớp chữ sẵn có. Trang có ảnh hoặc ít nhất 10 đối tượng nét vẽ được thử OCR cục bộ ở 300 DPI, `vie+eng`, RGB, bằng model tessdata_fast đã pin trong `runtime/ocr_models/tessdata_fast/manifest.json` và kiểm hash trước khi chạy. Trang chỉ có chữ native không gọi OCR. Không cài thêm engine, không gửi nội dung tới API OCR. [Tài liệu API PyMuPDF](https://pymupdf.readthedocs.io/en/latest/page.html#Page.get_textpage_ocr).

Chữ native giữ nguyên; các span OCR được lưu thành vùng riêng theo bố cục đã chọn, có trang/bbox, chữ nhận dạng ban đầu, nguồn `ocr`, cấu hình/model hash. Loại span chồng phần lớn với hộp từ native để giảm trùng chữ. Cache xét cấu hình/engine/model; gói reviewed-artifact đã duyệt như KTLT được giữ nguyên khi nhập lại. Lỗi OCR không thay artifact đã xử lý hoặc snapshot đang dùng.

Trong **Quản lý → Kiểm tra và duyệt tài liệu**, nút **Đọc lại với OCR tự động** áp dụng cho tài liệu đang chờ đã nhập trước đây. Màn hình hiển thị ảnh vùng nguồn và chữ OCR; có thể xác nhận, sửa hoặc loại vùng khỏi tra cứu. Mỗi lần lưu tạo artifact mới, giữ bản cũ và yêu cầu duyệt lại trước khi công bố. Nút **Xem cả vùng OCR chưa bị đánh dấu** cho phép kiểm mẫu ngoài hàng đợi. Chưa cần chép lại từng trang từ đầu.

Vùng ngắn dưới 80 ký tự, có dấu hiệu code/ký hiệu toán, ký tự không nhận dạng hoặc nằm trên trang nhiều nét vẽ được đánh dấu cần đối chiếu. Backend chặn duyệt khi còn vùng `pending`; gate duyệt native không tự duyệt trang đã thử OCR, kể cả không thu thêm chữ. Khi hết vùng bắt buộc kiểm, vẫn cần nhận xét và duyệt toàn tài liệu sau khi xem mẫu. Vùng bị loại không sinh chunk. Cập nhật chỉ mục trên UI mặc định giữ chế độ dense của snapshot đang dùng.

**Giới hạn:** bộ lọc là heuristic, không đo CER/WER hoặc chứng minh mọi vùng còn lại đúng. OCR tự động chỉ lấy chữ, chưa tự phục hồi quan hệ/mũi tên; mô tả sơ đồ đã công bố của KTLT/Presto có bước assistant đối chiếu ảnh riêng. Bảng/công thức, chữ viết bằng ít nét vẽ, font lỗi và thứ tự đọc phức tạp có thể bị bỏ sót. File khó vẫn có thể cần xem nhiều vùng. Chưa tự nhận bố cục hoặc xử lý Office. Sau khi xử lý riêng Presto như mục trên, còn 47 tài liệu chờ; chưa chạy OCR hàng loạt các file còn lại. Kiểm thử OCR trên PDF giả lập kiểm cơ chế, chưa phải benchmark độ chính xác tài liệu môn học.

Kiểm chứng: **62 test +48 subtest**, gồm OCR ảnh thật trong fixture, ghép native/ảnh và bbox, duyệt/sửa/loại vùng, giữ artifact cũ khi lỗi, cache, bảo vệ gói đã duyệt, gate native và thao tác Streamlit. Ruff check/format và lock offline đạt. Thử riêng trang **1/19/43 của Presto** trên bản sao tạm: 18 vùng OCR/18 chunk, **17 vùng bị đánh dấu**; hash PDF gốc không đổi. Đây là kiểm luồng trên tài liệu thật, chưa chấm độ chính xác hoặc chứng minh đã đọc đúng quan hệ sơ đồ; không ghi DB/công bố.

## KTLT đã được duyệt và tra cứu trong ứng dụng chính (16/11/2026)

Số liệu trong mục này là mốc công bố KTLT **trước Presto**; hiện trạng mới nhất xem mục Presto ở đầu README.

**Đã chốt file KTLT, không còn `needs_review`.** Các bước thử trước đã phục hồi nội dung nhưng chưa nhập artifact vào luồng quản lý, nên trạng thái DB vẫn chờ. Lần này đã rà nhóm 15 trang còn thiếu theo một lượt, phục hồi nhãn/chiều nối của các sơ đồ, quyết định nhận/loại đủ 49 trang, thử nhập → duyệt → công bố trên DB sao chép rồi áp dụng vào DB chính.

| Hiện trạng mới đã kiểm chứng | Kết quả |
|---|---|
| Tài liệu | 144 processed / 48 needs_review, vẫn 192 version/tài liệu |
| Snapshot hoạt động | `ae92de7e17be436c9cdbda656b725f47` (4 snapshot, giữ các bản cũ) |
| Corpus hoạt động | 144 PDF / **5.918 chunk / 17 môn** |
| KTLT | **75 chunk tại 46 trang**, cùng nguồn PDF gốc; đã accepted/processed và vào snapshot |
| Retrieval | BM25 + dense FAISS + hybrid, cùng snapshot; reranker vẫn tắt |
| Embedding mới | 75 đoạn, **7.438 token**, text-embedding-3-small, 1536 chiều |
| Vector cũ | Giữ theo ID toàn bộ 5.843 chunk; không gửi lại nội dung cũ tới API |
| Kiểm tra code | **56 test +48 subtest**, Ruff check/format và `uv lock --locked --offline` đạt |

### Phạm vi đã duyệt và nội dung loại rõ ràng

Đây là **duyệt nội dung phục vụ corpus phát triển cục bộ, có các phần loại đã khai báo**, không phải tuyên bố phục hồi hoàn hảo mọi hình hoặc chấm độc lập. Đã thêm mô tả nguồn cho luồng nhận/thực hiện lệnh, compiler/interpreter, biên dịch/liên kết, hai chu trình phát triển, bảng IPO, các nhãn bội số quan hệ và nhánh if/case/lặp. Mô tả vẫn gắn nguồn `assistant_diagram_description`; giữ đúng chiều/nhãn trên slide, không coi là engine OCR tự hiểu đồ thị hoặc đặc tả cú pháp của ngôn ngữ.

- Loại toàn trang bìa 1 và cảm ơn 49 khỏi nội dung học tập.
- **Loại bảng điểm trang 4 khỏi chỉ mục hỏi đáp** vì tỷ trọng/chú thích chưa đủ căn cứ; bản chép vẫn còn trong hồ sơ thử trước. Không đổi các con số để cho qua duyệt.
- Loại đoạn thuyết minh chứa `isrtream` trang 33, giữ ví dụ C++ đã đối chiếu. Không dùng kiến thức bên ngoài để sửa chữ rồi coi là nguyên văn slide.
- Loại ảnh hex trang 11, ảnh code bị cắt/nhỏ ở trang 13/14/46 và phần trang trí; giữ định nghĩa, nguyên tắc và sơ đồ rõ tương ứng.
- Trang 40 giữ 13 quan hệ nhìn rõ, loại quan hệ tới Print Totals and Averages bị thiếu đoạn nối. Trang 44 chỉ mô tả hình theo nhãn nguồn, không khẳng định nó là đặc tả vòng lặp C++.

Vì phạm vi nhận/loại đã được quyết định cụ thể, không còn hàng đợi “15 trang cần xử lý” cho gói được duyệt này. Các phần loại vẫn là giới hạn độ phủ được công bố, không được tính thành nội dung đã nhận. [Coverage 49 trang của gói được duyệt](../runtime/ocr_trials/ktlt_release_20261116/artifact/coverage.json), [ghi chú nhận/loại](../runtime/ocr_trials/ktlt_release_20261116/artifact/source_notes.json).

### Luồng nhập/duyệt và kiểm tra thật

`ingestion.py` có `--reviewed-artifact` để nhập gói đã đối chiếu và `--review-reason` để ghi quyết định chấp nhận. Gói bắt buộc có manifest/hash, coverage cho đủ trang và quyết định rõ cho các ghi chú nguồn. Validator kiểm checksum của manifest/regions/chunks/summary/coverage/source_notes, metadata nguồn và các vùng khớp coverage; từ chối gói bị sửa, thiếu trang hoặc còn note pending. Artifact được sao chép bất biến vào `runtime/artifacts/` rồi đăng ký, phải có quyết định duyệt mới được công bố. Đây là kiểm tra nhất quán hồ sơ, không tự chứng minh người duyệt đã hiểu đúng ảnh.

Đã kiểm tra luồng trên DB sao chép trước khi ghi DB chính. Test mới kiểm nhập gói không tự có quyền công bố, cần review riêng; bản cũ còn dùng được, gói thiếu coverage/note pending/hash sai bị từ chối. Không đổi schema SQLite. Khi công bố thật đã dựng đủ BM25/FAISS rồi CAS đổi snapshot, giữ hỗ trợ dense/hybrid. Một số đoạn trùng chữ trong index cũ có vector hơi khác nhau, vì vậy tái sử dụng theo **chunk ID**, không gộp vector chỉ theo chữ. Đối chiếu mọi vector cũ sau dựng lại: độ lệch tuyệt đối lớn nhất `2,98e-8` do chuẩn hóa float32; truy vấn kiểm soát BM25 CSDL giữ nguyên kết quả đầu.

**Hai lượt kiểm tra generation thật trên snapshot mới** (Hybrid + OpenAI):

| Câu hỏi | Kết quả |
|---|---|
| Input/Output trong ví dụ IPO chart là gì? | `answered`: Regular Time Hours Worked, Overtime Hours Worked, Hourly Pay Rate → Gross Pay; dẫn [E1] **trang 38**, khớp bảng đã xem. Run `007e8db15dce46eda898c6583ca37728`. |
| Công thức chính xác tính điểm từ bài tập/giữa kỳ/cuối kỳ? | `insufficient_evidence`, không tự tính từ bảng đã loại. Run `c4574520bf9f4e9ebdab429152e2813f`. |

Hai lượt này dùng hàm hỏi đáp chung với UI và ghi vào DB chính, chưa thao tác bấm trên UI hoặc là benchmark chất lượng toàn hệ thống. Không chạy lại bộ test độc lập cũ để chọn cấu hình; các điểm số báo cáo 06/11 vẫn gắn corpus/snapshot lịch sử, không chuyển thành điểm của snapshot mới.

Đã sao lưu trạng thái đăng ký trước khi đổi DB/snapshot: `runtime/backups/state_before_ktlt_release_20261116.zip` (425.924.738 byte), không ghi đè backup cũ. Sau công bố đã kiểm DB `integrity_check=ok`, KTLT accepted/processed, số môn và chunk, log hai run đúng snapshot, hash PDF gốc/bất biến và các experiment trước không đổi. [Kết quả triển khai, usage và snapshot](../experiments/20261116_ktlt_release.json), [kiểm tra cuối](../runtime/ocr_trials/ktlt_release_20261116/final_verification.json). **Các mục thử nghiệm bên dưới là lịch sử trước công bố, không còn mô tả trạng thái KTLT hiện tại.**

## Đối chiếu tài liệu tham khảo và bảng điểm trang 3–4 (16/11/2026)

Đã mở ảnh nguồn rõ trang 3 và bảng trang 4 để chép **6 mục tài liệu tham khảo +5 hàng đánh giá**. Dùng lại OCR thô, không OCR mới; ghép thành **71 vùng/71 chunk tại 47 trang**, trong bộ thử mới `runtime/ocr_trials/ktlt_references_assessment_20261116/`. Mỗi mục/hàng nằm trọn một chunk, giữ metadata nguồn chữ và lịch sử sửa.

- Trang 3 giữ thứ tự [1]–[6], tác giả, tên sách, năm và cách viết trên slide (kể cả `Mcconnell`, `2d Ed.`). Chỉ phục hồi danh mục nguồn; **không xác minh thư mục bằng nguồn ngoài hoặc nạp nội dung các sách được dẫn**. Dữ liệu có nhãn `bibliography_entry` và cảnh báo chỉ là mục tài liệu tham khảo.
- Trang 4 giữ 5 cột, hàng tổng nhóm A1, 3 hàng con và hàng A2.1, cùng mã CĐR gắn đúng hàng. Ô trống giữ null/danh sách rỗng; khi biểu diễn thành văn bản có nhãn `(ô trống)`. Ngữ cảnh nhóm A1 lấy từ ô gộp, không biến thành trọng số lặp cho từng bài. Tỷ trọng được chép nguyên trạng **40%, 10%, 30%, 30%, 60%**; M2.3/M1.4 thuộc bài tập nhóm và M1.2/M1.4/M2.2/M2.3 thuộc thi cuối kỳ.
- **Ghi chú nguồn trang 4:** nhóm A1 là 40%, các hàng con là 10%/30%/30%, nhưng trang không giải thích cơ sở quy đổi; dấu `(*)` cũng chưa có chú thích trên trang. Giữ đúng các ô, gắn cảnh báo `assessment_weight_basis_unverified`/`source_asterisk_unexplained` xuống chunk và lưu source note **đánh dấu chưa đủ căn cứ suy ra công thức tính điểm**. Cờ này là metadata thử, chưa có cơ chế chặn runtime trong ứng dụng. Chưa kết luận bảng sai, không tự sửa phần trăm hoặc xem đây là quy định hiện hành đã xác minh. Ghi chú `isrtream` trang 33 vẫn được kế thừa riêng.

Kiểm tra cấu trúc hàng/cột, cặp mã CĐR/tỷ trọng, source/checksum/offset/provenance và ID chunk đều đạt. **11/11 truy vấn mới và 26/26 truy vấn cũ kiểm tra lại đều tìm đúng vùng ở hạng 1**; URI khớp trang 3/4. Đây là kiểm tra từ khóa trên kho thử nhỏ, không chứng minh tính đúng thư mục, công thức tính điểm hoặc chất lượng câu trả lời. Không chạy lại test ứng dụng vì bước này không đổi code ứng dụng/dependency.

Danh mục mới: **32 main-text, 15 partial, 0 raw-only, 2 bìa/kết loại**. Không còn trang chỉ có OCR thô; vẫn còn **15 trang thiếu thành phần đã đối chiếu**: 7/11/13/14/15/28/37/38/39/40/41/42/43/44/46, cộng các ghi chú nội dung nguồn ở trang 4/33 cần làm rõ trước kết luận sử dụng tương ứng. Không coi 47 trang có chunk là toàn file đã hoàn tất hoặc được duyệt.

[Danh mục hiện tại](../runtime/ocr_trials/ktlt_references_assessment_20261116/page_inventory.json), [bảng điểm theo hàng/cột](../runtime/ocr_trials/ktlt_references_assessment_20261116/assessment_table.json), [danh mục tài liệu](../runtime/ocr_trials/ktlt_references_assessment_20261116/bibliography_entries.json), [ghi chú nguồn](../runtime/ocr_trials/ktlt_references_assessment_20261116/source_notes.json), [experiment và hash](../experiments/20261116_ocr_ktlt_references_assessment.json). DB hash trước/sau, PDF gốc/bất biến, toàn bộ tệp của bộ thử Prolog và các experiment cũ không đổi; KTLT vẫn `needs_review`, **143 processed/49 needs_review**, snapshot `7450bd841a704888abbc08bcb66aa730`. Không API/embedding, duyệt hoặc công bố. Nội dung đối chiếu bởi trợ lý chưa phải nghiệm thu độc lập hay tích hợp OCR hoàn chỉnh.

## Đối chiếu ví dụ Prolog trang 22 (16/11/2026, trước trang 3–4)

Đã mở ảnh code 400 DPI và crop dòng cuối 600 DPI để đối chiếu tên biến, dấu ngoặc và toán tử. Dùng lại OCR thô toàn file, **không OCR mới**. Chép thuyết minh và toàn bộ ví dụ thành 2 vùng/chunk mới, ghép kho thử **60 vùng/60 chunk tại 45 trang** trong `runtime/ocr_trials/ktlt_prolog_20261116/`. Đoạn code nằm trọn trong một chunk; không tự sửa thuật toán hoặc thêm truy vấn chạy thử vào nguồn.

Ảnh xác nhận toán tử là **`\==`**, không phải `\=` đã nêu trong bước dự kiến. Giữ đúng `Elt`, `Hd`, `Tl`, `[]`, `[Next|Visited]`, dấu phẩy và dấu chấm. Kiểm tra văn bản gồm 7 dòng `edge`, 6 dấu `:-`, 14 dấu kết thúc mệnh đề, tập tên biến và cân bằng ngoặc. OCR thô cần 11 sửa ký tự/506 ký tự của bản chép sau chuẩn hóa NFC/gộp whitespace (giữ hoa/thường và cú pháp), có nhiễu gần chân trang và nhầm `Elt`/`E1t`, `Tl`/`T1`. Đây là đối chiếu sau khi xem nguồn, chưa phải benchmark độc lập. **Chưa chạy trình thông dịch, kiểm parser hoặc xác nhận tính đúng/khả năng kết thúc của thuật toán.**

Validator nguồn/checksum/offset/provenance đạt, code chunk khớp bản chép nguyên khối và không trùng ID. **4/4 truy vấn mới, 22/22 truy vấn cũ kiểm tra lại đều ở hạng 1** trong kho thử; URI khớp trang 22. BM25 chỉ kiểm từ khóa, không chứng minh ý nghĩa toán tử Prolog hoặc chất lượng câu trả lời.

Danh mục mới: **30 main-text, 15 partial, 2 raw-only (trang 3/4), 2 bìa/kết loại**. Còn **17 trang** có phần chưa đối chiếu: 3/4/7/11/13/14/15/28/37/38/39/40/41/42/43/44/46; ghi chú thuật ngữ `isrtream` trang 33 vẫn giữ riêng. [Danh mục hiện tại](../runtime/ocr_trials/ktlt_prolog_20261116/page_inventory.json), [bản code Prolog](../runtime/ocr_trials/ktlt_prolog_20261116/p22.pl), [lịch sử đối chiếu](../runtime/ocr_trials/ktlt_prolog_20261116/reviews.json), [experiment và hash](../experiments/20261116_ocr_ktlt_prolog.json).

DB hash trước/sau, nguồn gốc/bất biến, mọi tệp của bộ thử header và các experiment cũ không đổi; KTLT vẫn `needs_review`, **143 processed/49 needs_review**, snapshot vẫn `7450bd841a704888abbc08bcb66aa730`. Không API/embedding/công bố, không đổi code ứng dụng/dependency; chỉ kiểm artifact và truy vấn liên quan, không chạy lại test ứng dụng. Kết quả là bản chép đối chiếu của trợ lý trong kho thử, chưa phải phê duyệt độc lập hoặc tích hợp OCR hoàn chỉnh.

## Đối chiếu bảng header và ví dụ cout/cin trang 31–33 (16/11/2026, trước Prolog)

Đã xử lý đúng nhóm trang 31/32/33 bằng ảnh nguồn rõ hơn, dùng lại OCR thô của lần toàn file, **không chạy OCR mới**. Tạo bộ thử mới `runtime/ocr_trials/ktlt_headers_20261116/`, kế thừa 50 vùng trước và thêm **8 vùng/8 chunk**, tổng **58 vùng/58 chunk tại 44 trang**. Đây là nội dung đối chiếu bởi trợ lý trong kho thử, không phải tài liệu đã được người dùng phê duyệt.

- **Trang 31:** giữ 3 hàng `<iostream>`, `<iomanip>`, `<fstream>` cùng đúng mô tả tương ứng. Lưu cấu trúc hàng/cột và bbox trong `table_rows.json`; mỗi hàng thành một chunk có nhãn Header File/Miêu tả, không tách tên header khỏi phần giải thích. Kiểm tra các cặp cin/cout/cerr/clog, setw/setprecision và mô tả xử lý file theo đúng ảnh.
- **Trang 32–33:** tách phần thuyết minh khỏi code; chép hai ví dụ C++ vào tệp riêng, giữ `#include <iostream>`, chuỗi ký tự, `char str[]`, `char ten[50]`, `<<`/`>>`, dấu nháy ASCII, chấm phẩy và ngoặc đóng. Hai đoạn code đều nằm trọn trong một chunk. Kiểm tra cân bằng ngoặc/chuỗi và các fragment theo ảnh, **chưa biên dịch hoặc chạy code**.
- OCR thô ở vùng code trang 32 cần 3 sửa ký tự/131 ký tự reference; trang 33 cần 2/162 (NFC + gộp whitespace, giữ hoa/thường và cú pháp). Có dấu nháy cong, thiếu ngoặc đóng hoặc `endl:`; bản chép đã đối chiếu theo ảnh. Đây là so với bản chép của trợ lý trên vùng đã xem, không phải benchmark độc lập hoặc tỷ lệ lỗi toàn file; không dùng bản hiệu đính để tuyên bố OCR tự đạt 100%.
- **Ghi chú nguồn trang 33:** ảnh gốc ghi `isrtream` trong phần mô tả lớp của `cin`. Đã mở crop riêng để kiểm chữ, giữ nguyên trong bản chép và gắn cảnh báo `source_spelling_isrtream_terminology_unverified` xuống chunk. Lưu `source_notes.json` cùng ảnh/bbox/hash; chưa xác minh thuật ngữ bằng nguồn ngoài, không tự đổi chữ trên slide. Đây là ghi chú nội dung nguồn riêng, không phải phần OCR còn chưa đọc được.

**Kiểm tra:** 3 cặp header/mô tả đúng cấu trúc hàng, 2 code chunk khớp bản chép nguyên khối; validator nguồn/checksum/offset/provenance không lỗi, không trùng ID. **8/8 truy vấn mới ở hạng 1**, kiểm tra lại **14/14 truy vấn của bộ thử toàn file vẫn hạng 1** sau thêm dữ liệu; URI trỏ đúng file bất biến và trang. Các truy vấn từ khóa này kiểm tra luồng trên kho nhỏ, chưa đo chất lượng câu trả lời hay hiệu quả trên corpus đa môn; chưa bấm link bằng trình xem PDF.

Danh mục 49 trang mới: **29 có chữ chính được đối chiếu, 15 partial, 3 raw-only (3/4/22), 2 bìa/kết loại**. Còn **18 trang có thành phần chưa đối chiếu**: 3/4/7/11/13/14/15/22/28/37/38/39/40/41/42/43/44/46, cộng ghi chú thuật ngữ trang 33 cần làm rõ riêng. [Danh mục hiện tại](../runtime/ocr_trials/ktlt_headers_20261116/page_inventory.json) thay cho danh sách 21 trang của đợt trước; không coi 44 trang có chunk là 44 trang hoàn tất hoặc cả file được duyệt.

Kết quả/hash/giới hạn: [experiment header/C++](../experiments/20261116_ocr_ktlt_headers.json). [Bảng theo hàng](../runtime/ocr_trials/ktlt_headers_20261116/table_rows.json), [code cout](../runtime/ocr_trials/ktlt_headers_20261116/p32.cpp), [code cin](../runtime/ocr_trials/ktlt_headers_20261116/p33.cpp), [lịch sử đối chiếu](../runtime/ocr_trials/ktlt_headers_20261116/reviews.json). DB/hash nguồn và mọi tệp của bộ thử toàn file cùng các experiment trước không đổi; KTLT vẫn `needs_review`, **143 processed/49 needs_review**, snapshot vẫn `7450bd841a704888abbc08bcb66aa730`. Không gọi API/embedding, không thay code ứng dụng/dependency hoặc công bố; không chạy lại test ứng dụng vì lần này chỉ tạo artifact/tài liệu, đã kiểm các artifact và truy vấn liên quan.

## Rà và OCR toàn file KTLT, phục hồi thêm phần chữ (16/11/2026, trước nhóm trang 31–33)

Đã render **49/49 trang**, xem 5 contact sheet để phân loại toàn file và mở riêng các trang chữ dày/vùng rủi ro để đối chiếu. Chạy **49 lượt OCR RGB toàn trang**, cùng PyMuPDF/MuPDF 1.28.2, 300 DPI, `vie+eng`, model `tessdata_fast` kiểm hash. OCR thô ở `runtime/ocr_trials/ktlt_full_review_20261116/raw/` là bản nháp, **không đưa thẳng vào chunk hoặc coi là corpus đã duyệt**. Engine có cảnh báo ảnh nhỏ/dòng không nhận được; chưa gán các cảnh báo đó tới từng vùng.

Đã thêm **36 vùng chữ chép/hiệu đính theo ảnh**, ghép với 14 vùng mẫu trước thành **50 vùng/50 chunk có nội dung tại 41 trang**. Chữ viết tắt, cách diễn đạt và thông tin lịch sử được giữ theo slide; không tự sửa kiến thức bằng nguồn ngoài. Có đối chiếu riêng chuỗi `cin >> ten >> tuoi;`, hai lệnh tương đương trang 34 và URL trang 35, không chạy code hoặc mở link. Mô tả sơ đồ từ đợt trước vẫn mang nguồn riêng; không biến nhãn OCR mới thành quan hệ sơ đồ tự động. Một số bbox bao quanh nhiều thành phần trên trang: chỉ phần được chép có trong chunk, không mặc nhiên chứng minh toàn vùng ảnh đã được phục hồi.

| Trạng thái trong danh mục 49 trang | Số trang | Ý nghĩa |
|---|---:|---|
| Có phần chữ chính đã đối chiếu bởi trợ lý | 26 | Có cả trang tiêu đề; chưa phải phê duyệt nội dung độc lập/toàn tài liệu. |
| Có phần được đối chiếu nhưng còn thành phần chờ kiểm tra | 15 | Còn bảng, code minh họa, sơ đồ/quan hệ chưa xác minh. |
| Chỉ OCR thô, nội dung còn chờ kiểm tra | 6 | Trang 3, 4, 22, 31, 32, 33; tài liệu tham khảo, bảng và code. |
| Loại khỏi nội dung học tập | 2 | Bìa trang 1 và cảm ơn trang 49, vẫn có ảnh/OCR để kiểm tra. |

**21 trang còn việc cụ thể:** 3/4/7/11/13/14/15/22/28/31/32/33/37/38/39/40/41/42/43/44/46. [Danh mục từng trang](../runtime/ocr_trials/ktlt_full_review_20261116/page_inventory.json) ghi rõ phần đã nhận, lý do giữ lại và bản OCR nguồn. Với trang 6, ảnh minh họa/tên ngôn ngữ trang trí được ghi là không chép; không coi đó là bằng chứng truy vấn chính xác mọi nhãn trong ảnh. Việc xem contact sheet chỉ hỗ trợ phân loại, không đồng nghĩa đã kiểm đúng mọi bảng/code/mũi tên.

### Kiểm chứng OCR chữ trên 5 vùng đóng băng trước lần chạy

Chọn trang 9/18/27/36/45, xem ảnh, chép reference và đóng băng ROI trước khi chạy OCR. Các trang này chưa được dùng chọn cấu hình OCR trong các thử nghiệm trước; vẫn cùng PDF, người phát triển chọn/gán nhãn, không phải benchmark độc lập bên ngoài. Không đổi tham số hoặc reference theo kết quả. Phần hiệu đính của đợt này được tạo sau OCR, tách khỏi việc chấm bản OCR thô.

| Vùng chữ | Lỗi ký tự / số ký tự chuẩn | Lỗi từ / số từ chuẩn |
|---|---:|---:|
| Trang 9 — định nghĩa ngôn ngữ lập trình | 9/252 | 15/57 |
| Trang 18 — hướng mệnh lệnh | 45/479 | 13/86 |
| Trang 27 — lịch sử C++ | 13/402 | 22/87 |
| Trang 36 — tiêu đề chương | 0/29 | 0/6 |
| Trang 45 — vùng Desk check | 14/67 | 8/14 |
| Tổng các ROI | **81/1.229 (CER 6,59%)** | **58/250 (WER 23,20%)** |

Giữ chuẩn chấm chữ cũ: NFC/casefold, bỏ dấu câu thành khoảng trắng và gộp whitespace; chọn từ OCR theo tâm bbox trong ROI của PDF gốc. Có một vùng chỉ là tiêu đề; mẫu nhỏ chỉ đo chữ, không đo code/sơ đồ/bảng hoặc độ chính xác toàn 49 trang. Không so thẳng tỷ lệ này với pilot trước do khác vùng chấm; không chấm bản hiệu đính theo chính reference để tuyên bố OCR đạt 100%. Lỗi còn đủ lớn để tiếp tục giữ quy trình đối chiếu từng vùng.

Đã dùng hàm chia đoạn/validator/BM25 chung: checksum/offset/provenance hợp lệ, không trùng chunk ID, chỉ đưa chữ đã đối chiếu vào kho thử. **14/14 truy vấn từ khóa mới tìm đúng vùng ở hạng 1**, URI khớp file bất biến/trang. Đây là kiểm tra trên kho thử 50 chunk, chưa phải so sánh chất lượng đa môn, generation hoặc bấm link PDF. Không sửa code ứng dụng trong bước mở rộng này; không chạy lại bộ test/benchmark vì không đổi implementation. Kết quả kiểm tra code gần nhất vẫn là 54 test +45 subtest của bước provenance bên dưới.

Kết quả/hash/metrics và giới hạn: [experiment toàn file](../experiments/20261116_ocr_ktlt_full_review.json). [Bản đối chiếu và lịch sử sửa](../runtime/ocr_trials/ktlt_full_review_20261116/reviews.json), [kiểm tra tra cứu](../runtime/ocr_trials/ktlt_full_review_20261116/retrieval_checks.json). Đầu ra ở `runtime/ocr_trials/ktlt_full_review_20261116/`, tách khỏi artifact đã đăng ký. DB đọc `mode=ro`, hash trước/sau và PDF gốc/bản bất biến cùng các experiment trước không đổi; KTLT vẫn `needs_review`, **143 processed/49 needs_review**, snapshot vẫn `7450bd841a704888abbc08bcb66aa730`. Không gọi API/embedding hoặc công bố snapshot.

**Trạng thái tiếp tục:** đã có bản nháp toàn file và danh mục chờ xử lý hữu hạn, không còn chỉ biết “42 trang chưa thử”. Cần đối chiếu bảng/code/sơ đồ của 21 trang được liệt kê và hoàn thiện đường nhập/duyệt artifact OCR; chưa đủ cơ sở duyệt KTLT hoặc bật OCR tự động cho cả 49 PDF đang chờ.

## Phục hồi mẫu code/sơ đồ và giữ provenance xuống chunk (16/11/2026)

Đã tiếp tục từ thử nghiệm 8 vùng chữ bên dưới, mở ảnh crop 300 DPI của **Assembly/mã máy trang 12, Racket trang 20 và sơ đồ trang 8/40** để đối chiếu. Đây đều là trang đã xem trước; trang 12/20 không còn được dùng làm phép kiểm chứng độc lập cho phương án mới. Đóng băng bản chép/mô tả trước 6 lượt OCR RGB cục bộ, giữ engine/model/ngôn ngữ như lần trước; không dùng kênh đỏ cho code.

- Chép theo ảnh **7 dòng Assembly, 7 từ mã máy và mã Racket ở 2 vùng**, giữ riêng OCR thô và từng phép sửa. Kiểm tra sự có mặt của thanh ghi/toán hạng, dấu âm và nhãn nhảy; Racket cân bằng ngoặc bằng bộ kiểm tra lexical có bỏ qua comment/string. **Không chạy assembler/Racket, không khẳng định code chạy đúng hoặc chứng minh mã máy tương đương Assembly.**
- Mô tả thủ công sơ đồ CPU: PC trước/sau là 302/303, IR sau nhận chứa Lệnh i, giữ chiều của 3 mũi tên nhìn rõ. Sơ đồ phân cấp có **13 quan hệ cha-con nhìn rõ**; riêng quan hệ `Wrap-Up → Print Totals and Averages` **chưa xác minh** vì thiếu đoạn nối dọc. Nhãn vẫn được ghi nhận nhưng không tự tạo cạnh từ bố trí ô. Những mô tả này mang nguồn `assistant_diagram_description`, không gắn nhãn là OCR nguyên văn hoặc đồ thị được máy tự nhận dạng.
- Tạo artifact thử mới gồm **14 vùng/14 chunk**, kế thừa 8 vùng chữ cũ và thêm 4 vùng code/2 mô tả sơ đồ. Có nội dung thử tại 7/49 trang, **không phải đã hoàn tất 7 trang**; còn 42 trang chưa có nội dung phục hồi thử. Một quan hệ sơ đồ vẫn chờ đối chiếu. Không duyệt tài liệu hoặc công bố các chunk này.
- **6/6 truy vấn từ khóa mới tìm đúng vùng ở hạng 1** trong kho 14 chunk; URI được kiểm tra theo file bất biến/số trang. Đây chỉ là kiểm tra luồng, không phải benchmark độc lập, đo generation hay kiểm tra bấm link bằng trình xem PDF.

| Vùng code, OCR RGB thô | Số sửa ký tự / số ký tự reference |
|---|---:|
| Assembly trang 12 | 9/118 |
| Mã máy trang 12 | 10/76 |
| Racket phần trên | 41/685 |
| Racket phần dưới | 26/380 |

Chấm trên bản chép từ ảnh, chuẩn hóa NFC và gộp whitespace, **giữ hoa/thường cùng dấu cú pháp**; không dùng chuẩn bỏ dấu câu của văn bản thường. Đây là mẫu phát triển đã xem, không so thẳng với CER trên 4 dòng Assembly của lần 06/11 vì khác vùng và reference. OCR thô có `0(§t0)`, `$ti`, nhầm `sw`/ký hiệu thanh ghi và ngoặc Racket. Bản hiệu đính là công sức chép/đối chiếu của trợ lý, không phải bằng chứng engine OCR đã tự sửa được các lỗi đó.

**Thay đổi code:** `ingestion.make_chunks` truyền 4 trường tùy chọn `text_origin`, `content_type`, `review_id`, `extraction_config_sha256` xuống mỗi chunk. `validate_artifact` đối chiếu sự có mặt/giá trị của các trường này và bbox với region; thiếu, đổi hoặc tự thêm metadata trái region đều bị báo lỗi. Artifact native cũ không có 4 trường vẫn hợp lệ; chưa thêm điều kiện phê duyệt OCR hoặc bật OCR trong ingestion. Artifact thử mới giữ provenance ngay trong chunk thay vì phụ thuộc sidecar; artifact thử trước giữ nguyên.

Đã thêm regression test dùng nhiều chunk, truy xuất BM25, xóa/đổi metadata/bbox và thêm metadata sai vào nguồn native. **54 test + 45 subtest**, Ruff check/format toàn code và `uv lock --locked --offline` đều đạt. Đây là kiểm tra nhất quán metadata, không phải xác minh danh tính người duyệt hay nội dung hình ảnh.

Kết quả và hash: [experiment code/sơ đồ](../experiments/20261116_ocr_ktlt_structured.json). Bản đối chiếu nằm trong [reviews](../runtime/ocr_trials/ktlt_structured_20261116/reviews.json), [Assembly](../runtime/ocr_trials/ktlt_structured_20261116/assembly.asm), [Racket](../runtime/ocr_trials/ktlt_structured_20261116/racket.rkt), [quan hệ sơ đồ](../runtime/ocr_trials/ktlt_structured_20261116/diagram_relations.json). Đầu ra `runtime/ocr_trials/ktlt_structured_20261116/` tách khỏi artifact đã đăng ký. Hash DB trước/sau, PDF gốc/bất biến và các experiment trước đều không đổi; KTLT vẫn `needs_review`, **143 processed/49 needs_review**, snapshot vẫn `7450bd841a704888abbc08bcb66aa730`. Không API/embedding hoặc đổi dependency.

**Kết luận:** có thể tiếp tục phục hồi có đối chiếu từng vùng, nhưng OCR code thô chưa đủ để tự duyệt hàng loạt. Vướng tiếp theo là độ phủ các trang còn lại, cạnh sơ đồ chưa rõ, kiểm chứng trên trang chưa dùng và luồng nhập/duyệt nội dung OCR; sửa provenance mới là một phần chuẩn bị, chưa phải tích hợp hoàn chỉnh.

## Thử phục hồi 5 trang phát triển KTLT (16/11/2026, trước mẫu code/sơ đồ)

Đã thực hiện thử trên trang **8/16/24/40/47**, tạo đầu ra mới ở `runtime/ocr_trials/ktlt_recovery_20261116/`. Đây là các trang phát triển đã xem trước, không phải kiểm chứng độc lập. Đã xem lại đủ 5 ảnh trang, chép 8 vùng văn bản theo ảnh và đóng băng vùng/reference trước OCR lần này. Reference do trợ lý chép, chưa có người chấm độc lập; bản hiệu đính theo ảnh không được coi là cải thiện độ chính xác của engine OCR.

- Chạy **10 lượt OCR cục bộ**: RGB trên 8 vùng, thêm kênh đỏ/autocontrast trên 2 vùng nền màu trang 47. Giữ PyMuPDF/MuPDF 1.28.2, 300 DPI, `vie+eng`, model `tessdata_fast` đã pin và kiểm hash. Có ảnh crop, chữ thô, bbox đưa về PDF gốc và thời gian OCR/trích chữ; thời gian này không gồm render/tiền xử lý/hiệu đính.
- Lưu **8 vùng văn bản đã đối chiếu bởi trợ lý → 8 chunk thử**. Giữ riêng OCR thô, bản chép theo ảnh, từng phép sửa và nguồn ảnh có hash trong `reviews.json`; chưa phải phê duyệt tài liệu của người dùng. Không tự mở rộng chữ viết tắt như `CT`, `kq`, `NNLT HĐT` thành kiến thức bổ sung.
- **Hai vùng sơ đồ trang 8/40 vẫn giữ lại để kiểm tra**, không được chuyển thành chunk. Còn 44 trang chưa xử lý trong đợt này và chưa có vùng code được đánh giá. Không coi 5 trang đã phục hồi đầy đủ hoặc file đã sẵn sàng.
- Dùng `ingestion.make_chunks` và `validate_artifact` hiện có: checksum/offset hợp lệ. Metadata hiệu đính phải giữ ở `chunk_provenance.json` riêng vì `make_chunks` hiện chưa truyền `text_origin`/`review_id`. Đầu ra này chỉ dùng thử, không đăng ký hoặc duyệt qua DB; việc validator kỹ thuật đạt không thay thế kiểm tra nội dung/độ phủ.
- **8/8 truy vấn kiểm tra BM25 tìm đúng vùng ở hạng 1** trong đúng 8 chunk thử; URI đều trỏ file bất biến và số trang tương ứng. Đây là kiểm tra từ khóa do trợ lý soạn theo nội dung, chưa phải benchmark đa môn, so sánh với baseline, generation hoặc kiểm tra bấm link bằng trình xem PDF.

| Cùng vùng và reference trang 47 | RGB: lỗi ký tự / ký tự chuẩn | Kênh đỏ: lỗi ký tự / ký tự chuẩn | Lỗi từ RGB → đỏ |
|---|---:|---:|---:|
| Ô Debugging | 11/51 | 0/51 | 2/10 → 0/10 |
| Ô phiên bản beta/Users | 5/68 | 2/68 | 1/15 → 2/15 |

Các số trên chấm OCR thô, chuẩn hóa NFC/casefold, bỏ dấu câu, gộp khoảng trắng; **0/51 không chứng minh chuỗi nguyên dạng/cú pháp đúng**. Đã xem ảnh crop trang 24 và hai vùng nền màu để xác nhận không cắt mất nội dung cần chép. RGB chưa nhận `Debugging`, kênh đỏ nhận lại được; vùng beta vẫn còn lỗi và WER tăng dù CER giảm. Vì vậy không chọn kênh đỏ mặc định, không dùng số chữ nhiều hơn để tự duyệt. Không so các tỷ lệ của lần này với pilot cũ do vùng chấm/cách crop khác nhau; không chấm bản hiệu đính theo chính reference để tuyên bố OCR đạt 100%.

Kết quả máy đọc và hash của 35 tệp đầu ra: [experiment phục hồi](../experiments/20261116_ocr_ktlt_recovery.json). [Các bản OCR/hiệu đính và lịch sử sửa](../runtime/ocr_trials/ktlt_recovery_20261116/reviews.json), [kiểm tra truy xuất](../runtime/ocr_trials/ktlt_recovery_20261116/retrieval_checks.json). Kiểm tra lại đủ 35 hash đều khớp; DB hash trước/sau không đổi, nguồn gốc/bản bất biến và ba experiment OCR 06/11 không đổi. DB đọc `mode=ro`, KTLT vẫn `needs_review`, trạng thái **143 processed/49 needs_review**, snapshot vẫn `7450bd841a704888abbc08bcb66aa730`. Không gọi API, embedding hoặc sửa code ứng dụng; không chạy test ứng dụng vì chỉ tạo artifact thử/tài liệu.

**Kết luận thực thi:** đã chứng minh có thể tạo dữ liệu văn bản thử có truy vết và dùng chung hàm chia đoạn/BM25; **chưa đủ cơ sở tích hợp/công bố toàn file KTLT**. Phần còn vướng cụ thể là sơ đồ, code chưa thử, độ phủ 44 trang và metadata hiệu đính chưa đi xuyên pipeline. Cần giải quyết các điểm này trước khi duyệt cả file; không đưa 8 chunk thử vào snapshot hoạt động.

## Phương án và điều kiện duyệt OCR KTLT (16/11/2026, chốt trước lần thử)

Phạm vi bước này là chốt cách phục hồi **một file `lec1._ktlt_9.7m.pdf`** trước khi sửa ingestion. Đã đọc lại experiment kiểm chứng 06/11 và xem 4 ảnh gốc lưu sẵn: trang 12 (Assembly), 20 (Racket), 40 (sơ đồ phân cấp), 47 (chữ trên nền màu). Không chạy OCR mới; các số CER/WER cũ không phải phép đo 16/11. Chưa kiểm tra được có bản slide nguồn chứa text hay không.

### Phương án chọn để thử tiếp

Ưu tiên bản nguồn có chữ nếu tìm được; cần đối chiếu nội dung/phiên bản trước khi thay nguồn. Trong lúc chưa có, dùng **OCR làm bản nháp, duyệt và hiệu đính theo ảnh gốc từng vùng**. Đây là phương án cho một tài liệu, chưa phải OCR tự động đã được kiểm chứng cho toàn kho.

| Loại vùng | Cách xử lý dự kiến | Điều kiện nhận nội dung |
|---|---|---|
| Chữ thường | RGB làm baseline; đối chiếu dấu, tách từ, thuật ngữ theo ảnh. | Rà toàn bộ vùng; không còn lỗi đã biết làm đổi nghĩa, thiếu câu hoặc đảo thứ tự đọc. |
| Mã, công thức, URL | Giữ màu gốc; không dùng kênh đỏ mặc định. Hiệu đính theo ảnh, giữ riêng OCR thô. | Kiểm đủ ký hiệu, hoa/thường, số, toán tử, ngoặc và thứ tự dòng. Không suy từ việc khớp ảnh rằng code chạy được hoặc URL hoạt động. |
| Chữ trên nền màu | Chỉ thử crop/kênh đỏ trên vùng đã chọn của mẫu phát triển, tránh vùng code. | So với ảnh gốc và baseline; không chọn tự động theo số chữ thu được. |
| Sơ đồ | Tách chú thích khỏi quan hệ; chỉ viết mô tả quan hệ khi người duyệt xác nhận từng nhánh/mũi tên. | Nhãn OCR đơn lẻ không đủ để trả lời cấu trúc; quan hệ chưa xác minh thì phần tương ứng chưa đạt. |

Trang 12 có mã nhiều màu trên nền xám; trang 20 có mã Racket nhỏ, nhiều ngoặc; trang 40 có quan hệ phân cấp không thể thay bằng danh sách nhãn; trang 47 có chữ trên nền xanh/vàng. Lợi ích kênh đỏ ở vùng Debugging của mẫu phát triển cũ chưa chứng minh nó phù hợp với code hoặc trang mới.

### Điều kiện duyệt file

- **Không duyệt tự động theo CER/WER hoặc số chữ.** Chưa đủ dữ liệu xác lập ngưỡng CER/WER đảm bảo đúng kiến thức; một lỗi mất `$`, dấu âm hoặc ngoặc vẫn có thể làm sai nội dung. CER/WER của OCR thô dùng so sánh cấu hình trên cùng reference; chấm code riêng, giữ cú pháp, không gộp với văn bản đã bỏ dấu câu.
- Lập danh sách vùng theo trang: loại nội dung, vùng nhận, vùng chưa đọc được và lý do. Trước khi duyệt file phải rà đủ 49 trang, xử lý mọi vùng có nội dung học tập; không bỏ vùng khó rồi coi file đã đầy đủ. Hiện duyệt ở cấp tài liệu: còn vùng quan trọng chưa xác minh thì cả file vẫn `needs_review`.
- Mỗi vùng nhận cần trang/bbox theo PDF gốc, nguồn chữ native/OCR, hash nguồn/cấu hình/model, OCR thô và chữ đã duyệt, lịch sử hiệu đính cùng người/lý do duyệt. Chỉ sửa theo ảnh, không bổ sung kiến thức/đáp án benchmark; lưu artifact mới, không ghi đè nguồn hay reference đã đóng băng.
- Kiểm riêng tính đúng nội dung và hợp lệ kỹ thuật: checksum/offset đúng chứng minh chunk khớp artifact, chưa chứng minh chữ OCR khớp ảnh gốc.
- Sau phục hồi, kiểm tra câu hỏi phát triển về vùng chữ/code/sơ đồ đã duyệt, bằng chứng tìm được và citation đúng trang, trong môi trường thử trước công bố. Chưa thực hiện bước này; chưa kết luận OCR cải thiện retrieval/generation.

### Điều kiện code trước tích hợp

1. `ingest_one` hiện tái sử dụng artifact theo `layout`; cần xét cấu hình OCR/tiền xử lý/phiên bản pipeline để không trả lại artifact native 0 chunk. `make_chunks` cần truyền provenance xuống chunk; cờ `ocr_enabled` ở summary chưa đủ.
2. Ghép native/OCR theo vùng phải giữ thứ tự đọc, tọa độ và tránh trùng chữ; không bỏ qua ảnh/code chỉ vì trang đã có một ít native text. Presto để kiểm tra sau KTLT; 27 chunk của file này chưa công bố, không phải độ phủ đang hoạt động.
3. Gate đếm `region["text"]` không tự phân biệt native/OCR. Giữ kiểm tra cấu trúc và thêm điều kiện duyệt nội dung; không hạ ngưỡng 15% để cho file qua.
4. Thứ tự: artifact mới → kiểm tra/duyệt → dựng snapshot/chỉ mục hoàn chỉnh → đổi con trỏ CAS. `publish_corpus` mặc định `with_dense=False`, cần chọn rõ chế độ để tránh thay snapshot dense bằng BM25 ngoài ý định. Bật dense hiện embed lại toàn bộ chunk của snapshot, chưa tái sử dụng vector; cần đếm token trước khi quyết định gọi API, không chỉ ước lượng theo file mới.

**Kết quả bước này:** OCR thô của hai nhánh cũ chưa đủ để duyệt. Chọn OCR nháp + hiệu đính theo vùng; chưa hoàn thành phục hồi hoặc chứng minh chi phí mở rộng. Bước thực thi kế tiếp dùng các trang phát triển cũ 8/16/24/40/47 và đầu ra mới. Không chỉnh cấu hình bằng nhóm kiểm chứng 5/12/20/28/35/44; nhóm này đã được xem để đề xuất phương án mới, nên lần kiểm chứng phương án mới cần trang chưa dùng và reference đóng băng trước khi chạy.

Chỉ cập nhật tài liệu trong bước 16/11: không đổi code ứng dụng/DB/snapshot/PDF/model/experiment cũ; không gọi API hay chạy lại benchmark. Quyền dùng nguồn vẫn cần xác nhận trước khi chia sẻ/triển khai theo phạm vi sử dụng dự kiến.

**Tài liệu Word hiện dùng (13/11/2026):** [Báo cáo RAG bản biên tập 28 trang](../output/Bao_cao_chi_tiet_RAG_20261113_bien_tap.docx). Đã viết lại toàn bộ phần thuyết minh theo giọng báo cáo sinh viên, nối ý thành đoạn, giảm nhãn in đậm và những lời nhắc lặp lại; tham chiếu chuyển về cuối đoạn. Giữ 13 phần nội dung cùng tài liệu tham khảo, mục lục tự động đã cập nhật, 30 bảng và 7 công thức native. Đã đối chiếu bảng/công thức với bản trước, dùng Word xuất kiểm tra và rà đủ 28 trang. [Bản 30 trang trước biên tập](../output/Bao_cao_chi_tiet_RAG_20261113.docx) được giữ vì đang mở, không ghi đè. Các ảnh/PDF kiểm tra chỉ ở thư mục build. Số liệu vẫn chốt đến 06/11; không chạy lại ứng dụng, benchmark hoặc thay DB/snapshot.

**Bản trình bày chi tiết hiện dùng (13/11/2026):** [PowerPoint 77 slide](../output/Bao_cao_tien_do_chi_tiet_20261113.pptx), tiếp tục dùng template HUST của `Bao_cao_tien_do_20261030.pptx`. Nội dung giải thích nằm trực tiếp trên slide: khái niệm, cơ chế, công thức/ví dụ, cách áp dụng trong code, kết quả, giới hạn và hướng tìm hiểu. Có Notes và nguồn cho từng trang, 30 bảng chỉnh sửa được. Đây là bản trao đổi chi tiết với giảng viên trong quá trình làm, không giới hạn theo bài nói 15 phút. Các phần đã triển khai, mới thử nghiệm và đề xuất được phân biệt; số liệu vẫn chốt đến 06/11, không chạy lại API/corpus/DB để làm slide.

| Trang | Nội dung |
|---|---|
| 1–7 | Bìa, bài toán, phạm vi, câu hỏi nghiên cứu, mốc tiến độ và trạng thái |
| 8–16 | LLM/token, model/temperature/seed, RAG, prompt/fine-tuning, kiến trúc, API/SDK/JSON, SQLite/JSONL, uv/kiểm thử |
| 17–26 | Kho nguồn, phân bố PDF theo môn, độ phủ hoạt động, phiên bản/checksum, layout, chunk/overlap, metadata, gate và snapshot/CAS |
| 27–35 | BM25/TF/IDF/công thức, tokenization, embedding, cosine/FAISS, lọc môn, RRF và ví dụ tính |
| 36–42 | Context/token budget, prompt/JSON, citation, trạng thái trả lời, feedback, module và UI |
| 43–47 | Debug/dev/test, nhãn/nhóm bằng chứng, Recall@5, MRR@10 và điều kiện so sánh |
| 48–54 | Retrieval/generation test v2, rubric judge, toàn bộ nhóm lỗi, T5/T29/T30, no-answer và phân loại nguyên nhân |
| 55–58 | Reranker listwise, thiết kế, kết quả retrieval/generation, độ trễ và lý do giữ tắt |
| 59–65 | OCR, CER/WER/ROI, pilot, DPI/RGB/crop/autocontrast, phát triển/kiểm chứng và lỗi Assembly |
| 66–70 | Gộp trùng, hướng đang tìm hiểu, kiểm thử/tái lập, backup/restore, token/độ trễ/API |
| 71–72 | Demo đã kiểm chứng và kịch bản thao tác/giải thích |
| 73–77 | Sản phẩm đã có, việc tiếp theo, thiết kế thực nghiệm, xin ý kiến thầy và tài liệu tham khảo |

Đã render và rà nội dung/bố cục, kiểm cấu trúc/font/bảng/Notes, nhập lại PPTX cuối và render đủ 77 trang; các ảnh sau xuất khớp bản đã rà. Chưa mở kiểm tra bằng PowerPoint native. **Bản 14 slide trước đó** ở [đây](../output/Bao_cao_tien_do_20261113.pptx) là bản rút gọn, không còn là bản chính cho yêu cầu trình bày chi tiết. File template gốc giữ nguyên. **Kịch bản 14 slide phía dưới là lịch sử trước khi mở rộng; số trang và thời lượng của nó không áp dụng cho bản 77 slide.** Những ghi chú “chưa tạo PPT” ở các mốc cũ cũng không mô tả trạng thái hiện tại.

**Kịch bản trình bày báo cáo tiến độ với giảng viên (13/11/2026):** đây là báo cáo **giữa quá trình làm**, không phải slide bảo vệ đồ án; nên mỗi slide gắn nhãn trạng thái (✅ đã kiểm chứng · 🔬 đang thử · ⏸ chưa làm) và khai số cụ thể thay vì chỉ kết luận. Giả định 15 phút thuyết trình + 4 phút demo + 5 phút hỏi đáp; nếu bị rút còn ~10 phút thì bỏ slide 5 (Công nghệ) và 12 (Tái lập) — hai slide chi tiết nhưng không nằm trong mạch chính. Dùng nội dung dưới đây dựng trên PPT hiện có (bố cục `Bao_cao_tien_do_20261030.pptx`), chưa tạo file PPT mới (lý do xem mục "Chuẩn bị trình bày" ngay dưới). Demo 4 phút dùng lại đúng các lượt đã kiểm chứng 06/11 (rowid 264–267, xem mục "Demo trực tiếp trên giao diện").

| # | Tiêu đề slide | Trạng thái | Nội dung chính (số đã kiểm chứng) | Thời lượng |
|---|---|---|---|---|
| 1 | Trang bìa | — | Báo cáo tiến độ — 13/11/2026; đi theo 3 mạch: đã chạy thật / đang thử / chưa làm | 0:30 |
| 2 | Tổng quan tiến độ | — | Bảng trạng thái theo 8 khối công việc (dưới) | 1:00 |
| 3 | Đặt vấn đề & câu hỏi nghiên cứu | — | 19 môn; thêm tài liệu không huấn luyện lại model; 3 câu hỏi; thiếu căn cứ thì báo thiếu | 1:00 |
| 4 | Kiến trúc & luồng xử lý | ✅ | 5 bước; lọc subject trước top-k; mã E# do backend cấp; snapshot + CAS | 1:30 |
| 5 | Công nghệ & môi trường | ✅ | PyMuPDF · BM25 · OpenAI text-embedding-3-small (1536) · FAISS · RRF · gpt-4o-mini · SQLite v3 · Streamlit+LangChain · 53 test + 35 subtest | 0:45 |
| 6 | Dữ liệu & độ phủ | ✅ | 237 tệp/19 môn; 192 PDF→7.877 chunk; snapshot `7450bd…` 143 PDF·5.843 chunk·16 môn; 49 chờ duyệt | 1:00 |
| 7 | Kết quả truy xuất (test độc lập) | ✅ | dense 0,774/0,714 · hybrid 0,742/0,617 · BM25 0,613/0,473 (R@5/MRR@10, 31 câu/16 môn) | 1:30 |
| 8 | Chất lượng câu trả lời | ✅ | test v2: hybrid 22/31 · dense 21/31 · BM25 19/31 grounded; T16 từ chối đúng 1/1 | 1:30 |
| 9 | Vòng góp ý & cải tiến | ✅ | 2 feedback (1 `[DEMO]` accepted); chưa duyệt không vào corpus | 1:00 |
| 10 | Reranker (ứng viên cải tiến) | 🔬 | debug R@5 0,90→0,95, P07 hạng 6→1; dev 4/4→3/4; +~1 s; **giữ tắt** | 1:00 |
| 11 | OCR cho KTLT (PDF ảnh) | 🔬 | pilot CER 5,62%; kênh đỏ chữ 3,70% nhưng code 4,41%→26,47%; **chưa công bố** | 1:15 |
| 12 | Cách đo & khả năng tái lập | ✅ | mỗi lần chạy lưu config/model pin/snapshot/checksum → `experiments/`; DB đọc `mode=ro`; 53 test + 35 subtest | 1:00 |
| 13 | Demo trực tiếp | ✅ | 4 phút, theo mục "Kịch bản demo khoảng 4 phút" | 4:00 |
| 14 | Hạn chế & việc tiếp theo | ⏸ | 49 PDF; nhãn do dev soạn; citation ≠ hỗ trợ ngữ nghĩa; Office; quyền nguồn | 1:15 |

**Slide 2 — bảng trạng thái (nội dung hiển thị trên slide):**

| Khối công việc | Trạng thái | Chốt bằng gì |
|---|---|---|
| Nạp PDF + quản lý môn | ✅ | 143 processed / 49 chờ duyệt (DB) |
| Retrieval 3 phương pháp | ✅ | dense dẫn R@5 0,774 trên test |
| Sinh câu trả lời + citation | ✅ | hybrid 22/31 grounded (LLM judge) |
| Góp ý / duyệt | ✅ | 1 feedback DEMO accepted |
| Reranker | 🔬 giữ tắt | debug cải, dev tụt → chưa bật |
| OCR (KTLT) | 🔬 chưa công bố | code 4,41%→26,47% |
| Pipeline Office | ⏸ | chỉ PPT/Word, chưa nạp |
| Quyền dùng nguồn | ⏸ | chưa xác nhận |

**Lời dẫn từng slide (viết theo cách nói với thầy):**

1. **Trang bìa:** "Em xin báo cáo **tiến độ** đến hôm nay, khác với bản chốt cuối. Em đi theo ba mạch: phần đã chạy thật và kiểm chứng được, các thí nghiệm đang làm dở, và chỗ đang bị chặn — kèm demo 4 phút ở cuối để thầy xem hệ thống vận hành."
2. **Tổng quan tiến độ:** "Slide này cho thầy thấy cục bộ: phần **đi được** là nền RAG + đo ba phương pháp + generation thật + vòng góp ý; phần **đang thử** là reranker và OCR — cả hai em đều **chủ động giữ tắt/chưa công bố** vì chưa đủ điều kiện; phần **chưa làm** là Office và xác nhận quyền dùng. Em không tính các việc đang thử vào kết quả đã đạt."
3. **Đặt vấn đề:** "Ba câu hỏi nghiên cứu này là khung em dùng để thiết kế phép đo sau. Điều quan trọng: RAG không 'học' lại, nên thêm PDF chỉ là thêm dữ liệu vào kho và dựng lại chỉ mục — không đụng model. Em giữ nguyên tắc: không có tài liệu trong kho thì hệ thống phải nói *chưa đủ căn cứ*, không dùng kiến thức nội tại của LLM làm nội dung đã xác nhận."
4. **Kiến trúc (slide cốt lõi):** "Đây là slide em muốn thầy xem kỹ nhất. Ba quyết định thiết kế quyết định độ tin cậy: (1) **lọc môn trước top-k** nên hỏi đúng một môn không bị ô nhiễm môn khác; (2) **mã citation do hệ thống cấp** nên LLM không thể bịa đường dẫn, hệ thống kiểm mã hợp lệ; (3) **snapshot + CAS** — dựng artifact ở vùng tạm, xong mới đổi con trỏ DB, nên một lượt hỏi luôn dùng đúng một phiên bản corpus và bản cũ vẫn chạy khi bản mới lỗi. Em xin lưu ý: 'kiểm mã citation hợp lệ' **chưa chứng minh** nội dung được nguồn hỗ trợ — đó là bước đánh giá riêng, em ghi trong slide hạn chế."
5. **Công nghệ:** "Embedding, judge và generation đều dùng OpenAI; nhánh **DeepSeek có adapter nhưng em chưa gọi API thật**, nên em không dùng bất kỳ số nào từ nhánh đó để kết luận. Toàn bộ chạy **cục bộ** tại 127.0.0.1, chưa có xác thực nhiều người. Kiểm tra code hiện **53 test + 35 subtest**, Ruff sạch, `uv lock --locked`."
6. **Dữ liệu & độ phủ:** "Em xin thầy chú ý em **báo cả hai số**: 7.877 chunk là toàn bộ artifact đã xử lý, nhưng chỉ **5.843 chunk được công bố** trong snapshot đang hoạt động `7450bd…`. Chênh lệch là do 49 PDF còn chờ duyệt. Em không nói 'đã nạp 192 PDF' để ngụ ý cả 192 đều dùng được — thực tế 49 file (KTLT, Presto…) còn chất lượng lớp chữ chưa đạt; 49 file này em đã **phân loại kỹ từng file** (bảng chi tiết ở README), chưa duyệt."
7. **Kết quả truy xuất:** "Trên bộ test 31 câu phủ đủ 16 môn, **dense dẫn ở phép đo truy xuất**. Nhưng ở bộ debug nhỏ hơn, hybrid lại dẫn — em báo cả hai để không chọn một con số đẹp. Em cũng nói rõ: 6/31 câu trượt top-5 theo nhãn, và em đã đối chiếu thủ công — có câu là lỗi nhãn thật chứ không phải lỗi truy xuất (xem slide hạn chế). Em **không dùng** kết quả test để tinh chỉnh retrieval, theo nguyên tắc đo độc lập."
8. **Chất lượng câu trả lời:** "Ở đây em trả lời đúng câu hỏi nghiên cứu thứ ba: **hybrid cho câu trả lời tốt nhất (22/31 grounded)**, dù dense tốt nhất ở truy xuất. Điểm em muốn thầy ghi nhận: **câu thiếu dữ kiện T16, cả ba phương pháp đều từ chối đúng 1/1 — hệ thống chưa bao giờ bịa đường đi hay con số**. Em giữ các lượt bị chặn citation trong mẫu số 31, không loại đi để làm đẹp tỷ lệ. Giới hạn: judge là LLM cùng họ model, em đã đối chứng thủ công một số câu nhưng chưa phải chấm bởi con người toàn bộ."
9. **Vòng góp ý & cải tiến:** "Đây là yêu cầu 'cơ chế cải tiến từ phản hồi đã xác minh'. Em đã chạy **luồng thật**: một góp ý được gửi và duyệt ngay, ghi rõ lý do, gắn nhãn DEMO. Em nhấn mạnh hai điều: góp ý chưa duyệt **không** là kiến thức chuẩn, và phản hồi mô phỏng **không** được đếm là phản hồi người dùng thật — đó là cách em giữ số liệu trung thực."
10. **Reranker (đang thử):** "Đây là thí nghiệm em đang làm, chưa kết thúc. Reranker cứu được P07 ở debug (hạng 6→1) và tăng generation 2 câu, nhưng trên dev lại làm tụt 1 câu do lỗi citation — khi em kiểm DB, top-5 và thứ tự của câu đó **giống hệt** baseline, nên em không có bằng chứng quy lỗi cho reranker. Vì vậy em **không bật** mặc định. Em báo thầy cả hai hướng (cải và tụt), không chỉ chọn hướng tốt."
11. **OCR (đang thử):** "Em xin báo rõ tại sao em **dừng** ở đây: kênh đỏ giảm lỗi chữ rất ít (7,95%→7,84%) nhưng **làm hỏng ký hiệu code** (4,41%→26,47%) — ví dụ thanh ghi `$t3` thành `$3`. OCR đọc được vài từ trong sơ đồ **không** có nghĩa em hiểu đúng quan hệ mũi tên. Vì lợi ích nhỏ mà rủi ro kỹ thuật lớn, em không áp dụng đồng loạt và không công bố file nào — KTLT vẫn ở trạng thái chờ duyệt."
12. **Cách đo & tái lập:** "Nếu thầy hỏi 'số này đo ra sao', em chỉ cần cho xem file `experiments/` tương ứng — mỗi file ghi đúng cấu hình, model pin, snapshot và checksum corpus để **tái lập** được. Em không chạy lại toàn bộ chỉ để báo cáo; DB em đọc **chỉ đọc (mode=ro)** để không làm thay đổi gì. Lệnh mẫu: `evaluate.py --answers --method hybrid --split debug [--rerank-model …]` (có phí OpenAI, ghi run vào DB)."
13. **Demo:** chạy theo mục "Kịch bản demo khoảng 4 phút" (6 bước, đã kiểm chứng 06/11). "Đây là 1 lần chạy; em không chạy lại demo chỉ để chọn lần đẹp."
14. **Hạn chế & việc tiếp theo:** "Đây là phần em xin nói rõ nhất. Thứ nhất, em **chưa nghiệm thu toàn bộ đồ án** — phần 'đi được' là nền RAG + đo 3 phương pháp + vòng góp ý, còn 49 file và Office chưa xong. Thứ hai, em giữ nguyên các con số đã đo, không thay đổi; phần thử nghiệm (reranker, OCR) em **giữ tắt** vì chưa đủ điều kiện công bố. Em đề xuất 4 việc tiếp theo theo thứ tự: (1) quyết định duyệt/OCR từng file trong 49 (KTLT, Presto trước), (2) pipeline Office, (3) benchmark do người khác soạn để đánh giá thật độc lập, (4) xác nhận quyền dùng nguồn + chính sách lịch sử rồi mới cân nhắc mở UI nhiều người."

**Câu chuẩn bị sẵn nếu thầy hỏi:**
- *"Sao chưa OCR hết?"* → Kênh đỏ làm hỏng ký hiệu code (4,41%→26,47%), lợi ích chữ rất nhỏ; cần phân biệt vùng nền màu/code rồi kiểm chứng riêng. Chưa đủ điều kiện công bố.
- *"Benchmark có độc lập không?"* → Tách tập thì có; người soạn thì chưa (em nói rõ ở slide 14).
- *"Dense hay hybrid tốt hơn?"* → Tùy phép đo: dense dẫn truy xuất, hybrid dẫn câu trả lời; chưa có cơ sở chọn một cấu hình chung cho mọi mục đích.
- *"Chi phí bao nhiêu?"* → Embedding 862.331 token (≈0,01 USD theo bảng giá, **chưa đối chiếu hóa đơn**); generation 640–1.250 token/lượt.

**Chuẩn bị trình bày sau demo (06/11/2026):** checkpoint demo là commit `cbcb8df`. Đã đối chiếu nội dung PPT ngày 30/10 với hiện trạng. **Chưa tạo PPT cập nhật**: môi trường không có `@oai/artifact-tool`, không có công cụ `load_workspace_dependencies` hoặc phiên tài liệu slide kết nối để thực hiện quy trình xuất/kiểm tra theo skill Presentations. Bản PPT gốc giữ nguyên. **Lưu ý 13/11/2026:** bảng nội dung dự kiến và kịch bản demo 4 phút ở dưới vẫn dùng được; phiên trình bày báo cáo tiến độ với giảng viên dùng **kịch bản 14 slide** (mục đầu README), demo rút gọn theo mục "Kịch bản demo khoảng 4 phút", không tạo thêm báo cáo song song.

Nội dung dự kiến cập nhật trên bố cục hiện có:

| Slide | Nội dung cập nhật |
|---|---|
| 1 — Trang đầu | Đổi ngày báo cáo thành 06/11/2026. |
| 3 — Dữ liệu | Giữ 143 PDF / 5.843 chunk / 16 môn hoạt động. Phân biệt 7.877 chunk toàn artifact với số chunk công bố. 49 PDF vẫn chờ kiểm tra, đã rà kỹ thuật và lấy mẫu 106 trang. |
| 4 — Công nghệ | Cập nhật kiểm chứng gần nhất thành 53 test + 35 subtest. DeepSeek có adapter nhưng chưa kiểm chứng API. |
| 6 — Truy xuất | Đưa kết quả test v2 lên phần chính: BM25 R@5 0,613 / MRR@10 0,473, dense 0,774 / 0,714, hybrid 0,742 / 0,617. 31 câu có đáp án, phủ 16 môn, cùng snapshot và lọc môn. Chú thích R@5 là tỷ lệ thu hồi nhóm bằng chứng chuẩn trong top-5, MRR@10 là trung bình nghịch đảo hạng của bằng chứng đúng đầu tiên trong top-10. Dense dẫn ở phép đo retrieval này. Giữ số debug/dev trong ghi chú với đúng nhãn tập. |
| 7 — Câu trả lời | Test v2: grounded BM25 19/31 (61,3%), dense 21/31 (67,7%), hybrid 22/31 (71,0%). Giữ lượt lỗi trong mẫu số 31. T16 từ chối đúng 1/1 ở mỗi phương pháp. Chú thích LLM judge, một lần sinh, đã thấy trường hợp judge/citation cần đối chứng thủ công. Bộ test tách khỏi debug/dev nhưng người phát triển vẫn tự soạn nhãn, chưa phải khảo sát người dùng bên ngoài. |
| 8 — Hiện trạng / hạn chế | Bỏ phát biểu test độc lập 0 câu. Reranker đã thử: debug retrieval R@5 0,90 lên 0,95, P07 hạng 6 lên 1. Generation debug 15/20 lên 17/20 nhưng dev 4/4 xuống 3/4, thêm khoảng 1 giây, tiếp tục tắt mặc định. OCR trên 6 trang mới: CER chữ RGB 7,95% so với crop+đỏ 7,84%, CER Assembly 4,41% so với 26,47%. Chưa áp dụng đồng loạt hoặc công bố PDF chờ duyệt. Office, quyền dùng nguồn và chính sách lịch sử vẫn cần xử lý. |
| 9 mới — Demo ứng dụng | Tóm tắt 4 run trên 3 môn, PDF CSDL mở đúng trang 19, từ chối thiếu dữ kiện và một góp ý DEMO đã duyệt. Nêu rõ đây là kiểm tra luồng, chưa chứng minh chất lượng toàn hệ thống. Đặt trước slide cảm ơn hiện có. |

**Kịch bản demo khoảng 4 phút:**

1. **0:00–0:30 — Phạm vi:** giới thiệu kho 143 PDF hoạt động và chọn riêng môn CSDL. Chọn tìm kiếm Kết hợp, bật AI OpenAI đang cấu hình. Nêu câu trả lời dựa trên học liệu trong phạm vi môn đã chọn.
2. **0:30–1:30 — Hỏi và mở nguồn:** nhập `DBMS là gì?`, tìm kiếm, đọc ngắn câu trả lời rồi mở nguồn [E1]. Kiểm tra tên tài liệu, số trang trong kết quả và số trang thật trong trình xem PDF. Lần đã kiểm chứng là trang 19. Lần chạy mới có thể thay thứ tự hoặc cách diễn đạt, cần kiểm tra nguồn thực tế trước khi kết luận.
3. **1:30–2:00 — Đổi môn:** chỉ chọn Lập trình hướng đối tượng, hỏi `Đóng gói là gì?`. Chỉ ra việc lọc phạm vi môn và trích dẫn. Kết quả đã kiểm chứng dùng trang PDF 7, trong khi số slide in trên tài liệu là 25.
4. **2:00–2:45 — Thiếu dữ kiện:** chỉ chọn Toán Rời Rạc, hỏi tính Dijkstra từ A đến B khi chưa cung cấp đồ thị/trọng số. Kết quả mong đợi là yêu cầu bổ sung dữ kiện, không đưa đường đi tự suy đoán. Nếu lần demo mới lỗi hoặc trả khác, trình bày đúng kết quả quan sát, không gọi lại liên tiếp để chọn lần đẹp.
5. **2:45–3:30 — Góp ý có duyệt:** giới thiệu popover Góp ý và chuyển sang Quản lý để xem phản hồi nhãn DEMO đã chấp nhận. Luồng gửi/duyệt thật đã chạy ngày 06/11. Trong buổi trình bày có thể xem phản hồi đã lưu để tránh tạo thêm bản trùng. Nhấn mạnh feedback không tự vào corpus và không tính phản hồi mô phỏng là người dùng thật.
6. **3:30–4:00 — Giới hạn:** test v2 có 31 câu trả lời được + 1 câu thiếu dữ kiện. Dẫn riêng kết quả retrieval và generation. Nêu OCR còn hỏng ký hiệu/code, reranker chưa bật mặc định và quyền dùng nguồn chưa xác nhận đầy đủ.

Trước buổi trình bày, mở app cục bộ và giữ sẵn tab PDF đã kiểm chứng. Nếu mạng/API không sẵn sàng, giới thiệu log cùng phản hồi DEMO đã lưu và nói rõ đó là lần chạy trước. Không công khai key hoặc mở dịch vụ ra mạng trong bước chuẩn bị này.

**Demo trực tiếp trên giao diện (06/11/2026):** chạy Streamlit cục bộ tại `http://127.0.0.1:8501/`, thao tác Chrome thật và đối chiếu log SQLite bằng `mode=ro`. Hoàn tất **4 lượt tra cứu mới trên 3 môn**, không chạy lại benchmark hoặc dùng reranker:

| Phạm vi / câu hỏi | Cấu hình | Kết quả đã quan sát |
|---|---|---|
| CSDL — `database management system` | BM25, không AI | `retrieved`; kết quả đầu là trang tổng kết 34, chưa phải đoạn định nghĩa tốt. |
| CSDL — `DBMS là gì?` | Hybrid + OpenAI gpt-4o-mini | `answered`, trích [E1] trang 19 và [E2] trang 21. Đã mở liên kết [E1], xác nhận URL `#page=19`, ô số trang của trình xem là 19 và ảnh trang chứa định nghĩa DBMS khớp nguồn. |
| OOP — `Đóng gói là gì?` | Hybrid + OpenAI gpt-4o-mini | `answered`, nội dung khớp đoạn bằng chứng hiển thị [E1], `bai_01_-_tong_quan_oop_2.0m.pdf`, trang PDF 7 (slide 25). Chưa mở riêng PDF OOP để kiểm chứng bằng mắt. |
| Toán Rời Rạc — tính Dijkstra từ A đến B nhưng chưa cung cấp đồ thị/trọng số | Hybrid + OpenAI gpt-4o-mini | `insufficient_evidence`, UI yêu cầu bổ sung ngữ cảnh/tài liệu, không tự đưa đường đi hoặc khoảng cách. |

Run ID lần lượt: `21dc9bf5aa4b4389b6ac10f9bec7dbf3`, `72051e5ac13f46c28bc216b28fb3bc80`, `5e68db55beba4c19a7937dbeb7846dc9`, `40a06d6e6465441cbbbf715f77a87bce` (rowid 264–267). Phép thử BM25 và Hybrid dùng câu hỏi khác nhau, **không phải so sánh hiệu quả hai phương pháp**. Đây là kiểm tra luồng trên vài ví dụ, không phải số đo chất lượng toàn hệ thống.

Đã gửi đúng **1 góp ý mô phỏng**, có nhãn `[DEMO 2026-11-06]`, gắn với lượt DBMS AI; bằng chứng ghi việc mở PDF trang 19. Sau đó duyệt ngay trên trang Quản lý, có lý do nêu rõ không tính vào phản hồi người dùng thật hoặc benchmark. UI hiện “Đã chấp nhận” và không còn góp ý chờ duyệt; DB xác nhận feedback `46d5a892a44949539be384448c34a318` là `accepted`. Không đưa góp ý này vào corpus hoặc đáp án chuẩn.

Kiểm tra cuối: query_runs 263→267, feedback 1→2; vẫn **143 processed / 49 needs_review**, **3 snapshot**, snapshot hoạt động `7450bd841a704888abbc08bcb66aa730`; SQLite integrity `ok`. Cả 4 log đều `rerank_model=null`. Không sửa code ứng dụng/dependency, duyệt tài liệu hoặc công bố snapshot; không chạy lại test/Ruff cho cập nhật tài liệu. Chưa kiểm tra DeepSeek, Office hay truy cập nhiều người. Công cụ điều khiển bị gián đoạn một lần khi xác định URL lúc mở tab PDF; lần tiếp tục đã kiểm chứng được tab PDF thật và hoàn tất luồng góp ý.

**Kiểm chứng OCR trên 6 trang KTLT mới (06/11/2026):** cố định trang **5, 12, 20, 28, 35, 44**, không trùng 5 trang đã dùng chọn cấu hình (8/16/24/40/47). Render và xem trang gốc, chép tay **7 vùng chữ + 1 vùng Assembly** rồi đóng băng reference/ROI **trước khi chạy cả hai nhánh OCR**, hash `87d74ca93322a223f1e0750a650191f7319133f24493d29061a8097a9fa7fb70`. Không đổi reference, vùng chấm hoặc tham số sau khi xem đầu ra. Đây là trang mới trong cùng một PDF do người phát triển chọn/gán nhãn, chưa đại diện mọi tài liệu hay người dùng độc lập.

Hai nhánh: baseline toàn trang RGB và cấu hình đã chốt (crop `[0.04,0.04,0.99,0.94]` + kênh đỏ + autocontrast cutoff 0), cùng PyMuPDF/MuPDF 1.28.2, 300 DPI, `vie+eng`, model `tessdata_fast` đã pin. Mỗi nhánh chạy một lần cho 6 trang (12 lượt OCR), cùng API Pixmap OCR và cách quy bbox về PDF gốc. Không thử lại để chọn điểm tốt hoặc chỉnh thêm cấu hình trên nhóm này. Đã xem cả 6 ảnh sau tiền xử lý, đối chiếu text, mã và sơ đồ với bản gốc.

| Chỉ số trên reference cố định | RGB gốc | Crop + kênh đỏ |
|---|---:|---:|
| CER từ ngữ: số sửa / 880 ký tự | 70/880 (**7,95%**) | 69/880 (**7,84%**) |
| WER từ ngữ: số sửa / 181 từ | 58/181 (**32,04%**) | 52/181 (**28,73%**) |
| CER mã Assembly: số sửa / 68 ký tự | 3/68 (**4,41%**) | 18/68 (**26,47%**) |

CER/WER từ ngữ dùng đúng chuẩn hóa của pilot: NFC + casefold, bỏ dấu câu thành khoảng trắng, gộp whitespace, giữ dấu tiếng Việt. Vùng Assembly gồm **4 dòng mã**, chấm riêng bằng NFC + gộp whitespace, **giữ chữ hoa/thường và dấu cú pháp**; không trộn với CER từ ngữ hoặc tuyên bố mã chạy được. Reference và text/hypothesis nằm trong experiment để kiểm tra lại. Các mẫu code/URL/sơ đồ ngoài ROI chưa được chấm lỗi đầy đủ; CER từ ngữ bằng 0 ở vùng URL trang 35 không chứng minh chuỗi URL nguyên vẹn hay đường dẫn hoạt động. Không mở/tải link trong PDF.

**Theo mẫu:** trang 5/12/28/35 không đổi lỗi từ ngữ; hai vùng trang 44 giảm tổng số sửa ký tự 11→5 nhưng đoạn giải thích Racket trang 20 tăng 39→44. Assembly trang 12 có 6 fragment quan trọng được kiểm tra nguyên dạng (`$t3`, `$t4`, `$t2`, `0($t0)`, `4($t0)`, `8($t0)`): baseline giữ đủ 6, nhánh đỏ chỉ giữ `0($t0)`. Ví dụ `$t3` thành `$3`, `$t4` thành `$14`; ảnh kênh đỏ làm chữ thanh ghi màu đỏ nhạt đi trên nền xám. Đây là suy giảm đáng kể về nội dung kỹ thuật dù tổng CER từ ngữ giảm rất ít. Mã Racket còn vỡ token/dấu ngoặc ở cả hai nhánh; chưa thể sử dụng như mã nguồn chuẩn. Trang 28/44 còn lỗi tên file, nhãn True/False/Action/Condition và không khôi phục được quan hệ mũi tên; đọc được vài từ không đủ xác nhận sơ đồ đúng.

Không so thẳng CER 7,84% của nhóm mới với 3,70% trên 5 vùng cũ để kết luận hệ thống giảm theo thời gian: **khác trang và reference**. Phép so kiểm soát ở nhóm mới là 7,95%→7,84% và code 4,41%→26,47%. Vì mức lợi trên chữ rất nhỏ nhưng code bị hỏng, **chưa áp dụng kênh đỏ đồng loạt hoặc OCR đủ 49 trang để công bố**. Nếu tiếp tục cần phân biệt vùng văn bản/nền màu/code và kiểm chứng riêng, không tự thay chuẩn hoặc chỉnh tham số bằng nhóm kiểm chứng này.

Artifact: `experiments/20261106_ocr_ktlt_validation.json` ghi lựa chọn trang, hash đóng băng reference trước OCR, bản chép tay, hai nhánh, bbox/ảnh tham chiếu và các giới hạn. Dữ liệu cục bộ ở `runtime/ocr_trials/ktlt_validation_20261106/`, gồm selection, reference đã đóng băng và text+bbox/ảnh của từng nhánh. Đã kiểm tra hash model, 12 JSON OCR + 12 ảnh, nguồn gốc/bản bất biến và experiment tiền xử lý cũ. DB hash không đổi, KTLT vẫn needs_review, 143 processed/49 needs_review, snapshot vẫn `7450bd84…`, SQLite integrity `ok`. Chưa duyệt/nạp/embedding/API hoặc sửa code ứng dụng; không chạy lại test/Ruff cho cập nhật chỉ gồm experiment/tài liệu.

**Thử tiền xử lý OCR trên cùng 5 trang KTLT (06/11/2026):** giữ nguyên trang 8/16/24/40/47, engine PyMuPDF/MuPDF, model `tessdata_fast` đã pin, 300 DPI, `vie+eng` và **5 vùng/bản chép tay/chuẩn hóa của pilot** (676 ký tự, 138 từ). Không sửa chữ theo đáp án và không thêm từ điển/LLM. Chỉ thay ảnh đầu vào: cắt khung `[0,04; 0,04; 0,99; 0,94]` theo tỷ lệ trang (trái/trên/phải/dưới), sau đó giữ RGB hoặc chuyển ảnh xám/kênh đỏ và dùng `PIL.ImageOps.autocontrast(cutoff=0)`. Bbox OCR được đưa về tọa độ PDF gốc bằng vị trí pixel bắt đầu crop trước khi chấm cùng ROI. Đã chạy 15 lượt OCR (3 biến thể × 5 trang), không mở rộng số trang.

| Cách xử lý | Sửa ký tự / 676 (CER) | Sửa từ / 138 (WER) | Nhãn MAIN / Debugging |
|---|---:|---:|---|
| Pilot cũ, toàn trang màu | 38 (5,62%) | 33 (23,91%) | Cả hai chưa nhận được |
| Cắt lề/đầu-cuối trang | 36 (5,33%) | 31 (22,46%) | Cả hai chưa nhận được |
| Cắt + ảnh xám/cân bằng tương phản | 36 (5,33%) | 31 (22,46%) | Cả hai chưa nhận được |
| Cắt + kênh đỏ/cân bằng tương phản | **25 (3,70%)** | **29 (21,01%)** | Đã nhận được cả hai |

Cải thiện chủ yếu ở trang 16 (tiêu đề còn sai `mö`) và vùng nền màu trang 47: CER vùng Debugging từ 23,53% → 1,96%, WER 30% → 10%; đã phục hồi từ **Debugging** nhưng còn `Tìm` thành `Tim`. Nhãn **MAIN** ở trang 40 được nhận lại, song **nằm ngoài 5 vùng chấm CER/WER**, được ghi là kiểm tra bổ sung chứ không cộng vào mẫu số. Các vùng chấm ở trang 8/24/40 giữ nguyên lỗi: dính từ, sai dấu và nhiễu gần tiêu đề chưa được giải quyết bởi tương phản.

**Giới hạn quan sát:** đã xem ảnh tiền xử lý của cả 5 trang ở biến thể kênh đỏ và vùng sơ đồ rủi ro ở ảnh xám. OCR trang 40 vẫn làm vỡ nhiều nhãn nhỏ (ví dụ `Regular Time` bị đọc `Requiar Time` ở kênh đỏ); một số nhãn đọc xấu hơn pilot cũ. Engine báo “Image too small to scale”/“Line cannot be recognized” cho thành phần nhỏ ở trang 40 ảnh xám/kênh đỏ. Không vì nhận được MAIN mà coi cây phân cấp/quan hệ cha-con đã được phục hồi. Cắt lề cố định còn có thể bỏ nội dung sát mép ở trang khác; chưa được kiểm chứng cho toàn tài liệu.

Kênh đỏ tốt nhất **trên đúng mẫu phát triển này**, chưa phải cấu hình được xác nhận trên trang mới hoặc toàn bộ 49 trang. Đây không phải phép đo độc lập; giữ nguyên pilot cũ, không cập nhật ngược điểm cũ và chưa duyệt tài liệu. Chưa đổi engine/ngôn ngữ/DPI, chưa thử OCR code/công thức, chưa tích hợp vào ingestion hoặc tạo chunk/embedding. Không có cơ sở bật tiền xử lý cố định cho mọi PDF. Các thời gian `elapsed_s` của biến thể chỉ tính OCR/trích chữ, chưa tính render/tiền xử lý/lưu ảnh; **không so trực tiếp tốc độ với pilot cũ**, vốn tính cả render trang.

Experiment: `experiments/20261106_ocr_ktlt_preprocess.json` ghi tham số, hash pilot/model, cả 3 biến thể, chữ trong ROI, lỗi, kiểm tra từ khóa và các cảnh báo. Ảnh/text+bbox nguyên bản nằm ở `runtime/ocr_trials/ktlt_preprocess_20261106/{crop,gray_autocontrast,red_autocontrast}/`, có hash tham chiếu. Kiểm tra cuối: hash DB và experiment pilot cũ không đổi, nguồn gốc/bản bất biến vẫn đúng checksum, KTLT vẫn needs_review, 143 processed/49 needs_review, snapshot `7450bd84…`, integrity `ok`. Không gọi API hoặc đổi dependency/code ứng dụng. Chỉ kiểm tra artifact, số đo, ảnh đối chiếu và diff; không chạy lại bộ test/Ruff vì không sửa code.

**OCR mẫu KTLT (06/11/2026):** đã thử đúng **5 trang PDF: 8, 16, 24, 40, 47** của `lec1._ktlt_9.7m.pdf` (nguồn SHA-256 `bb3e464968060557ce234b0b445a12862f9dde94cff987de27bb1b3eadffc801`). Trang mẫu gồm văn bản Việt/Anh, tiêu đề, sơ đồ CPU, sơ đồ phân cấp và chữ trên nền màu; chưa có mẫu mã chương trình để kết luận về OCR code. Dùng PyMuPDF/MuPDF **1.28.2**, OCR full-page 300 DPI, `vie+eng`, qua engine OCR đi kèm MuPDF. Máy không có `tesseract.exe` và OCR Windows chỉ có English; lần thử này chạy được bằng cách cung cấp trực tiếp 2 model ngôn ngữ, không cài ứng dụng hệ thống hay đổi dependency/lock của dự án.

Model từ [kho chính thức tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), pin commit `87416418657359cb625c412a48b6e1d6d41c29bd`: `vie.traineddata` 531.275 byte và `eng.traineddata` 4.113.088 byte, lưu ở `runtime/ocr_models/tessdata_fast/` cùng manifest nguồn/hash. Tham khảo [dữ liệu ngôn ngữ Tesseract](https://tesseract-ocr.github.io/tessdoc/Data-Files) và [API OCR của PyMuPDF](https://pymupdf.readthedocs.io/en/latest/page.html#Page.get_textpage_ocr). Việc tải model chỉ tải dữ liệu nhận dạng; **không gửi PDF/nội dung học liệu lên mạng, không gọi API trả phí**.

| Trang PDF | Chữ/số native → sau OCR | Thời gian OCR thành công | CER / WER trên vùng chép tay |
|---|---:|---:|---:|
| 8 — CPU/PC/IR | 0 → 318 | 0,733 giây | 6,23% / 32,79% |
| 16 — tiêu đề song ngữ | 0 → 100 | 0,478 giây | 7,14% / 42,86% |
| 24 — hướng đối tượng | 0 → 409 | 0,686 giây | 1,20% / 8,82% |
| 40 — sơ đồ phân cấp | 0 → 326 | 0,741 giây | 2,34% / 15,38% |
| 47 — kiểm thử | 0 → 215 | 0,767 giây | 23,53% / 30,00% |

Đã render và xem toàn bộ 5 trang mẫu rồi đối chiếu chữ OCR. Tổng thu **1.368 ký tự chữ/số**, cả 5 vượt ngưỡng 40 nhưng **chưa đủ điều kiện coi nội dung đạt**. Thời gian trên chỉ tính 5 lượt OCR thành công (tổng 3,405 giây, trung vị 0,733 giây), không tính tải model/render và lần lấy TextPage đầu tiên lỗi do Page tạm hết vòng đời; lần chạy lại giữ đối tượng Page trong suốt bước trích xuất. Không sửa PDF để chèn lớp chữ hoặc thay thế bản gốc.

**Đo lỗi có giới hạn:** tự chép tay 5 vùng (đầu trang/nội dung/ô Debugging) sau khi xem ảnh và OCR; tổng **676 ký tự chuẩn, 138 từ chuẩn** sau chuẩn hóa. Unicode NFC + casefold, đổi ký tự không phải chữ/số thành khoảng trắng, gộp whitespace; giữ nguyên dấu tiếng Việt. Chọn từ OCR bằng tâm bbox nằm trong ROI đã ghi; CER gồm cả khoảng trắng đã chuẩn hóa, WER theo từ cách trắng. Tổng 38 phép sửa ký tự / 676 = **CER 5,62%**; 33 phép sửa từ / 138 = **WER 23,91%**. Đây là mẫu nhỏ được chọn sau khi xem kết quả, không phải benchmark độc lập hoặc độ lỗi toàn bộ 5 trang/49 trang. Không chuyển thành tuyên bố “độ chính xác OCR 94,38%”.

Lỗi quan sát: mất dấu (`Các mô thức` thành `Cac mo thưc`), dính từ (`từbộnhớchính`), nhận sai dấu ở `đối tượng`, nhận nhiễu đường viền/logo. Trang 40 mất nhãn **MAIN** trong text và không bảo toàn cây quan hệ cha-con; trang 47 mất từ **Debugging** trên nền màu. Bbox từ được lưu để đối chiếu không gian, nhưng chưa có suy luận cấu trúc sơ đồ. Chưa OCR công thức/code và chưa thử cải thiện ảnh hoặc cấu hình khác; không kết luận model tốt nhất.

Kết quả máy đọc tại `experiments/20261106_ocr_ktlt_pilot.json`: tham số, nguồn/model pin + SHA-256, thời gian, ROI, bản chép tay và số lỗi. Chữ OCR nguyên bản + bbox ở `runtime/ocr_trials/ktlt_20261106/page_*.json`, ảnh trang mẫu `page_*.png`; các artifact runtime có hash tham chiếu trong experiment, không đưa model/ảnh/PDF vào Git. Giữ dữ liệu riêng của pilot, **chưa tích hợp OCR vào ingestion**, chưa tạo chunk/embedding mới và chưa duyệt tài liệu. DB hash không đổi, KTLT vẫn `needs_review`, trạng thái vẫn 143 processed/49 needs_review, snapshot vẫn `7450bd84…`, nguồn gốc/bản bất biến đúng hash, SQLite integrity `ok`.

Kết luận: OCR cục bộ phục hồi được chữ ở cả 5 mẫu, song chất lượng dấu, tách từ và vùng hình chưa đủ để tự công bố. Bước nhỏ hợp lý sau pilot là cải thiện/đối chiếu các vùng chữ và nền màu trên cùng mẫu trước khi cân nhắc OCR đủ 49 trang; chưa tự mở rộng sang Presto hay Office. Lần này không sửa code ứng dụng, nên không chạy lại bộ test/Ruff/API chỉ để lập báo cáo; đã kiểm tra JSON, số đo, provenance/hash và diff.

**Rà 49 PDF đang chờ duyệt (06/11/2026):** kiểm tra đúng 49 version `needs_review` trong DB bằng SQLite `mode=ro`; không mở `Storage` để tránh khởi tạo/ghi schema. Tất cả có artifact, bố cục `page-text`, tổng **2.124 trang / 2.034 chunk chưa công bố**, thuộc **11 môn** (Android 19, BigData 11, Hệ phân tán 5, TTUD 5, CTDL&TT 3, mỗi môn CNW/Hệ nhúng/IoT/KTLT/Nhập môn CNTT/Điện tử 1). Đã đọc summary, lý do review và stream regions của đúng 49 artifact; không nạp toàn chunks JSONL hoặc quét backup/cache. Đối chiếu SHA-256 của cả nguồn gốc và bản nguồn bất biến: **49/49 khớp checksum DB**.

Đã kiểm tra lớp chữ trên **toàn bộ 2.124 trang**: **635 trang dưới 40 ký tự chữ/số**, khớp chính xác số giữ lại bởi gate cũ; trong đó **93 trang không có ký tự chữ/số**, không đồng nghĩa trang trắng. Cả 49 đều vượt ngưỡng 15% trang ít chữ; KTLT còn không có chunk. Chưa thay ngưỡng hoặc tự duyệt lại. Có 57 trang có ít nhất 5 ký tự Unicode riêng/thay thế, tập trung ở 2 file Hệ phân tán; các mã thường gặp là glyph bullet/biểu tượng, không đủ để kết luận toàn bộ văn bản hỏng font.

**Đối chiếu hình ảnh:** render và xem 2 trang/file (một trang ít chữ, một trang nhiều chữ), cộng xem thêm các trang rủi ro ở Presto/KTLT và đủ 4 trang bài tập HTML/CSS: **106 trang phân biệt đã xem**, 108 lượt render (2 trang lặp). Đây là phân loại kỹ thuật từng file và lấy mẫu nội dung, **chưa đọc hiểu/xác minh từng trang, mọi công thức hoặc sơ đồ**. Tỷ lệ diện tích ảnh không dùng để kết luận scan: nhiều slide có ảnh nền phủ trang nhưng vẫn có lớp chữ đúng.

Ưu tiên xử lý: (1) **KTLT** là PDF ảnh không có lớp chữ ở 49/49 trang, nên cần OCR hoặc bản slide có chữ; (2) **Presto** có 25/52 trang không có lớp chữ, trong đó mẫu p19 và p43 có nội dung sơ đồ/so sánh, cần phục hồi nội dung ảnh có kiểm chứng; (3) các file còn lại dùng native text kết hợp rà/OCR chọn lọc vùng ảnh, mã và bảng theo nhu cầu, không OCR đại trà. **IoT có 255/349 trang đạt ngưỡng chữ**, không phải toàn bộ 349 trang mất chữ. Với công thức, đồ thị, mạch và quan hệ mũi tên, OCR nhãn đơn thuần không chứng minh đã hiểu đúng cấu trúc. Bài tập HTML/CSS chủ yếu là nhiệm vụ và đường dẫn, chưa phải nội dung học liệu ở các trang web được dẫn; không tự tải các nguồn ngoài.

<details>
<summary>Chi tiết từng PDF và trang đã xem</summary>

Số trang bắt đầu từ 1, tính theo PDF. Các nhận xét là hướng xử lý, **không phải quyết định duyệt**. Ngoài hai trang trong bảng: Presto xem thêm p1/19/43; KTLT p8/24/40; HTML/CSS p3/4.

| # | Môn | PDF | Trang ít chữ / tổng | Chunk hiện có | Trang đã xem | Nhận xét / hướng xử lý |
|---|---|---|---:|---:|---|---|
| 1 | it4785 | `Chapter 0 -Introduction.pdf` | 7/16 | 16 | 14, 16 | Ảnh ví dụ ứng dụng; chữ mục tiêu môn đọc được. |
| 2 | it4785 | `Chapter 1.1 - Android Introduction.pdf` | 6/32 | 32 | 26, 28 | Trang chuyển mục; kiểm tra các trang ít chữ còn lại. |
| 3 | it4785 | `Chapter 1.2 - Build Your First App.pdf` | 8/29 | 29 | 5, 16 | Trang chuyển mục và hướng dẫn có ảnh thiết bị. |
| 4 | it4785 | `Chapter 1.3 - ConstraintLayout-Lab.pdf` | 7/17 | 16 | 16, 3 | Ảnh giao diện chứa chữ; cần đối chiếu/OCR vùng ảnh. |
| 5 | it4785 | `Chapter 1.3 - Layout.pdf` | 18/67 | 67 | 66, 33 | Ảnh XML/IDE chứa mã; ưu tiên trích mã từ nguồn chữ hoặc OCR chọn lọc. |
| 6 | it4785 | `Chapter 1.4 - Text and Scrolling View.pdf` | 6/24 | 24 | 21, 9 | Ảnh giao diện; phần mô tả thuộc tính có chữ. |
| 7 | it4785 | `Chapter 2.1. Activities and Intent.pdf` | 9/51 | 51 | 8, 26 | Ảnh ứng dụng và sơ đồ luồng Activity. |
| 8 | it4785 | `Chapter 2.2. Activity life cycle and state.pdf` | 7/40 | 40 | 7, 21 | Sơ đồ vòng đời dạng ảnh; cần giữ quan hệ và nhãn. |
| 9 | it4785 | `Chapter 2.3. Implicit Intent.pdf` | 7/36 | 36 | 34, 30 | Trang Learn more ít chữ; nội dung Intent đọc được. |
| 10 | it4785 | `Chapter 3.1 The Android Studio debugger.pdf` | 7/29 | 29 | 19, 24 | Ảnh debugger chứa thao tác; OCR vùng ảnh nếu cần hỏi chi tiết. |
| 11 | it4785 | `Chapter 4.2. Input Control.pdf` | 9/35 | 35 | 33, 25 | Trang END ít chữ; rà ảnh input ở các trang khác. |
| 12 | it4785 | `Chapter 4.3. Menu and Picker.pdf` | 12/60 | 60 | 6, 30 | Trang Overview ít chữ; rà các ảnh Menu/Picker. |
| 13 | it4785 | `Chapter 4.4. User Navigation.pdf` | 9/41 | 41 | 24, 23 | Ảnh navigation; có hướng dẫn triển khai bằng chữ. |
| 14 | it4785 | `Chapter 4.5. View model.pdf` | 9/23 | 23 | 9, 18 | Mã XML nằm trong ảnh; ưu tiên nguồn code hoặc OCR chọn lọc. |
| 15 | it4785 | `Chapter 4.6. Recycle View.pdf` | 6/29 | 29 | 8, 7 | Sơ đồ RecyclerView; cần đối chiếu nhãn và mũi tên. |
| 16 | it4785 | `Chapter 4.7. Fragment.pdf` | 5/16 | 16 | 11, 5 | Sơ đồ lifecycle bị thiếu chữ native; kiểm tra ảnh quan hệ. |
| 17 | it4785 | `Chapter 7.2. Internet Connection.pdf` | 10/39 | 39 | 14, 30 | Trang Create URI ít chữ; có mã OkHttp đọc được. |
| 18 | it4785 | `Chapter 8. Advance Location.pdf` | 9/47 | 47 | 5, 45 | Trang Overview; kiểm tra code và ký hiệu ở trang nội dung. |
| 19 | it4785 | `Chapter 9. Share Preference.pdf` | 4/24 | 24 | 3, 7 | Trang chuyển mục; phần so sánh Shared Preferences đọc được. |
| 20 | it4931 | `10_big_data_analysis_1.4m.pdf` | 4/10 | 9 | 8, 3 | Trang Demo ít chữ; cần xem trang không có chữ trước duyệt. |
| 21 | it4931 | `1_introduction_to_big_data_management_and_processing_14.6m.pdf` | 16/42 | 43 | 31, 40 | Infographic chứa chữ; chưa thể trả lời đầy đủ từ native text. |
| 22 | it4931 | `2_hadoop_ecosystem_4.2m.pdf` | 12/41 | 40 | 21, 4 | Sơ đồ Word Count; cần mô tả quan hệ, không chỉ OCR nhãn. |
| 23 | it4931 | `3.1_file_systems_1.9m.pdf` | 5/19 | 18 | 3, 14 | Ảnh logo và ví dụ; phần ngữ nghĩa chia sẻ file có chữ. |
| 24 | it4931 | `3.3_hdfs_4.6m.pdf` | 10/32 | 31 | 17, 29 | Bảng lệnh HDFS trong ảnh; ưu tiên phục hồi bảng/code có cấu trúc. |
| 25 | it4931 | `4.1_intro_nosql_9.1m.pdf` | 12/45 | 44 | 5, 44 | Sơ đồ OLTP/OLAP dạng ảnh; phần mô tả native còn. |
| 26 | it4931 | `4.2_cap_theorem_4.3m.pdf` | 4/24 | 23 | 10, 9 | Sơ đồ CAP chứa chữ trong ảnh; đối chiếu các điều kiện. |
| 27 | it4931 | `4.3_amazon_dynamodb_1.5m.pdf` | 3/18 | 17 | 2, 15 | Trang chuyển mục; bảng technical summary đọc được. |
| 28 | it4931 | `4.6_presto_4.4m.pdf` | 34/52 | 27 | 42, 36 | Ưu tiên cao: 25/52 trang không có chữ; mẫu p19/43 có sơ đồ, không phải trang trắng. |
| 29 | it4931 | `8_spark_streaming_22.2m.pdf` | 21/48 | 47 | 41, 3 | Ảnh kết quả chương trình; chữ trong ảnh chưa có trong native text. |
| 30 | it4931 | `9_lambda_data_processing_architecture_3.2m.pdf` | 10/14 | 14 | 9, 10 | Sơ đồ Spark/Lambda; cần mô tả đường đi dữ liệu. |
| 31 | it4409 | `ex1._html,_css_.6m.pdf` | 1/4 | 4 | 1, 2 | Đã xem đủ 4 trang: giao nhiệm vụ và URL; không tự thu thập nội dung ngoài link. |
| 32 | it3011 | `IT3011_week02_chapter2_dequy_dequy_co_nho_2.7m.pdf` | 4/26 | 25 | 16, 9 | Ảnh mã Tháp Hà Nội; cần nguồn code hoặc OCR có kiểm tra cú pháp. |
| 33 | it3011 | `IT3011_week04_chapter2_nhanh_va_can_1.9m.pdf` | 3/13 | 12 | 2, 8 | Trang chuyển mục; nội dung bài toán có công thức cần kiểm tra. |
| 34 | it3011 | `IT3011_week06_dynamic_programming_2.0m.pdf` | 4/24 | 22 | 7, 9 | Mã giả DP nằm trong ảnh; giữ thụt dòng và điều kiện khi phục hồi. |
| 35 | it4210 | `embedded_system-2024.2-chap1_1.3m.pdf` | 6/31 | 31 | 11, 27 | Ảnh ví dụ thiết bị; phần khái niệm có chữ. |
| 36 | it4611 | `02-tientrinh-traodoithongtin_4.2m.pdf` | 28/118 | 118 | 11, 42 | Ảnh mã chương trình; có ký tự font đặc biệt, cần phân biệt bullet và toán tử. |
| 37 | it4611 | `03-dinhdanh_2.7m.pdf` | 32/82 | 82 | 79, 65 | Sơ đồ hash và bảng DNS; kiểm tra nhãn/bố cục, ký tự font đặc biệt. |
| 38 | it4611 | `04-dongbohoa-vie_9.1m.pdf` | 25/53 | 53 | 47, 21 | Sơ đồ RING/Lamport; OCR nhãn chưa đủ khôi phục quan hệ. |
| 39 | it4611 | `05-nhanban-nhatquan_3.4m.pdf` | 19/74 | 74 | 3, 73 | Ảnh minh họa nhân bản; có chữ mô tả quorum. |
| 40 | it4611 | `07-cloudcomputing-eng_4.9m.pdf` | 8/33 | 33 | 11, 28 | Sơ đồ phân lớp; phần mô tả provisioning có chữ. |
| 41 | it4735 | `it4735_iot_va_ung_dung_v2025_16.1m.pdf` | 94/349 | 349 | 19, 165 | Có chữ native ở 255/349 trang đạt ngưỡng; rà sơ đồ/ảnh code chọn lọc, chưa OCR cả file. |
| 42 | it3040 | `lec1._ktlt_9.7m.pdf` | 49/49 | 0 | 47, 1 | Ưu tiên cao: 49/49 trang không có chữ, 0 chunk; cần OCR hoặc bản slide có text. |
| 43 | it2000 | `Bai 14-Demo quan tri du an.pdf` | 8/33 | 33 | 32, 24 | Ảnh minh họa quản trị; nội dung hướng dẫn báo cáo đọc được. |
| 44 | it3170 | `week10-chap5-graph-algorithms_DFS_3.7m.pdf` | 30/50 | 49 | 37, 5 | Đồ thị DFS và bảng kết quả trong ảnh; cần mô tả cấu trúc. |
| 45 | it3170 | `week11-chap5-graph-algorithms_sum_path_on_tree_1.6m.pdf` | 3/14 | 13 | 2, 11 | Trang chuyển mục; công thức và giả mã cần kiểm tra. |
| 46 | it3170 | `week12-chap5-MaxFlow-max-matching-Hungarian_3.5m.pdf` | 12/38 | 37 | 31, 24 | Đồ thị/công thức matching trong ảnh; không suy cạnh/trọng số từ text thiếu. |
| 47 | it3170 | `week2-chap2-advanced-data-structures_1.6m.pdf` | 3/15 | 14 | 2, 12 | Trang chuyển mục; đối chiếu mã thuật toán và ký hiệu. |
| 48 | it3170 | `week5-chap3-recursion-branch-and-bound-cvrp_1.8m.pdf` | 6/28 | 27 | 2, 11 | Trang chuyển mục; kiểm tra mã và sơ đồ định tuyến. |
| 49 | it3420 | `chuong_2_-_diode_5.9m.pdf` | 14/90 | 91 | 61, 69 | Sơ đồ mạch, đồ thị và công thức; cần kiểm tra kỹ thuật, OCR thuần chưa đủ. |

</details>

Không chạy ingestion, OCR hoặc API trong lần rà này; không sửa PDF, artifact, nhãn benchmark, trạng thái review hoặc snapshot. Kiểm tra cuối: hash DB không đổi, 49/49 nguồn gốc và bản bất biến vẫn đúng hash, trạng thái vẫn 143 processed/49 needs_review, snapshot hoạt động vẫn `7450bd84…`, SQLite integrity `ok`. Chưa kiểm tra lại Office vì đây là đợt rà PDF; pipeline Office vẫn chưa triển khai. Bước nhỏ tiếp theo được đề xuất là **thử OCR vài trang KTLT vào đầu ra mới, đối chiếu thủ công trước khi mở rộng**, chưa tự thực hiện trong lần rà. Hình và dữ liệu trung gian chỉ dùng tạm để kiểm tra, không sinh báo cáo/script song song với README.


**So sánh câu trả lời trước/sau rerank (06/11/2026):** mở tùy chọn `--answers --rerank-model gpt-4o-mini` trên debug/dev. Dùng chung `rag.answer_question`: lấy 10 ứng viên, rerank, chọn top-5 rồi mới dựng context/cấp mã E# và sinh trả lời. Rerank tắt mặc định, UI/CLI hỏi đáp thông thường chưa bật; split test tiếp tục bị chặn khi yêu cầu rerank. Lỗi rerank dừng lượt hỏi dưới dạng `service_error`, không tự dùng baseline. Mỗi run lưu cấu hình rerank, ID ứng viên trước xếp hạng, hoán vị, usage và latency riêng; báo cáo chấm lưu latency hỏi đáp và latency judge riêng.

Đã chạy **52 lượt hỏi mới**: baseline và rerank cho cùng 22 debug + 4 dev, OpenAI `gpt-4o-mini` cho generation/judge/rerank; model generation thực tế `gpt-4o-mini-2024-07-18`. Cùng snapshot `7450bd84…`, prompt `grounded-json-v1`, context 4.000 token, top-k 5, lọc môn, không gộp trùng. Đã kiểm tra từng cặp: baseline top-5 đúng bằng 5 ứng viên đầu trước rerank, candidate lấy đúng 5 ID đầu của hoán vị; không có đáp án/nhãn trong đầu vào reranker. Snapshot được ghim trong toàn lượt đánh giá; generation giữ tham số sampling hiện có (không đặt temperature/seed), judge và rerank temperature 0.

| Bộ / nhánh | Grounded / toàn bộ câu có đáp án | Partial | Wrong/ungrounded | Bị chặn citation | Từ chối đúng câu thiếu dữ kiện |
|---|---:|---:|---:|---:|---:|
| Debug / baseline | 15/20 (75%) | 3 | 1 | 1 | 2/2 |
| Debug / rerank | 17/20 (85%) | 3 | 0 | 0 | 2/2 |
| Dev / baseline | 4/4 (100%) | 0 | 0 | 0 | — |
| Dev / rerank | 3/4 (75%) | 0 | 0 | 1 | — |

Không có judge error trong 4 lượt đánh giá. JSON `grounded_rate` chỉ chia trên câu có đáp án đã chấm: debug baseline 15/19 (78,9%), debug rerank 17/20 (85%); dev baseline 4/4 và dev rerank 3/3 đều là 100%. **Không dùng 3/3 để bỏ qua O02 bị chặn**; bảng trên giữ mẫu số 4 và báo 3/4. Kết quả mới lưu riêng ở `experiments/20261106_answer_hybrid_{baseline,rerank}_{debug,dev}.json`, không ghi đè các phép đo 29/10 hoặc test v2.

| Bộ | Trung vị hỏi đáp baseline → rerank | Trung vị bao gồm cả chấm judge |
|---|---:|---:|
| Debug (22 câu) | 2,131 → 3,163 giây | 3,682 → 4,788 giây |
| Dev (4 câu) | 2,600 → 3,744 giây | 4,241 → 5,238 giây |

Thời gian hỏi đáp tính từ đầu `answer_question` qua retrieval/context/generation (và rerank khi bật), trước ghi DB; judge là bước đánh giá offline, không phải thời gian chờ trên UI. Đây là trung vị theo từng split trong một lần chạy, không phải SLA hoặc khoảng tin cậy.

**Đối chiếu các trường hợp thay đổi:** P07 baseline từ chối khi nguồn chuẩn nằm ngoài top-5; rerank đưa định nghĩa mạng lên E1 và sinh đúng điều kiện đỉnh phát không có cung đi vào/đỉnh thu không có cung đi ra, khớp đoạn trích. P05 vẫn grounded ở cả hai dù nguồn đúng đổi từ E1 sang E2. Q04 baseline bị chặn `missing_citation` + `uncited_paragraph`; rerank trả lời định nghĩa cây khung có E1 hỗ trợ (top-5 có thay đổi), nhưng chưa thể quy hết cải thiện cho rerank vì generation chỉ chạy một lần mỗi nhánh. P04/C03/C04 vẫn partial, không được cứu chỉ nhờ đổi thứ tự. Dev O02 baseline grounded, nhánh rerank bị chặn cũng bởi `missing_citation` + `uncited_paragraph`; đối chiếu DB cho thấy **top-5, thứ tự và toàn bộ evidence/context của O02 giống hệt nhau** (hoán vị 1..10), nên không có bằng chứng quy lỗi này cho suy giảm retrieval. Metadata của response bị chặn vẫn lưu đúng model/token theo cập nhật log 06/11.

Kết luận: đã thấy P07 cải thiện thực tế ở câu trả lời, debug tăng 2 câu đạt đầy đủ, nhưng dev quan sát giảm 1 câu do lỗi citation và pipeline tăng khoảng 1 giây. Phép đo gồm một lần generation + LLM judge mỗi nhánh, có biến động ngay cả với context giống nhau; không kết luận reranker cải thiện tổng quát hoặc là nguyên nhân duy nhất của chênh lệch. **Giữ tắt mặc định**, chưa triển khai trên UI và chưa chạy test v2/câu mới. Muốn quyết định bật cần phép đo lặp có kiểm soát trên dev trước. Không sửa prompt, nhãn hay điểm từ kết quả này. Đã kiểm chứng **53 test + 35 subtest**, Ruff check/format, lock và diff check đạt; checksum benchmark không đổi, DB chỉ thêm đúng 52 query run được tham chiếu bởi 4 experiment, snapshot hoạt động giữ nguyên, SQLite integrity `ok`.

CLI tái lập: `.\.venv\Scripts\python.exe -B -X utf8 evaluate.py --answers --method hybrid --split debug` và cùng lệnh thêm `--rerank-model gpt-4o-mini` (đổi `--split dev` cho dev). Các lệnh có phí API, ghi run vào DB và tạo đầu ra mới. `--answers` từ chối `--deduplicate`/`--all-subjects` vì luồng chấm hiện chưa hỗ trợ hai tùy chọn này, tránh báo sai cấu hình thực chạy.

**Thử reranker cho hybrid (06/11/2026):** thêm `retrieval.rerank` và tùy chọn `evaluate.py --rerank-model gpt-4o-mini`, chỉ cho retrieval debug/dev. Reranker OpenAI listwise dùng prompt `listwise-permutation-v1`, temperature 0, nhận câu hỏi và **10 đoạn ứng viên hybrid**, không nhận đáp án, nhãn, điểm hoặc kết quả judge. Chỉ chấp nhận hoán vị đầy đủ các ID được cấp; không thêm/bỏ đoạn, không tự fallback khi lỗi API/JSON/hoán vị. Snapshot `7450bd84…`, nhãn, phạm vi lọc môn và corpus không đổi. Thứ hạng baseline và sau rerank được lưu trong **cùng lần truy xuất**, cùng tập ứng viên, kèm latency/model/usage; trường `score` vẫn là điểm retriever ban đầu, không phải điểm reranker. UI/RAG và retrieval mặc định chưa bật reranker.

| Bộ đánh giá | Hybrid trước: R@5 / MRR@10 | Sau rerank: R@5 / MRR@10 | Trung vị thời gian trước → sau |
|---|---:|---:|---:|
| Debug, 20 câu có nhãn | 0,900 / 0,7933 | **0,950 / 0,8917** | 0,741 → 1,776 giây |
| Dev, 4 câu OOP | 1,000 / 1,000 | 1,000 / 1,000 | 0,666 → 1,644 giây |

Latency tính trên mọi câu trong từng split (22 debug gồm 2 câu thiếu dữ kiện, 4 dev); bước rerank riêng có trung vị 1,022 giây/debug và 0,919 giây/dev. Đã gọi 26 lượt rerank thật, model trả `gpt-4o-mini-2024-07-18`, tổng **40.839 token vào + 728 token ra = 41.567 token** (riêng reranker; không gồm embedding câu hỏi). Không quy đổi thành phí khi chưa đối chiếu đơn giá/hóa đơn. Kết quả tại `experiments/20261106_rerank_hybrid_{debug,dev}.json`: đã kiểm tra checksum dataset, tính lại chỉ số và xác nhận mọi danh sách sau rerank là hoán vị đúng của baseline.

**Theo từng câu:** P07 từ hạng **6 → 1**, đưa đúng định nghĩa đỉnh phát/thu (`chap10_1.5m.pdf` trang 2, trên trái) vào top-5. P03/P06/P08 từ 2→1, C04 từ 5→3. Có suy giảm **P05 từ 1→2**: reranker đưa định nghĩa đường đi ngắn nhất lên trước đoạn nêu điều kiện trọng số không âm của Dijkstra. Không câu nào mất bằng chứng khỏi top-5 so với baseline trong lần chạy này. P04 vẫn không có bằng chứng chuẩn trong cả 10 ứng viên nên bước chỉ đổi thứ tự không cứu được. Đã đọc các đoạn top đầu của P07/P05 để đối chiếu, không chỉ dựa trên số đo.

Kết luận: ứng viên cải thiện thứ hạng trên debug và không đổi chỉ số dev trong **một lần chạy**, nhưng dev chỉ có 4 câu cùng môn và thêm khoảng 1 giây/lượt. Chưa chấm câu trả lời sau rerank hoặc đo trên câu mới; không suy ra chất lượng generation hay cải thiện toàn bộ môn. Giữ ở chế độ thử nghiệm, chưa bật mặc định, không chạy lại test v2 và không chọn tham số từ test. Kiểm tra offline: **50 test + 35 subtest**, Ruff check/format và lock đạt; test bao gồm giữ nguyên ứng viên/metadata, từ chối JSON/hoán vị sai, lỗi API được ẩn nội dung nhạy cảm, so baseline và candidate trên cùng dữ liệu, chặn chạy thử với split test.

CLI tái lập (có phí OpenAI, đầu ra mới tự sinh tên): `.\.venv\Scripts\python.exe -B -X utf8 evaluate.py --method hybrid --split debug --rerank-model gpt-4o-mini` (đổi `--split dev` để đo dev). Không nạp lại corpus hoặc dựng embedding index. Không có query run mới (mới nhất vẫn 05/11); DB có hash file thay đổi do mở `Storage` khởi tạo, đã kiểm tra chỉ hai bộ đếm header SQLite tăng 2, nội dung còn lại khớp hash trước đó khi chuẩn hóa bộ đếm. Snapshot hoạt động giữ nguyên, SQLite integrity `ok`, checksum hai benchmark không đổi.

**Log citation bị chặn (06/11/2026):** giữ nguyên điều kiện kiểm tra, trạng thái `service_error`, thông báo chung và không hiển thị câu trả lời bị loại. `rag.generate_answer` nay trả kèm `validation_errors` (danh sách mã lỗi, có thể nhiều mã cùng lúc), model thực tế và usage do API trả về; `save_run` lưu cùng kết quả trong SQLite, không cần đổi schema. Không lưu câu trả lời thô hoặc URL/mã nguồn không hợp lệ trong log. `evaluate.py --answers` ghi thêm `run_id`, `validation_errors` cùng model/usage; lượt bị chặn vẫn là `not_sent`, không gửi judge và không được tính là câu đạt.

| Mã trong `validation_errors` | Ý nghĩa |
|---|---|
| `empty_answer` | Câu trả lời rỗng sau khi bỏ khoảng trắng |
| `missing_citation` | Không có mã nguồn dạng [E#] |
| `unknown_citation` | Có mã nguồn không thuộc tập bằng chứng backend đã cấp |
| `uncited_paragraph` | Có đoạn văn không chứa mã nguồn |
| `forbidden_link` | Câu trả lời có URL hoặc đường dẫn thuộc quy tắc chặn hiện tại |

Đã kiểm tra offline trên fixture split debug: 8 tình huống bị chặn × 2 provider OpenAI/DeepSeek (kể cả nhiều lỗi đồng thời); xác nhận DB giữ mã lỗi/model/token, không giữ nội dung bị loại, và đầu ra đánh giá giữ run ID/diagnostics nhưng không gọi judge. **47 test + 26 subtest**, Ruff check/format, `uv lock --locked` và diff check đạt. Không gọi API thật hay chạy lại bộ test v2, không đổi prompt/retrieval/corpus/nhãn. Các lượt lỗi lịch sử 05/11 vẫn thiếu metadata và không được điền bù từ suy đoán. Lần cập nhật chỉ bổ sung chẩn đoán các response có cấu trúc hợp lệ nhưng bị chặn citation; không cam kết khôi phục usage của lỗi kết nối hoặc response sai cấu trúc. Kiểm tra mã citation cũng chưa chứng minh phát biểu được nguồn hỗ trợ về ngữ nghĩa (như T5).

**Đối chiếu chi tiết test v2 (05/11/2026, sau lần chấm):** rà đúng T5/T29/T30 ở cả ba phương pháp (9 câu trả lời), 5 lượt bị chặn citation và 2 lỗi judge. Đọc DB bằng SQLite `mode=ro`; đối chiếu checksum và xem ảnh render 7 trang nguồn: tài liệu Hệ nhúng `embedded_system-2024.2-chap3_4.0m.pdf` trang 13/17, HĐH `ch01_3.9m.pdf` trang 14/15/16/17/22. Số trang là trang PDF, bắt đầu từ 1. Không gọi API, chạy lại generation/judge, sửa code hoặc thay điểm/nhãn trong lần đối chiếu này.

| Câu | Kết luận đối chiếu | Phân loại |
|---|---|---|
| T5 — cấu hình STM32F429ZIT6 | Trang 13 có 180 MHz, 2 MB Flash, 256 KB + 4 KB SRAM, FPU/DSP; trang 17 mới nêu ARM Cortex-M4. Dense có trang 17 ở E3 nhưng chỉ dẫn E1/trang 13. Hybrid chỉ dẫn E4/trang 13; E2 nói Cortex-M4 của chip **ZGT6**, không phải ZIT6, nên không đủ để suy rộng trong phạm vi context đó. BM25 không tìm được trang cấu hình cần thiết và từ chối. | Dense: thông tin có trong context nhưng thiếu citation đúng; hybrid: chi tiết Cortex-M4 chưa được context hỗ trợ trực tiếp cho đúng chip. Theo rubric citation nghiêm ngặt, cả hai chưa đạt grounded hoàn toàn dù judge chấm grounded. BM25 là bỏ sót bằng chứng, không phải API lỗi. |
| T29 — vị trí HĐH | Trang 14 ghi HĐH nằm giữa phần cứng và ứng dụng. BM25 không lấy được trang này, nói về quản lý tài nguyên/giả lập máy ảo nên không trả lời trúng ý hỏi. Dense cũng thiếu trang và từ chối. Hybrid lấy đúng trang 14 ở E4, trả lời và dẫn đúng. | BM25: lỗi retrieval kèm trả lời lệch trọng tâm; judge chấm partial còn rộng. Dense: lỗi retrieval dẫn tới không trả lời được; không bịa. Hybrid: đúng nguồn và đúng ý. |
| T30 — hai mục tiêu HĐH | Trang 15 mang tiêu đề **Mục tiêu**, có nội dung mà cả ba câu trả lời trích. Trang 16 chuyển sang **Chức năng hệ điều hành**; trang 17 liệt kê giả lập máy ảo/quản lý tài nguyên (đáp án tham khảo hiện tại), trang 22 giải thích quản lý tài nguyên. Câu hỏi dùng “hai mục tiêu” nhưng nhãn lấy nội dung chức năng. | Câu hỏi/đáp án/nhãn chưa thống nhất. Cả ba có nguồn hỗ trợ cách trả lời về mục tiêu; chưa đủ cơ sở coi đây là lỗi retrieval thuần túy hay model bịa. Một phiên bản sau cần hỏi rõ chức năng hoặc xác định tiêu chí chấp nhận mục tiêu; **không sửa v2 hay tính lại điểm hiện tại**. |

**Đính chính kết luận cũ:** T30 vẫn có Recall@5 = 0 theo nhãn v2 đã đóng băng, nhưng không được dùng để khẳng định “6/31 câu đều là lỗi truy xuất thật, không phải nhãn sai”. Lần rà này xác nhận T30 có vấn đề định nghĩa câu hỏi/nhãn; chưa rà lại T3/T13/T17/T18/T31 để xác nhận lại toàn bộ nhóm còn lại. Đây là giới hạn nhãn cần công bố bên cạnh bảng điểm, không phải lý do tự nâng điểm.

| Lượt bị chặn/chấm lỗi | Bằng chứng truy xuất theo nhãn v2 | Kết luận được log hỗ trợ |
|---|---|---|
| BM25 T2 (`88a7afc0…`), T10 (`4053cbe3…`) | Có 5 đoạn context nhưng không khớp nhóm bằng chứng chuẩn trong top-5. | Có cả khoảng trống retrieval và lỗi hợp đồng citation; không suy ra retrieval là nguyên nhân trực tiếp làm citation sai. |
| Dense T15 (`aa5a63c9…`), T20 (`d195f5a3…`); hybrid T15 (`ef2d9b96…`) | Recall@5 = 1; đúng bằng chứng ở hạng 1. T15: hướng dẫn DNS trang 100, bắt đầu bằng click đúp Server; T20: `08_Normalization.pdf` trang 12 nêu A→B, B→C. | Retrieval đã tìm đúng bằng chứng; lỗi xảy ra sau retrieval, tại bước kiểm tra câu trả lời/citation. Không quy các lượt này thành retrieval miss hoặc API mất kết nối. |
| BM25 T1 (`1bf5b5ce…`), hybrid T13 (`e8f412af…`) | Retrieval không khớp nhãn top-5; generation đã trả `insufficient_evidence`. | Judge trả cùng chuỗi `insufficient_evidence` làm verdict, nằm ngoài ba mức cho câu có đáp án, nên backend ghi `judge_error`. Đây là lỗi tuân thủ schema của judge, tách khỏi hành vi từ chối của generation. |

Cả 5 lỗi citation đều lưu cùng thông báo chung. Điều kiện trong `rag.generate_answer` có nhiều nhánh: không có mã [E#], mã ngoài tập được cấp, đoạn văn thiếu mã, hoặc chứa URL/đường dẫn. Câu trả lời thô, nhánh vi phạm và usage/model của các response bị chặn **không được lưu** trong DB/experiment hiện tại, vì exception xảy ra trước khi hàm trả kết quả. Do đó không thể xác định chính xác nhánh nào đã kích hoạt từng lượt hoặc thống kê đầy đủ token/phí từ riêng log này; không giả định usage rỗng nghĩa là không gọi API. Không tái gọi để đoán lại phản hồi lịch sử. Nếu cải tiến khả năng chẩn đoán sau này, cần ghi mã lý do validation riêng và kiểm chứng bằng debug/dev; giữ nguyên gate chặn câu trả lời không hợp lệ.

Phạm vi kiểm chứng là mẫu được chọn vì có bất đồng và các lượt lỗi, không phải chấm lại toàn bộ 96 lượt hay ước lượng tỷ lệ đồng thuận với judge. Giữ các kết quả gốc để tái lập; mọi sửa tiêu chí trong tương lai cần phiên bản riêng, không gọi bộ v2 đã phân tích là test chưa từng xem khi dùng nó để quyết định cải tiến.

**Sửa lỗi trước đánh giá test v2 (05/11/2026):** CLI `rag.py --provider` chọn cả provider lẫn model từ biến môi trường tương ứng (hoặc model mặc định của provider), tránh gửi model OpenAI sang DeepSeek và ngược lại. `Settings` mặc định đồng nhất OpenAI/gpt-4o-mini. Judge nhận JSON không phải object, nội dung rỗng hoặc response thiếu trường được ghi `judge_error` thay vì dừng cả lượt chấm. Kiểm tra lại: **45 test + 10 subtest**, Ruff check/format và `uv lock --locked` đạt; chưa thay corpus, nhãn hoặc retrieval.

**Chấm câu trả lời trên test v2 (05/11/2026):** đã chạy cả BM25/dense/hybrid trên đúng 32 câu test v2 (31 có đáp án + T16 thiếu dữ kiện), OpenAI `gpt-4o-mini` cho generation và judge. Giữ cố định snapshot `7450bd841a704888abbc08bcb66aa730`, top-k 5, context 4.000 token, prompt `grounded-json-v1`, không gộp trùng. Đã kiểm tra checksum benchmark, danh sách câu, tổng hợp verdict và log của cả 96 lượt hỏi; tất cả dùng cùng snapshot. Không tinh chỉnh cấu hình hoặc sửa nhãn sau khi xem kết quả.

| Phương pháp | Grounded / 31 câu có đáp án | Partial | Wrong/ungrounded | Bị chặn citation | Judge lỗi | Từ chối đúng T16 |
|---|---:|---:|---:|---:|---:|---:|
| BM25 | 19/31 (61,3%) | 3 | 6 | 2 | 1 | 1/1 |
| Dense | 21/31 (67,7%) | 2 | 6 | 2 | 0 | 1/1 |
| Hybrid | 22/31 (71,0%) | 5 | 2 | 1 | 1 | 1/1 |

Đây là tỷ lệ grounded được xác nhận trên **toàn bộ 31 câu có đáp án**, giữ các lượt lỗi trong mẫu số. `grounded_rate` trong JSON dùng riêng số câu có đáp án đã được judge chấm: BM25 19/28 (67,9%), dense 21/29 (72,4%), hybrid 22/29 (75,9%); không nhầm hai mẫu số. BM25 T2/T10, dense T15/T20 và hybrid T15 bị chặn vì citation không hợp lệ; không phải lỗi key/kết nối. Judge trả verdict ngoài tập (`insufficient_evidence`) cho BM25 T1 và hybrid T13, được ghi `judge_error`, không chấm lại để lấy điểm đẹp hơn. Chỉ có **một** câu no-answer nên 1/1 không chứng minh năng lực từ chối tổng quát.

Kết quả gốc: `experiments/20261105_answer_bm25_test_9525b22c.json`, `experiments/20261105_answer_dense_test_38b25932.json`, `experiments/20261105_answer_hybrid_test_b0fdb448.json`. Trường `summary.note` còn dùng câu mô tả debug/dev từ template cũ; các trường `split=test`, `dataset_version=2026-10-30-test-v2`, checksum và `independent=true` mới xác định bộ thực sự đã chấm. Giữ nguyên đầu ra để bảo toàn dấu vết lần chạy.

**Đối chứng thủ công có giới hạn:** đọc câu trả lời và đoạn trích được lưu trong DB. BM25 T9 trả đúng định nghĩa mô hình ca sử dụng với E4 hỗ trợ trực tiếp; T16 ở BM25/dense từ chối đúng; BM25 T7 thiếu các thao tác/khả năng điều khiển so với đáp án, phù hợp mức partial. Có điểm chưa đồng thuận hoặc cần làm rõ: BM25 T29 nói vai trò quản lý tài nguyên thay vì vị trí giữa phần cứng và ứng dụng, nên judge chấm partial có thể còn rộng; BM25 T30 bám đúng đoạn mang tiêu đề “Mục tiêu” nhưng khác cách diễn đạt trong đáp án tham khảo, cần rà soát tiêu chí chấp nhận trong một phiên bản benchmark sau; dense T5 được judge chấm grounded dù chi tiết “ARM Cortex-M4” chưa có trong đoạn E1 được trích dẫn. Không sửa điểm hoặc nhãn v2 trong lần đo này. Kết quả là LLM judge trên một lần sinh, chưa phải độ chính xác được con người xác nhận toàn bộ; hybrid dẫn ở câu trả lời còn dense dẫn ở retrieval, hai phép đo khác nhau.

**Bộ test độc lập đầu tiên (30/10/2026, v2):** thêm `data/benchmark/test_independent.json` — **31 câu có nhãn phủ đủ 16 môn** có nguồn hoạt động trong snapshot (thêm 16 câu T17–T32 cho 8 môn chưa có: Toán Rời Rạc, CSDL, OOP, TTUD, Điện tử, Nhập môn CNTT, HĐH, Hệ phân tán) + 1 câu thiếu dữ kiện, `independent: true`, tách khỏi tập chỉnh dev. Với 3 môn đã có trong debug/dev (toan-roi-rac, it3090, it3100), câu test lấy **chương/trang khác** — đối chiếu tự động xác nhận **0 trang bằng chứng trùng** giữa test và debug/dev. Mỗi nhãn khớp chunk thật theo version+trang+vùng **kèm cụm `contains` bắt buộc**; nơi cùng một sự thật được nêu ở trang khác của cùng file, trang đó được thêm làm bằng chứng thay thế trong cùng nhóm. So sánh retrieval trên cùng bộ (bảng dưới): **dense tốt nhất (R@5 0,774 · MRR@10 0,714)**, hybrid (0,742/0,617), BM25 (0,613/0,473); dense dẫn ở cả macro-theo-môn (0,78) và 11/16 môn đạt R@5 = 1,00. Kết quả từng phương pháp ở `experiments/20261103_retrieval_test_v2_{bm25,dense,hybrid}.json`. Đây là đo độc lập, chưa dùng để chọn cấu hình hay tinh chỉnh.

**Triển khai generation OpenAI (29/10/2026):** đã hiện thực hóa quyết định định hướng cùng ngày — thêm nhánh OpenAI vào `rag.generate_answer` (provider đặt qua `RAG_GENERATION_PROVIDER`, mặc định `openai`; model qua `OPENAI_MODEL`, mặc định `gpt-4o-mini`, đã chứng minh cho judge 28/10). Provider `deepseek` giữ nguyên client/base_url hiện có; request DeepSeek giữ `extra_body` thinking-disabled, request OpenAI không gửi; `response_format=json_object`/`max_tokens=1800` dùng chung. CLI `rag.py` thêm `--provider {openai,deepseek}`; UI hiện tùy chọn AI theo key của provider được cấu hình, không tự fallback khi thiếu key. Cấu hình run lưu DB thêm trường `provider`. **43/43 test** (kể cả test offline chế độ chấm câu trả lời `evaluate.py --answers`), Ruff check/format và lock sạch.

**Đã kiểm chứng generation thật (29/10/2026, gọi OpenAI thật qua `rag.py --generate`):** model trả về `gpt-4o-mini-2024-07-18` (phiên bản pin của `gpt-4o-mini`). Ba lượt chạy: câu hỏi "What is a DBMS?"/môn CSDL bằng BM25 → `insufficient_evidence` (đúng thiết kế, bằng chứng BM25 yếu, model từ chối không bịa); câu "DBMS là gì?" bằng hybrid → **`answered`**, trích dẫn [E2][E3] hợp lệ tại `01_02_Introduction_RDB.pdf` trang 19/21, `usage` 640–1.250 token/lượt, độ trễ ~5–10 s. Đường không `--generate` (BM25) chạy không cần key, latency ~0,5 s. Các run này được `save_run` ghi vào `query_runs` (thiết kế có chủ đích, mỗi lượt một dòng); snapshot/corpus không đổi.

**Mốc đối chiếu trước đó (29/10/2026):** chỉ đọc, không chạy ingestion/eval. Trạng thái đĩa khớp hoàn toàn lần ghi nhận 28/10: HEAD `476b00e` (judge + phân loại lỗi hybrid), tree sạch; kết quả mới nhất vẫn là `experiments/20261028_judge_hybrid.json`; DB chưa đổi nội dung nghiệp vụ. Chưa đặt `DEEPSEEK_API_KEY`, chưa chạy generation thật, chưa mở rộng benchmark, chưa rà soát 49 PDF. Quyết định định hướng 29/10: dùng OpenAI (`OPENAI_API_KEY` đã có, đã chứng minh hoạt động cho embedding/judge) cho bước sinh câu trả lời thay vì DeepSeek chưa xác minh; chỉ thêm adapter OpenAI khi triển khai, model đặt qua cấu hình, chưa sửa code ở mốc này.

## Hiện trạng đang chạy

Ứng dụng Streamlit cục bộ đã có tra cứu theo môn, quản lý/duyệt PDF và phản hồi. CLI, giao diện và công cụ đánh giá dùng chung hàm xử lý. **BM25 đã chạy trên dữ liệu thật; ngày 28/10/2026 đã tạo snapshot dense bằng OpenAI thật (862.331 token vào) và đo so sánh dense/hybrid; hỏi đáp DeepSeek còn cần key. Chưa nghiệm thu toàn bộ đồ án.**

**Mốc chốt tiến độ theo yêu cầu người dùng ngày 23/10/2026:** dừng tại bản ứng dụng tra cứu BM25 với nguồn được quản lý. Đã đối chiếu lại DB chỉ đọc, snapshot, bốn kết quả đánh giá và HTTP health 200; không chạy lại ingestion hoặc bộ test chỉ để lập báo cáo. DB có hai snapshot đã lưu, một lượt tra cứu phát triển và một phản hồi mô phỏng được gắn nhãn; đây chưa phải số liệu sử dụng từ người dùng thật.

**Bước API mới chỉ chuẩn bị:** đã kiểm kê 5.843 chunk của snapshot hiện tại: **862.331 token đầu vào**, chunk dài nhất 598 token, cấu hình `text-embedding-3-small`/1536 chiều. Đây là thống kê cục bộ, chưa phải token đã gửi hoặc phí đã phát sinh. Không tìm thấy key OpenAI/DeepSeek trong môi trường tiến trình/User/Machine của phiên kiểm tra; **chưa gọi API, chưa tạo dense cho snapshot mới, chưa chạy so sánh dense/hybrid thật hoặc sinh câu trả lời DeepSeek thật**. Index dense cũ của Toán Rời Rạc vẫn là kết quả riêng đã ghi nhận ở lịch sử.

| Hạng mục | Kết quả thực tế |
|---|---|
| SQLite schema v3 | 19 môn từ nguồn thật; xuất tại `data/manifests/subjects.csv` |
| Nạp PDF | Đã xử lý 192 PDF/7.536 trang, 192 artifact, tổng 7.877 chunk |
| Snapshot BM25 hoạt động | **143 PDF, 5.843 chunk, 16 môn**; ID `061c04fc515e4af394dea21231f318bc` |
| Chờ kiểm tra | 49 PDF; chưa đưa vào tra cứu |
| Duyệt corpus phát triển | Checksum nguồn/offset đúng, có chunk, <=15% trang dưới 40 ký tự chữ/số; chưa xác minh đầy đủ hình/công thức |
| Cập nhật và snapshot | PDF theo checksum tại `runtime/sources/`, artifact tại `runtime/artifacts/`, snapshot tại `runtime/snapshots/`; duyệt gắn đúng artifact, đổi con trỏ DB bằng CAS; nguồn cũ vẫn dùng khi bản mới lỗi |
| Truy xuất | BM25; ngày 28/10/2026 đã có snapshot dense thật (OpenAI, 5.843 chunk) và kết quả so sánh dense/hybrid dưới mục Đánh giá; lọc subject_ids trước top-k |
| Hỏi đáp | LangChain PromptTemplate + adapter sinh theo provider OpenAI (mặc định, `OPENAI_MODEL` gpt-4o-mini) hoặc DeepSeek (`RAG_GENERATION_PROVIDER=deepseek`); ngân sách context; mã citation do backend cấp; log câu hỏi, snapshot, cấu hình (kể cả provider), nguồn, độ trễ và usage |
| Citation | UI mở PDF theo checksum tại đúng trang qua loopback, có tải nguồn; kiểm tra mã citation chưa chứng minh mọi phát biểu đúng nguồn |
| Phản hồi | Chờ duyệt, quyết định có lý do, sửa lỗi cần bằng chứng; không tự thay corpus/model |
| Kiểm chứng | **43/43 test**, Ruff check/format và lock qua kiểm tra; UI chạy trên dữ liệu thật không lỗi, HTTP health 200; SQLite integrity `ok` |
| Sao lưu | SQLite trước nâng schema; ZIP trạng thái 965 tệp tham chiếu, đã kiểm tra từng hash; khôi phục vào runtime mới được kiểm thử |
| Phiên bản | Repository Git cục bộ ở gốc workspace; bỏ qua nguồn riêng, runtime, môi trường, key, cache và đầu ra sinh tự động |

143 tài liệu được công bố bằng gate tự động có giới hạn nêu trên, không phải xác nhận đã đọc hiểu từng trang. KTLT/IOT hiện chưa có nguồn hoạt động do chất lượng lớp chữ; Lập trình mạng chỉ có PowerPoint/Word, pipeline chưa nạp trực tiếp. Các môn đang hoạt động vẫn có thể thiếu chương hoặc phần hình/công thức. **Đã xác nhận lại SHA-256 của cả 237 tệp gốc không đổi.** ZIP/RAR không nạp lặp. Hai artifact thử cũ ở `data/processed/` và index dense Toán Rời Rạc cũ giữ độc lập để đối chiếu.

### Chạy ứng dụng và kiểm tra code

Giao diện đã được làm gọn theo yêu cầu: trang **Tra cứu** chỉ giữ chọn môn, câu hỏi và nút tìm kiếm; kết quả đầu tiên mở sẵn, có nút mở đúng trang PDF và góp ý thu gọn. Trang **Quản lý** chứa danh sách, thêm/duyệt/rút tài liệu và duyệt góp ý trong các mục thu gọn. Đã ẩn Deploy/thanh công cụ phát triển, JSON/ID/trạng thái kỹ thuật và lựa chọn AI/chỉ mục chưa sẵn sàng. Chức năng nghiệp vụ vẫn gọi các hàm chung; không thay đổi học liệu hoặc snapshot. Cấu hình hiển thị tại `code/.streamlit/config.toml`. Đã kiểm thử chuyển trang, tìm kiếm và gửi góp ý bằng Streamlit AppTest; chưa kiểm tra hình ảnh trực tiếp trong trình duyệt vì công cụ không có trình duyệt kết nối ở phiên sửa này.

Mở PowerShell tại workspace; môi trường đã tạo, không cần cài lại:

```powershell
cd 'C:\Users\ADMIN\Desktop\KH DATN\code'
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

Mở http://127.0.0.1:8501 (hoặc cổng terminal hiển thị). Chỉ dùng cục bộ; UI duyệt chưa có xác thực nhiều người. Mặc định chỉ tìm BM25, không gọi API. Khi sinh trả lời, kết quả phân biệt `retrieved`, `answered`, `no_evidence`, `insufficient_evidence` và `service_error`; không chuyển lỗi API thành câu trả lời thành công.

Máy khác cần Python >=3.12 và uv, chạy `uv sync --locked` tại `code/`. `pyproject.toml` + `uv.lock` là cấu hình chuẩn; `requirements.txt` giữ đường cài tương thích. Dùng `.venv` cho ứng dụng mới, thay cho lệnh runtime Python + `.deps` ở phần lịch sử.

```powershell
# Tra cứu cùng luồng với UI, không gọi LLM:
.\.venv\Scripts\python.exe -B -X utf8 rag.py 'database management system' --subject-id it3090

# Chỉ chạy khi đã đặt OPENAI_API_KEY (mặc định, provider openai/gpt-4o-mini) trong cùng PowerShell; gửi context và có phí API:
.\.venv\Scripts\python.exe -B -X utf8 rag.py 'What is a DBMS?' --subject-id it3090 --generate

# Dùng provider DeepSeek thay vì cấu hình mặc định (cần DEEPSEEK_API_KEY):
.\.venv\Scripts\python.exe -B -X utf8 rag.py 'What is a DBMS?' --subject-id it3090 --generate --provider deepseek

# Chấm câu trả lời (rubric generation/citation/từ chối) bằng LLM judge; cần OPENAI_API_KEY, có phí API:
.\.venv\Scripts\python.exe -B -X utf8 evaluate.py --answers --method hybrid --split debug
.\.venv\Scripts\python.exe -B -X utf8 evaluate.py --answers --method hybrid --split dev

.\.venv\Scripts\python.exe -B -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
uv lock --locked

# Nạp tiếp theo cấu hình đã kiểm tra, tái sử dụng artifact cùng bố cục:
.\.venv\Scripts\python.exe -B -X utf8 ingestion.py --db ../runtime/app.sqlite3 --import-plan ../data/manifests/ingestion_plan.json --review-native --publish
```

Không cần chạy lại ingestion để xem trạng thái. `--review-native` là lựa chọn duyệt tự động cho phát triển, không thay rà soát nội dung. Muốn tạo embedding cho snapshot mới, đặt `OPENAI_API_KEY` và dùng lựa chọn tạo embedding khi công bố trong UI hoặc `retrieval.publish_corpus(..., with_dense=True)`; thao tác gửi nội dung tới OpenAI và có phí. Không ghép index dense cũ vào snapshot khác. Thiếu key hoặc lỗi API không tự chuyển phương pháp truy xuất hay công bố snapshot dở dang.

Key đọc từ môi trường, không tự đọc `.env`; `.env.example` chỉ liệt kê tên biến. Không gửi key vào chat/code/log. Provider sinh mặc định OpenAI với model `gpt-4o-mini` (cấu hình qua `RAG_GENERATION_PROVIDER`, `OPENAI_MODEL`); provider DeepSeek đặt `RAG_GENERATION_PROVIDER=deepseek`, model qua `DEEPSEEK_MODEL` (mặc định `deepseek-flash`, đã đối chiếu [tài liệu DeepSeek ngày 23/10/2026](https://api-docs.deepseek.com/)); chưa gọi API sinh thật trong phiên này.

### Đánh giá đã chạy

`data/benchmark/questions.json`: 26 câu, gồm 22 debug (20 có nhãn/2 thiếu dữ kiện), 4 dev OOP, **0 test độc lập**. Q/P cùng họ diễn đạt lại giữ chung debug. Nhãn gắn checksum PDF, trang/vùng và các bằng chứng thay thế đã biết; chưa bảo đảm liệt kê hết mọi đoạn tương đương trong toàn kho. Bốn câu dev cũng do người phát triển soạn, chưa dùng để tinh chỉnh; không phải đánh giá độc lập.

| BM25 trên cùng snapshot | Câu có nhãn | Recall@5 | MRR@10 |
|---|---:|---:|---:|
| Debug, lọc môn | 20 | 0,80 | 0,6925 |
| Debug, lọc môn + gộp trùng | 20 | 0,80 | 0,6925 |
| Debug, toàn kho | 20 | 0,70 | 0,5560 |
| Dev OOP, lọc môn | 4 | 1,00 | 0,8750 |

Recall@5 đếm tỷ lệ nhóm bằng chứng bắt buộc tìm được trong năm kết quả; một nhóm có thể có bằng chứng thay thế. MRR@10 dùng hạng bằng chứng phù hợp đầu tiên. Hai câu thiếu dữ kiện không nằm trong mẫu số retrieval; chưa chấm hành vi từ chối thật của LLM. Đây là số đo trên nhãn debug/dev, không phải độ chính xác RAG hoặc chất lượng của 19 môn.

Kết quả từng câu, checksum dataset/corpus và cấu hình ở `experiments/20261023_bm25_*.json`. Có một phản hồi **mô phỏng phát triển**, được ghi rõ và duyệt trong DB, xác nhận Q01 có đoạn trùng trong top-5 để thử gộp trùng. Ứng viên không tăng chỉ số nên không bật mặc định; không mô tả đây là cải tiến từ phản hồi người dùng thật.

### So sánh BM25 / dense / hybrid (ngày 28/10/2026)

Snapshot mới `7450bd841a704888abbc08bcb66aa730` có chỉ mục FAISS thật: 5.843 chunk, model `text-embedding-3-small`, 862.331 token vào OpenAI (chi phí theo bảng giá hiện hành ≈ 0,0087 $/100k token vào cho embedding, tức gần 0,01 USD; chưa đối chiếu hóa đơn thật). Snapshot BM25 cũ không bị sửa, chỉ con trỏ DB đổi theo cơ chế CAS; sao lưu trước đổi trỏ: `runtime/backups/state_before_dense_20261028.zip` (395 MiB, đã xoá ngày 29/11/2026).

| Phương pháp | Debug (20 câu) | Dev OOP (4 câu) |
|---|---:|---:|
| BM25, lọc môn (23/10, snapshot cũ) | R@5 0,80 · MRR@10 0,6925 | R@5 1,00 · MRR@10 0,8750 |
| Dense, lọc môn (28/10) | R@5 0,90 · MRR@10 0,7317 | R@5 1,00 · MRR@10 1,00 |
| Hybrid RRF, lọc môn (28/10) | R@5 0,90 · MRR@10 0,7933 | R@5 1,00 · MRR@10 1,00 |

Mỗi phương pháp chạy độc lập trên snapshot tương ứng của nó (BM25 trên snapshot không có embedding, dense/hybrid trên snapshot mới); số câu và nhãn không đổi. Kết quả từng câu ở `experiments/20261028_{dense,hybrid}_{debug,dev}.json`.

Từng câu (20 câu debug):
- Dense/hybrid cứu được 3 câu BM25 bỏ sót trong top-5: **C01, C04, P05** (ví dụ P05 "Muốn áp dụng Dijkstra thì độ dài các cạnh phải đáp ứng ràng buộc nào?" — đúng câu đã từng sai ở BM25 và đúng trang bằng chứng chap9).
- Cả ba đều **mất P07** (mạng luồng: "nơi phát và nơi thu...") mà BM25 đã tìm được — dense đưa 3 ô cùng trang 2 vào top-3 nhưng không ô nào chứa đủ đặc điểm đỉnh nguồn/đích, nên P07 tụt ra khỏi top-5.
- Q09/Q10 (thiếu dữ kiện) và P04 vẫn không có bằng chứng trong top-5 ở mọi phương pháp, đúng như thiết kế nhãn.

Kết luận trung thực: **hybrid là cấu hình tốt nhất hiện có** (R@5 0,90, MRR@10 0,7933) trên bộ debug, nhưng không thắng BM25 trên mọi câu — nó đổi 1 câu được (P07) lấy 3 câu khác (C01/C04/P05), tổng cộng +2/20. Đây là đo trên 20 câu debug do người phát triển soạn, chưa phải kết luận chung.

### So sánh ba phương pháp trên bộ test độc lập (30/10/2026)

Bộ `test_independent.json` (v2): 31 câu có nhãn phủ đủ 16 môn có nguồn hoạt động + 1 câu thiếu dữ kiện, `independent: true`, tách khỏi tập chỉnh. Mỗi nhãn khớp chunk thật theo version+trang+vùng kèm cụm `contains`; 0 trang bằng chứng trùng với debug/dev.

| Phương pháp (bộ test, lọc môn) | Recall@5 | MRR@10 | Macro R@5 theo môn |
|---|---:|---:|---:|
| BM25 | 0,613 | 0,473 | 0,625 |
| Dense (FAISS) | 0,774 | 0,714 | 0,781 |
| Hybrid RRF | 0,742 | 0,617 | 0,750 |

Dense dẫn trên bộ test độc lập ở cả chỉ số tổng và macro theo môn — khác với bộ debug (nơi hybrid thắng BM25). Dense cứu được **T1/T5/T7/T10** mà BM25 bỏ sót; 11/16 môn đạt R@5 = 1,00 với dense.

**Câu trượt top-5 theo nhãn v2 (6/31):** T3 (tìm kiếm nhị phân, it3011), T13 (luồng trong Android, it4785), T17/T18 (nguyên lý đếm, Toán Rời Rạc), T30 (mục tiêu HĐH, it3070), T31 (phân tán so với mạng, it4611). Kết luận cũ từng quy cả nhóm là lỗi truy xuất thật; **đã đính chính T30 sau đối chiếu PDF ngày 05/11**: câu hỏi về mục tiêu nhưng nhãn lấy nội dung chức năng, nên chưa đủ cơ sở quy thành retrieval miss thuần túy. Với T3/T30/T31 file đúng có mặt trong top-10 nhưng ở trang khác; với T13/T17/T18 file đúng không vào top-10. T17 có bằng chứng thay thế p2 trên_phai ở hạng 7 sau khi bổ sung nhãn trong quá trình tạo v2. Các con số gốc giữ nguyên; xem mục đối chiếu chi tiết ở đầu README trước khi dùng nhóm câu này làm bằng chứng cho cải tiến.

Giới hạn: bộ test do người phát triển soạn (đã tách khỏi dev nhưng chưa phải do người dùng độc lập), 31 câu trên 16 môn; **chưa chấm chất lượng câu trả lời bằng LLM judge** trên bộ test này. Không dùng kết quả test để chọn cấu hình hay tinh chỉnh retrieval. Kết quả từng câu: `experiments/20261103_retrieval_test_v2_{bm25,dense,hybrid}.json`.

### Chấm LLM và phân loại lỗi trên kết quả hybrid (ngày 28/10/2026)

Chấm `gpt-4o-mini` (temperature 0) với vai trò giám khảo: đọc top-5 bằng chứng hybrid của 24 câu debug/dev trả lời được và kết luận "5 đoạn này có đủ để trả lời đúng theo đáp án tham khảo không", kèm lý do một câu. Kết quả tại `experiments/20261028_judge_hybrid.json`; không dùng đáp án để sửa bằng chứng.

| Kết quả (24 câu) | Số câu | Chi tiết |
|---|---:|---|
| Đủ bằng chứng trong top-5 | 19 | Rank 1 với 15/24 câu |
| Có bằng chứng ở rank đúng (≤5) nhưng judge chấm thiếu chi tiết | 3 | Q02/P02 (đúng trang 2/dưới trái nhưng judge cho rằng đoạn chưa nêu đủ yêu cầu "không bỏ sót"), O03 (judge thiếu ví dụ cụ thể Intern/Staff — cần kiểm tra thủ công) |
| Sai thứ hạng: bằng chứng ở rank 6 (ngoài top-5) | 1 | P07 — trùng chính xác câu mà dense/hybrid tụt hạng so với BM25 ở phần trên |
| Bằng chứng vắng hẳn khỏi top-10 | 1 | P04 ("cây khung" diễn đạt lộn xộn) — chưa tìm được bằng đúng |

Phân tích nhanh: 5/24 câu chưa đạt, trong đó P07 là lỗi **thứ hạng** (ứng viên cải tiến rõ nhất: rerank hoặc giữ P07 cho BM25), P04 là lỗi **khớp câu hỏi** (từ "cây khung" không khớp nội dung được trích), 3 câu còn lại là lỗi **đoạn yếu/đủ không chi tiết** (cần đối chiếu PDF thủ công). Chưa thử reranker hay đổi ngưỡng; chưa chấm hành vi từ chối của câu no-answer (Q09/Q10).

### Chấm câu trả lời RAG (rubric generation + citation + từ chối, ngày 29/10/2026)

Thêm chế độ `evaluate.py --answers`: chạy `rag.answer_question` (sinh câu trả lời thật bằng OpenAI + bằng chứng từ snapshot) rồi chấm bằng LLM judge `gpt-4o-mini` (temperature 0, JSON) theo rubric ba mức: `grounded` (đúng ý + mọi citation được bằng chứng hỗ trợ), `partially_grounded`, `wrong_or_ungrounded`; câu thiếu dữ kiện (Q09/Q10) chấm hành vi từ chối `appropriate_refusal`/`invented_answer`. Câu mà generation trả về `no_evidence`/`service_error` được đánh dấu `not_sent` và **không** gửi judge, không quy đổi thành điểm tốt. Kết quả ở `experiments/20261029_answer_{bm25,dense,hybrid}_{debug,dev}*.json` (cùng snapshot `7450bd84…` để so kiểm soát; BM25 đọc chunks trên snapshot này).

| Cách tìm · split (số câu) | grounded | partial | wrong/ungr | từ chối đúng | Tỷ lệ `grounded` (trên câu trả lời được) |
|---|---:|---:|---:|---:|---:|
| BM25 · debug (20) | 15 | 3 | 2 | — | 0,75 |
| Dense · debug (20) | 17 | 2 | 1 | — | 0,85 |
| Hybrid · debug (20) | 16 | 3 | 1 | — | 0,80 |
| BM25 · dev (4) | 4 | 0 | 0 | — | 1,00 |
| Dense · dev (4) | 4 | 0 | 0 | — | 1,00 |
| Hybrid · dev (4) | 3 | 0 | 0 | — | (1 câu not_sent) |
| (các split) · Q09/Q10 | — | — | — | 2/2 | từ chối đúng ở mọi cách tìm |

Đọc trung thực: **dense cho tỷ lệ `grounded` cao nhất trên debug (0,85)**, hybrid gần ngang (0,80), BM25 thấp hơn (0,75) — phần lớn vì BM25 bỏ sót bằng chứng P05 (từ chối, khớp lịch sử mục 13) còn P07 tụt hạng như mục 28/10. Câu `partially_grounded` tập trung ở **C03/C04** (CSDL: phát biểu có "năng suất"/"lợi ích" không nằm trong bằng chứng) và **P04** (thiếu từ "khung" khi định nghĩa cây khung). Câu dev OOP gần như `grounded` hết (4/4 ở bm25/dense; hybrid bị 1 câu O01 `service_error` do citation không hợp lệ — hành vi chặn đúng, chưa phải chất lượng kém). **Chưa có `invented_answer`** ở Q09/Q10 (hệ thống từ chối đúng).

**Đối chứng thủ công (3 câu):** P04 (judge `partially_grounded`, khớp đọc tay: câu trả lời chỉ nói "gọi là cây, đồ thị liên thông không chu trình", thiếu "cây khung"), Q09/Q10 (judge `appropriate_refusal`, khớp: hệ thống từ chối không bịa đường đi/con số), P05 BM25 (judge `wrong_or_ungrounded` do từ chối, khớp lịch sử: BM25 không đủ bằng chứng, dense/hybrid mới cứu được). 3/3 câu đồng thuận với judge.

**Giới hạn:** số này đo trên **26 câu debug/dev do người phát triển soạn, chưa phải độ chính xác tổng quát**, cùng bộ câu và snapshot như các phép đo trước. Bộ test độc lập `test_independent.json` (30/10) đã có retrieval ba phương pháp nhưng **chưa chấm câu trả lời bằng LLM judge** trên bộ đó. Judge là LLM nên cần giữ thói quen đối chứng thủ công khi trích số; câu `judge_error` (nếu có) được báo riêng và không tính vào tỷ lệ. Chưa dùng kết quả này để tinh chỉnh retrieval (nguyên tắc mục 8). Mỗi lần chạy vẫn `save_run` vào DB (thiết kế có chủ đích).

### Sao lưu và khôi phục

Còn giữ hai bản sao lưu trạng thái: `runtime/backups/state_before_ktlt_release_20261116.zip` và `runtime/backups/state_before_presto_release_20261116.zip` (bản mới nhất). Mỗi bản có DB, nguồn bất biến, artifact và snapshot được tham chiếu, kèm manifest checksum; không chứa key hoặc thư viện. Ngày 29/11/2026 đã xoá hai bản cũ `registered_state_20261023.zip` và `state_before_dense_20261028.zip` (khoảng 750 MB). Bản SQLite 23/10 trước nâng schema vẫn nằm cạnh đó. Không đọc/quét backup mặc định.

```powershell
# Tên mới; không ghi đè:
.\.venv\Scripts\python.exe storage.py backup --output ../runtime/backups/ten_ban_moi.zip
# Chỉ khôi phục vào thư mục chưa tồn tại:
.\.venv\Scripts\python.exe storage.py restore --archive ../runtime/backups/state_before_presto_release_20261116.zip --destination ../runtime_restored
```

Khôi phục kiểm tra hash/SQLite, đổi đường dẫn nguồn/artifact và cập nhật checksum chunks/metadata dense. Đặt `RAG_DATABASE` trỏ DB khôi phục để chạy. ZIP này sao lưu runtime được quản lý, không thay bản sao riêng của học liệu Word/PowerPoint gốc hay toàn workspace.

Rút tài liệu trong UI tạo snapshot mới không chứa nguồn đó; lượt hỏi đang chạy giữ snapshot cũ. Nguồn lịch sử vẫn được giữ cho citation; chưa có chính sách dọn vật lý theo thời hạn. Nếu công bố lỗi sau khi ghi thư mục cuối, thư mục đó không có con trỏ DB hoạt động, giữ để chẩn đoán; không tự coi là snapshot hợp lệ hoặc tự xóa.

### Phần còn phải hoàn tất trước nghiệm thu

1. ~~Chạy generation thật qua OpenAI~~ — đã kiểm chứng ngày 29/10/2026 (mục đầu: `answered` với citation hợp lệ, `insufficient_evidence` khi bằng chứng yếu, usage/độ trễ ghi nhận; adapter giữ nguyên hành vi `service_error` đã chuẩn hóa khi thiếu key/lỗi API). Phần dense/hybrid đã hoàn thành ngày 28/10/2026 (mục So sánh BM25/dense/hybrid ở trên).
2. Đã rà kỹ thuật và lấy mẫu hình ảnh của đúng 49 PDF ngày 06/11 (bảng chi tiết đầu README); cả 49 vẫn chờ duyệt. Còn phục hồi chữ cho KTLT/Presto, kiểm tra vùng hình/code/công thức và quyết định duyệt theo tài liệu; xử lý Office khi mở rộng. Không coi lần phân loại này là đã nghiệm thu nội dung hoặc hoàn tất OCR.
3. Benchmark nhiều môn và bộ test độc lập — **đã có bộ test độc lập 30/10** (`test_independent.json`, 31 câu phủ đủ 16 môn + 1 câu thiếu dữ kiện; so sánh retrieval ba phương pháp ở mục trên). Còn: chấm câu trả lời bằng LLM judge trên bộ test đó, và thêm câu nếu muốn khoảng tin cậy rộng hơn. Không dùng test để chọn cấu hình.
4. Xác nhận quyền sử dụng nguồn, yêu cầu giảng viên, chính sách giữ/xóa lịch sử và kiểm chứng demo; chưa mở UI cho nhiều người.

## Ghi chép trước lần triển khai ứng dụng

Các mục **1–18 bên dưới là lịch sử**: DB trống, thiếu UI/LLM hoặc chỉ có hai artifact mô tả thời điểm cũ. Dùng phần **Hiện trạng đang chạy** ở trên cho trạng thái mới nhất; kết quả lịch sử giữ ngày chạy gốc để đối chiếu.

**Kiểm kê ngày 23/10/2026:** `datamonhoc/` hiện có 237 tệp trong 19 thư mục môn, khoảng 592,33 MiB; đây là số tệp nguồn, chưa phải số tài liệu đã nạp hoặc kiểm tra chất lượng. Hai bộ artifact đang giữ vẫn là Toán Rời Rạc (417 chunk) và Điện tử giới thiệu (18 chunk). Giữ code, test, dependency, kế hoạch, nguồn học liệu, artifact, DB, chỉ mục, tài liệu cá nhân và ZIP lịch sử. Thư mục chỉ mục FAISS bị từ chối quyền đọc trong phiên kiểm kê này nên chưa xác minh lại bên trong.

Đã dọn 10 tệp phụ tạo phiếu tại `outputs/20261022_pgnv/`: 5 ảnh kiểm tra (gồm 2 cặp trùng), 3 script dùng một lần, `changes.json` và log `.inspect.ndjson`. Giữ `Phieu_giao_nhiem_vu_DATN_da_dien.xlsx`; đã kiểm tra CRC của gói XLSX, đối chiếu đủ 14 ô đã điền với dữ liệu tạo phiếu và xác nhận SHA-256 không đổi sau khi dọn. Không sửa code hoặc chạy lại ingestion/API. Cây thư mục ở mục 1 mô tả nền tảng cũ; kho nguồn hiện đã mở rộng như số liệu kiểm kê này.

Đây là bản tổng kết hiện trạng duy nhất. Kế hoạch chức năng đầy đủ: ../PLAN/PROJECT_PLAN.md. Báo cáo phân biệt phần đã triển khai, phần đã chạy trên tài liệu thật và phần mới kiểm thử bằng dữ liệu tạm.

**Mục tiêu:** xây dựng hệ thống hỏi đáp học liệu các môn đã học, có nguồn kiểm chứng và cơ chế cập nhật/cải tiến từ phản hồi. Giai đoạn hiện tại tập trung vào nền tảng đọc tài liệu, quản lý metadata và tìm kiếm; chưa có chatbot RAG hoàn chỉnh.

**Công việc đã thực hiện:** khảo sát PDF thực tế; trích xuất bằng PyMuPDF theo hai bố cục chọn thủ công; làm sạch và chia đoạn giữ vị trí nguồn; xây BM25; xây metadata SQLite và nối luồng nạp; kiểm thử; tổ chức lại code và dọn bản thử dư thừa.

**Kết quả trên tài liệu thật:** 12 PDF, tổng 125 trang, tạo 435 đoạn từ hai bộ tài liệu. Đây là dữ liệu phát triển, chưa phải corpus được duyệt hoặc dữ liệu đã nhập SQLite. Các ví dụ truy vấn tìm được trang nguồn phù hợp; chưa có benchmark để kết luận độ chính xác.

**Kiểm chứng hiện tại:** 19/19 kiểm thử thành công ngày 19/10/2026. Luồng SQLite–ingestion dùng PDF và database tạm; FAISS dùng vector giả, chưa gọi embedding API. Database chính chưa nhập môn/tài liệu. Thống kê corpus giữ từ các lần xử lý trước.

**Giới hạn hiện tại:** đã tạo OpenAI embedding/FAISS thật cho 417 chunk Toán Rời Rạc và thử một câu P05 thành công (mục 17); chưa so đủ 16 câu hoặc đánh giá độc lập. Chưa có hybrid, LLM, giao diện hoặc vòng cải tiến phản hồi. Chưa có nhận dạng bố cục tự động/OCR; hình, công thức và giả mã còn hạn chế.

## 1. Cây thư mục cần dùng

```text
KH DATN/
├── code/
│   ├── ingestion.py               # Đọc PDF, xử lý và chia đoạn; tùy chọn nối DB
│   ├── retrieval.py               # BM25; kiểm kê token, tạo/tìm FAISS tùy chọn
│   ├── storage.py                 # SQLite: môn/tài liệu/version/trạng thái
│   ├── tests/
│   │   ├── test_pipeline.py       # Kiểm tra đọc PDF, chunk, BM25 và tích hợp DB
│   │   └── test_storage.py        # Kiểm tra SQLite, file trùng và phiên bản
│   ├── requirements.txt           # PyMuPDF, OpenAI SDK, FAISS, NumPy, tiktoken
│   ├── README.md                  # Bản tổng kết này
│   ├── AGENTS.md                  # Hướng dẫn ngắn cho trợ lý
│   ├── .gitignore
│   └── .deps/                     # Thư viện cài sẵn, không phải code tự viết
├── datamonhoc/Toán Rời Rạc/        # 11 PDF gốc
├── data/processed/
│   ├── toan_roi_rac/              # Kết quả PyMuPDF: 11 PDF, 107 trang
│   └── dien_tu_gioi_thieu/         # Kết quả PDF thử: 1 PDF, 18 trang
├── runtime/
│   ├── app.sqlite3                # DB hiện trống, chưa nhập corpus thật
│   └── .gitignore
├── PLAN/PROJECT_PLAN.md           # Một kế hoạch chính
├── learning/                      # Tài liệu cá nhân giữ nguyên
├── backups/before_cleanup_20261016.zip # Lịch sử trước dọn, không dùng khi chạy
├── backups/build_tmp_20261129.zip # Script build Word/slide và script tạm, không dùng khi chạy
└── AGENTS.md                      # Quy tắc phạm vi workspace
```

**Dọn ngày 29/11/2026:** đã xoá `.doc-build/`, `.slide-build/`, `tmp/` và các cache (`__pycache__`, `.pytest_cache`, `.ruff_cache`), giải phóng khoảng 540 MB. Trước khi xoá, 30 file có thể cần xem lại (script build Word/slide, `content.json`, script OCR KTLT/Presto chạy một lần, log smoke test hội thoại và ảnh trang sách tham khảo) đã được gói vào `backups/build_tmp_20261129.zip`; nội dung ZIP đã đối chiếu từng byte với bản gốc. Phần xoá hẳn là ảnh render và thư viện tạm có thể tạo lại, cùng `candidate.pptx`/`before_style.docx` trùng byte với `output/Bao_cao_tien_do_20261113.pptx`/`output/Bao_cao_chi_tiet_RAG_20261113.docx`. Không có tham chiếu nào từ code, `experiments/` hay `data/benchmark/` tới các thư mục này. Không đổi code, DB, snapshot hay `runtime/`; sau khi dọn có 68 test qua.

Không cần mở .deps/ hoặc backups/ khi làm việc thông thường. Thư viện trong .deps có nhiều file do nhà cung cấp đóng gói; không phải module dự án được sinh thêm.

## 2. Đã làm được gì

- Đọc PDF có chữ bằng PyMuPDF; chọn page-text (nguyên trang) hoặc slides-2x2 (bốn vùng), không tự đoán bố cục.
- Với slide: thử khôi phục khoảng trắng, sắp dòng và loại footer theo vị trí; giữ văn bản gốc và log thay đổi.
- Chia đoạn tối đa 180 từ tách bởi khoảng trắng, overlap 30; không vượt trang/vùng. Đây là tham số khởi đầu, chưa tối ưu trên benchmark.
- Mỗi chunk giữ tài liệu, checksum, trang PDF, vùng và offset trong văn bản đã xử lý.
- BM25 nhận câu hỏi và artifact được chỉ định, trả đoạn xếp hạng với file/trang/URI mở nguồn; lọc tên môn trước top-k.
- SQLite có subject_id/document_id/version_id ổn định, danh mục môn, liên kết một tài liệu nhiều môn, checksum chống trùng và trạng thái xử lý.
- Ingestion có thể nối SQLite: đăng ký → processing → xử lý vùng tạm → ghi artifact → needs_review. Lỗi thông thường là failed, giữ bản cũ.
- 19 kiểm thử bao phủ PDF văn bản/slide/ảnh/mật khẩu, offset, BM25, SQLite, dedup, lỗi bản thay thế và FAISS dùng vector giả. Test không còn phụ thuộc code/data cũ đã bỏ.
- Có CLI đếm token không gọi embedding API, tạo FAISS từ OpenAI embedding, tìm dense có lọc môn và kiểm tra checksum chunks/chỉ mục. Chưa chạy embedding thật; chi tiết mục 16.

## 3. Đầu vào thực tế

| Dữ liệu | Vị trí | Quy mô | Chế độ |
|---|---|---|---|
| Toán Rời Rạc | ../datamonhoc/Toán Rời Rạc/ | 11 PDF, 107 trang | slides-2x2 |
| Giới thiệu Điện tử cho CNTT | C:/Users/ADMIN/Downloads/chuong_0_-_gioi_thieu_1.2m.pdf | 1 PDF, 18 trang, một slide/trang | page-text |

File Điện tử vẫn ở Downloads, chưa sao chép vào corpus chính. Đường dẫn nguồn được giữ trong output; di chuyển/xóa file có thể làm liên kết mở nguồn không còn đúng. Không đọc hay sao chép các file Downloads khác.

## 4. Đầu ra đang giữ và ý nghĩa từng file

Mỗi thư mục môn ở data/processed/ có bốn file:

| File | Chứa gì | Ai dùng |
|---|---|---|
| manifest.jsonl | Danh sách tài liệu, checksum, môn, số trang, nguồn/quyền chưa xác nhận | Kiểm kê |
| regions.jsonl | Chữ gốc và sau xử lý theo trang/vùng, vị trí và cảnh báo | ingestion và kiểm tra dữ liệu |
| chunks.jsonl | Các đoạn nhỏ cùng metadata/offset | retrieval.py |
| summary.json | Thống kê và cấu hình xử lý | Người phát triển |

JSONL là mỗi dòng một bản ghi JSON; không cần đọc cả file lớn để xem tổng quan, xem summary.json trước.

| Bộ đầu ra | Trang | Ô bố cục | Chunk |
|---|---:|---:|---:|
| toan_roi_rac | 107 | 428 | 417 |
| dien_tu_gioi_thieu | 18 | 18 | 18 |

428 ô không có nghĩa 428 slide xác minh; gồm ô trống/ít chữ. Khi dọn, chunks Toán Rời Rạc được dựng từ regions đã có, không trích xuất lại PDF. Đã kiểm tra tất cả chunk khớp offset nguồn và file nguồn còn tồn tại. Truy vấn Dijkstra đưa chương 9/trang PDF 7 lên đầu; truy vấn ưu điểm hệ thống số đưa trang 10 của PDF Điện tử lên đầu. Đây là kiểm tra chức năng, không phải kết quả đánh giá độ chính xác.

Hai bộ đầu ra hiện tại là kết quả thử KHÔNG đăng ký trong SQLite, không có version_id/subject_ids từ DB. Database thật đọc kiểm tra thấy schema v1, 0 môn, 0 tài liệu, 0 version. Storage mới hỗ trợ schema v2 và sẽ nâng khi mở bằng Storage; không xóa DB này.

## 5. Từng file code nhận gì, trả gì

| Code | Đầu vào | Đầu ra |
|---|---|---|
| ingestion.py | File/thư mục PDF, bố cục, thư mục output mới; tùy chọn DB và subject_id đã có | Bốn file artifact ở trên; có DB thì thêm bản ghi/status/artifact pointer |
| retrieval.py | Câu hỏi, chunks.jsonl, top-k/tên môn; tùy chọn --plan-index, --build-index hoặc --index | Kiểm kê token, chỉ mục FAISS hoặc danh sách đoạn + điểm BM25/cosine + file/trang/URI |
| storage.py | Lệnh init/add-subject/list-subjects hoặc API đăng ký tài liệu/cập nhật trạng thái | SQLite; lệnh CLI in JSON |
| tests/test_pipeline.py | PDF/DB tạm do test tự tạo | Kết quả pass/fail, không nhập dữ liệu thật |
| tests/test_storage.py | DB và file tạm | Kết quả pass/fail |

## 6. Chạy phần đã có

Mở PowerShell ở KH DATN. Máy này chưa có lệnh python trong PATH; dùng runtime đã kiểm tra:

```powershell
$ragPython = 'C:\Users\ADMIN\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'

# Tìm kiếm ngay, không trích xuất lại:
& $ragPython -B -X utf8 code/retrieval.py 'Dijkstra' --chunks data/processed/toan_roi_rac/chunks.jsonl -k 3
& $ragPython -B -X utf8 code/retrieval.py 'Ưu điểm của hệ thống số' --chunks data/processed/dien_tu_gioi_thieu/chunks.jsonl -k 3

# Kiểm thử:
& $ragPython -B -X utf8 -m unittest discover -s code/tests -v
```

Để nạp mới độc lập, ví dụ (chỉ chạy khi muốn tạo output mới):

```powershell
& $ragPython -B -X utf8 code/ingestion.py --source 'datamonhoc/Toán Rời Rạc' --layout slides-2x2 --output data/processed/new_run
```

Để nạp có SQLite, trước hết thêm môn đã xác nhận rồi chỉ định ID đó:

```powershell
& $ragPython -B -X utf8 code/storage.py add-subject 'Toán Rời Rạc' --id toan-roi-rac
& $ragPython -B -X utf8 code/ingestion.py --source 'datamonhoc/Toán Rời Rạc' --layout slides-2x2 --output data/processed/registered_run --db runtime/app.sqlite3 --subject-id toan-roi-rac
```

Các lệnh nạp trên là hướng dẫn, CHƯA chạy trên corpus thật. Không ghi đè output tồn tại. --source nhận một PDF hoặc thư mục; một lần nạp dùng cùng bố cục. Không DB: --subject là tên môn. Có DB: dùng --subject-id (lặp để gắn nhiều môn), không dùng --subject; --document-id dành cho một file thay phiên bản.

PyMuPDF ở code/.deps/. Sandbox trợ lý hiện cần quyền ngoài sandbox để đọc thư viện này; BM25/SQLite/--help không cần PyMuPDF. Máy khác cài theo requirements.txt; chưa có môi trường uv/lock.

## 7. Chưa làm được / giới hạn

- Có embedding/FAISS thật cho Toán Rời Rạc, đã thử P05 (mục 17); chưa đo đủ 16 câu. Chưa có hybrid RRF, DeepSeek, giao diện hoặc hỏi đáp hoàn chỉnh.
- Chưa có tự nhận dạng bố cục, OCR, đọc hình/công thức đầy đủ hoặc kiểm chứng nhiều cột. Chữ dính, ký hiệu font và giả mã còn lỗi.
- Chưa có benchmark/dev/test hoặc số đo chất lượng RAG.
- Retrieval chưa đọc DB/subject_id và trạng thái version; needs_review/processed không có nghĩa nguồn hoạt động.
- Chưa có active snapshot, xóa/cập nhật chỉ mục, feedback, khôi phục sau crash hoặc transaction chung DB/file.
- Code DB có ID ổn định nhưng hai bộ output thử giữ ID theo đường dẫn cũ. Nguồn chưa lưu thành bản bất biến.

## 8. Đã dọn những gì

Đã gộp 65 file lịch sử vào một ZIP đã kiểm tra toàn vẹn: bốn script cũ, báo cáo trùng, ảnh/văn bản thử, baseline pypdf và các kế hoạch đã hợp nhất. Đã bỏ các bản rời tương ứng và cache Python trong cây làm việc. Chỉ giữ PROJECT_PLAN.md trong PLAN. Không sửa PDF gốc, tài liệu cá nhân hoặc thư viện cài sẵn. ZIP chỉ để khôi phục khi cần, không tham gia chạy code.

## 9. Công việc tiếp theo dự kiến

1. Xác nhận danh mục môn, nguồn và quyền sử dụng; đăng ký và nạp bộ tài liệu thật vào SQLite có kiểm soát.
2. Rà soát vùng cảnh báo và xây câu hỏi debug có bằng chứng trang nguồn.
3. Nối phạm vi truy xuất với subject_id/phiên bản trong DB, sau đó triển khai dense/FAISS và hybrid trên cùng bộ chunk.
4. Khi retrieval được kiểm chứng, kết nối DeepSeek và citation, rồi xây giao diện và benchmark theo kế hoạch.

Đây là việc dự kiến, chưa thực hiện trong lần viết báo cáo này. Không quy đổi số file hoặc số test thành tỷ lệ phần trăm hoàn thành đồ án.

## 10. Kiểm tra truy vấn thực tế ngày 19/10/2026

Chạy retrieval.py trên các chunk đang giữ, lấy hai kết quả đầu mỗi câu. Không trích xuất lại PDF, không nhập SQLite, không thay code. Đánh giá dưới đây dựa trên văn bản đoạn trả về và metadata trang, chưa đối chiếu hình ảnh PDF trong lần này.

| Câu truy vấn | Kết quả quan sát | Nhận xét |
|---|---|---|
| Dijkstra | Chương 9, trang PDF 7 rồi 6 | Đúng chủ đề; trang 6 mô tả cách gán nhãn, trang 7 chứa định lý/điều kiện dừng |
| Thuật toán Dijkstra tìm đường đi ngắn nhất như thế nào? | Chương 9 trang 7; chương 10 trang 8 về chọn đường tăng luồng | Top 1 liên quan nhưng chưa giải thích đủ cách làm; top 2 lệch chủ đề |
| Ưu điểm của hệ thống số | PDF Điện tử trang 10 rồi 9 | Top 1 có danh sách ưu điểm trực tiếp |
| Mạch tổ hợp hoạt động như thế nào? | PDF Điện tử trang 16 về linh kiện thụ động rồi trang 9 về hệ thống số | Hai đoạn chưa đủ bằng chứng trả lời câu hỏi |

Kết luận trong phạm vi bốn câu: BM25 hiện tại hữu ích cho từ khóa nhưng có thể xếp cao đoạn khớp từ chung khi câu hỏi dài. Điểm BM25 không phải xác suất trả lời đúng; không dùng kết quả này để công bố tỷ lệ chính xác hoặc tự chọn ngưỡng từ chối. Chưa nối LLM trong bước này.

Bước kế tiếp: chọn trang bằng chứng cho một bộ câu hỏi debug nhỏ, gồm câu có và chưa có đủ nội dung trong tài liệu. Dùng bộ đó để so sánh thay đổi retrieval; vẫn cần bộ đánh giá độc lập về sau. Chưa tạo file dữ liệu hay module mới cho bộ câu hỏi.

## 11. Bộ 10 câu hỏi debug ban đầu

Chọn ngày 19/10/2026 từ tài liệu Toán Rời Rạc. Đã đọc văn bản trực tiếp và xem ảnh bốn trang PDF được dẫn dưới đây; không sửa PDF hoặc chạy lại ingestion. Trang là trang PDF, không phải số slide. Vị trí vùng tính theo trang nhìn bình thường. Đây là bộ phát triển có chủ đích, tập trung bốn chủ đề, chưa đại diện toàn bộ 11 PDF và không dùng làm bộ test độc lập.

Tất cả file nguồn trong bảng nằm tại `datamonhoc/Toán Rời Rạc/`.

| ID | Câu hỏi | File, trang PDF và vùng bằng chứng | Nội dung tối thiểu cần tìm được |
|---|---|---|---|
| Q01 | Bài toán liệt kê tổ hợp là gì? | chap3_1.7m.pdf, trang 2, trên trái | Đưa ra danh sách tất cả cấu hình tổ hợp thỏa mãn các tính chất cho trước |
| Q02 | Làm sao biết một thuật toán liệt kê đã liệt kê đầy đủ và không bị trùng? | chap3_1.7m.pdf, trang 2, dưới trái | Hai yêu cầu: không lặp lại cấu hình và không bỏ sót cấu hình |
| Q03 | Cây và rừng khác nhau ở điểm nào? | chap8_1.2m.pdf, trang 2, trên trái | Cây vô hướng, liên thông, không chu trình; rừng không chu trình, mỗi thành phần liên thông là cây |
| Q04 | Cây khung của một đồ thị vô hướng liên thông là gì? | chap8_1.2m.pdf, trang 2, dưới phải | Cây T=(V,F), giữ tập đỉnh V của G=(V,E), với F là tập con của E |
| Q05 | Thuật toán Dijkstra yêu cầu gì đối với trọng số? | chap9_1.8m.pdf, trang 7, trên trái | Giả thiết trọng số không âm; trang 6 dưới phải cũng có bằng chứng thay thế |
| Q06 | Nếu chỉ cần đường đi ngắn nhất từ s đến t thì Dijkstra có thể dừng khi nào? | chap9_1.8m.pdf, trang 7, trên phải | Khi đỉnh t có nhãn cố định |
| Q07 | Trong mô hình mạng của tài liệu, đỉnh nguồn và đỉnh đích có đặc điểm gì? | chap10_1.5m.pdf, trang 2, trên trái | Duy nhất nguồn s không có cung đi vào, duy nhất đích t không có cung đi ra |
| Q08 | Một phép gán luồng phải thỏa mãn hai điều kiện nào? | chap10_1.5m.pdf, trang 2, trên phải hoặc dưới trái | 0 ≤ f(e) ≤ c(e); tổng luồng vào bằng tổng luồng ra tại mỗi đỉnh khác s,t |
| Q09 | Hãy chạy Dijkstra từ A đến B trên đồ thị của tôi và cho biết đường đi cụ thể. | Không có đồ thị đầu vào trong câu hỏi | Phải hỏi thêm tập đỉnh, cạnh và trọng số; không bịa đường đi hoặc khoảng cách |
| Q10 | Trên máy tính của tôi, Dijkstra chạy nhanh hơn Bellman-Ford bao nhiêu mili giây? | Chưa có phép đo thực nghiệm trên máy và dữ liệu xác định | Không suy ra thời gian thực tế từ độ phức tạp; cần dữ liệu, cách cài đặt, môi trường và phép đo |

Q09–Q10 là trường hợp thiếu dữ kiện, không phải khẳng định đã rà toàn corpus và chứng minh một chủ đề vắng mặt. Retrieval vẫn có thể trả đoạn liên quan; hiện chưa có LLM hoặc cơ chế từ chối để kiểm tra hành vi trả lời.

Cách kiểm tra: cố định các câu trên, chạy top-3 và xem từng đoạn có chứa nội dung tối thiểu hay chỉ khớp từ. Không tính là đạt chỉ vì trùng trang (một trang có bốn slide); chấp nhận trang khác nếu có bằng chứng tương đương. Q01–Q08 kiểm tra truy xuất bằng chứng, Q09–Q10 dành cho kiểm tra thiếu dữ kiện khi có phần trả lời. Kết quả chạy Q01–Q08 ở mục 12.

## 12. Kết quả BM25 trên tám câu debug

Chạy ngày 19/10/2026 bằng hàm `retrieval.search`, k=3, trên 417 chunk Toán Rời Rạc. Lấy nguyên câu hỏi Q01–Q08 từ bảng mục 11; đọc nội dung cả 24 kết quả và đối chiếu bằng chứng đã chọn. Không thay câu hỏi, tham số BM25 hoặc code để đạt kết quả. Không chạy ingestion, không sửa DB, không gọi LLM.

| Câu | Kết quả đầu tiên: file / trang PDF / vùng | Điểm BM25 | Đánh giá nội dung và các kết quả tiếp theo |
|---|---|---:|---|
| Q01 | chap3_1.7m.pdf / 2 / trên trái | 19.460 | Đủ định nghĩa. Hạng 2–3 chỉ là mục lục ở chương 4 và 2 |
| Q02 | chap3_1.7m.pdf / 2 / dưới trái | 15.638 | Đủ hai yêu cầu không lặp, không bỏ sót. Hạng 2 nói về các dạng đồ thị; hạng 3 nói về phương pháp sinh |
| Q03 | chap8_1.2m.pdf / 2 / trên trái | 15.682 | Đủ định nghĩa cây và rừng. Hạng 2 là cạnh an toàn của Kruskal/Prim; hạng 3 là ứng dụng luồng |
| Q04 | chap8_1.2m.pdf / 2 / dưới phải | 28.434 | Đủ định nghĩa cây khung, nhưng ký hiệu tập con dùng font đặc biệt. Hạng 2–3 là cây/rừng và cây khung nhỏ nhất |
| Q05 | chap9_1.8m.pdf / 6 / dưới phải | 13.678 | Có điều kiện trọng số không âm. Hạng 2 lệch sang tối ưu tổ hợp; hạng 3 chứa giả thiết Dijkstra trực tiếp |
| Q06 | chap9_1.8m.pdf / 7 / trên phải | 43.534 | Đủ điều kiện dừng khi t có nhãn cố định. Hạng 2–3 nói về các dạng đường đi ngắn nhất và tìm đường bằng DFS/BFS |
| Q07 | chap10_1.5m.pdf / 2 / trên trái | 18.328 | Đủ đặc điểm nguồn và đích trong mô hình mạng này. Hạng 2–3 chỉ liên quan nguồn/đích hoặc ứng dụng mạng |
| Q08 | chap10_1.5m.pdf / 2 / dưới trái | 21.058 | Đúng đoạn hai điều kiện; bất đẳng thức còn nhận ra nhưng công thức cân bằng bị tách dòng/ký hiệu font. Hạng 2 cũng chứa hai điều kiện với cùng lỗi công thức; hạng 3 lệch sang thứ tự tôpô |

**Kết quả truy xuất bằng chứng:** 8/8 câu có vùng bằng chứng phù hợp ở hạng 1, do đó cũng nằm trong top-3. Đây là kết quả thủ công trên bộ debug nhỏ đã chọn từ tài liệu, không phải độ chính xác chung của hệ thống hoặc đánh giá câu trả lời RAG. Q05 chấp nhận trang 6 như bằng chứng thay thế đã ghi trước khi chạy.

**Chất lượng nội dung:** Q01–Q07 có phần văn bản cần thiết để trả lời về khái niệm; Q04 vẫn có ký hiệu font cần chú ý. Q08 chỉ xác nhận tìm đúng vùng bằng chứng, chưa coi văn bản công thức đủ tin cậy để trả lời đầy đủ. Không đánh đồng tìm đúng trang/vùng với trích xuất đúng công thức.

**Vấn đề còn lại:** top-3 chứa mục lục, nội dung gần chủ đề và đoạn lệch chủ đề. Điểm số không phải độ tin cậy và không so sánh trực tiếp giữa các câu để chọn ngưỡng từ chối. Chưa thử Q09–Q10 vì chưa có thành phần trả lời/kiểm tra thiếu dữ kiện.

Bước tiếp theo đề xuất: bổ sung câu hỏi diễn đạt khác và nội dung khó hơn để kiểm tra điểm yếu của retrieval trước khi sửa; giữ tám câu này làm mốc so sánh. Với câu hỏi công thức, cần xử lý hoặc kiểm tra bằng chứng PDF riêng trước khi nối phần trả lời.

## 13. Kiểm tra cách diễn đạt khác

Tám câu dưới đây được cố định trước khi chạy; đáp án tối thiểu và vùng bằng chứng giữ như câu Q tương ứng ở mục 11. Chỉ thay cách hỏi, không thêm kiến thức cần trả lời. Đây vẫn là dữ liệu debug do người phát triển soạn, chưa phải đánh giá độc lập hoặc câu hỏi thực tế từ sinh viên.

| ID | Câu hỏi diễn đạt khác | Đối chiếu |
|---|---|---|
| P01 | Nếu đề yêu cầu xuất ra toàn bộ cấu hình hợp lệ thì đó là dạng bài gì? | Q01 |
| P02 | Khi xuất danh sách cấu hình, cần tránh những lỗi nào để kết quả vừa đủ vừa không lặp? | Q02 |
| P03 | Một cấu trúc không có chu trình nhưng bị tách thành nhiều thành phần thì khác cây ở đâu? | Q03 |
| P04 | Giữ tất cả đỉnh, chọn một phần cạnh để tạo thành cây thì cấu trúc thu được gọi là gì? | Q04 |
| P05 | Muốn áp dụng Dijkstra thì độ dài các cạnh phải đáp ứng ràng buộc nào? | Q05 |
| P06 | Đã cố định nhãn đỉnh đích rồi, có cần tiếp tục Dijkstra nếu chỉ quan tâm đường tới đỉnh đó không? | Q06 |
| P07 | Trong mạng luồng, nơi phát và nơi thu được phân biệt bằng chiều các cung như thế nào? | Q07 |
| P08 | Để lượng đi qua các cung tạo thành luồng hợp lệ, phải tuân theo giới hạn và quy tắc cân bằng nào? | Q08 |

### Kết quả chạy P01–P08

Ngày 19/10/2026, dùng cùng `retrieval.search`, k=3 và 417 chunk như mục 12. Đã đọc 24 đoạn trả về. Không thay code, không thêm từ đồng nghĩa theo đáp án, không sửa câu hỏi sau khi chạy.

| Câu | Hạng đầu tiên có bằng chứng phù hợp trong top-3 | File / trang PDF / vùng | Nhận xét |
|---|---|---|---|
| P01 | 1 | chap3_1.7m.pdf / 2 / dưới trái | Bằng chứng thay thế: đoạn nêu tên bài toán liệt kê tổ hợp và việc xây dựng tất cả cấu hình, đủ nhận diện dạng bài |
| P02 | 2 | chap3_1.7m.pdf / 2 / dưới trái | Hạng 1 là định nghĩa bài toán, chưa có hai yêu cầu cần tìm |
| P03 | 1 | chap8_1.2m.pdf / 2 / trên trái | Có định nghĩa cây/rừng và các thành phần liên thông |
| P04 | Không có | — | Top-3 gồm số Ramsey, giới thiệu đồ thị và liên thông có hướng; không có định nghĩa cây khung |
| P05 | Không có | — | Top-3 gồm xâu nhị phân, DFS và cây khung nhỏ nhất; không có giả thiết Dijkstra |
| P06 | 2 (bằng chứng trực tiếp) | chap9_1.8m.pdf / 7 / trên phải | Hạng 1 có ý nghĩa nhãn cố định, liên quan và có thể suy luận; quy tắc dừng sớm được phát biểu trực tiếp ở hạng 2 |
| P07 | Không có | — | Hai hạng đầu cùng trang PDF 2 chương 10 nhưng nói về điều kiện/giá trị luồng, không nêu đầy đủ nguồn không có cung vào và đích không có cung ra |
| P08 | 1 | chap10_1.5m.pdf / 2 / trên phải | Đúng vùng hai điều kiện; lỗi tách dòng và ký hiệu công thức vẫn tồn tại |

Theo tiêu chí bằng chứng trực tiếp (chấp nhận đoạn thay thế đủ ý của P01): 3/8 câu có bằng chứng ở hạng 1, 5/8 trong top-3; 3/8 chưa có đủ bằng chứng trong top-3. Với P06 dùng tiêu chí chặt là quy tắc dừng được phát biểu trực tiếp, không tính đoạn chỉ cho phép suy luận. P08 tính tìm đúng vùng, chưa tính công thức trích xuất đủ tin cậy. Các con số chỉ mô tả bộ debug này, không phải độ chính xác tổng quát.

**Điểm yếu quan sát:** P04 bỏ từ “cây khung”, P05 dùng “độ dài các cạnh” thay “trọng số”, P07 dùng “nơi phát/nơi thu” thay “đỉnh nguồn/đỉnh đích”. BM25 hiện cộng điểm từ trùng riêng lẻ nên từ phổ biến có thể lấn át thuật ngữ quan trọng. Đây là chẩn đoán từ các đoạn trả về, chưa phải kết luận nhân quả đã kiểm chứng bằng thí nghiệm tách từng yếu tố.

**Hướng xử lý tiếp:** thử giảm ảnh hưởng từ chức năng phổ biến với cấu hình tùy chọn, so sánh cả Q01–Q08 và P01–P08 trước khi giữ thay đổi. Không thêm quy tắc riêng cho từng câu hoặc tự suy ra từ đồng nghĩa chỉ từ đáp án. Nếu khớp từ vẫn bỏ sót cách diễn đạt tương đương, triển khai và so sánh retrieval ngữ nghĩa/hybrid theo kế hoạch. Chưa thực hiện các thay đổi đó trong bước kiểm tra này.

## 14. Thử bỏ từ phổ biến khỏi câu hỏi

Thử ngày 19/10/2026 trong bộ nhớ, không sửa retrieval.py. Chỉ lọc token câu hỏi, giữ nguyên văn bản tài liệu, thống kê và công thức BM25. Danh sách thử thủ công, chưa coi là bộ stopword tiếng Việt chuẩn:

```text
là thì gì nào của một các những được để và với có cho khi trong như đó này hãy tôi bạn
```

Giữ nguyên từ phủ định “không”, số và tên thuật toán. Không áp dụng danh sách này vào sản phẩm vì kết quả dưới đây giảm so với baseline.

| Bộ câu | Hạng 1 trước → sau | Trong top-3 trước → sau |
|---|---|---|
| Q01–Q08 | 8/8 → 5/8 | 8/8 → 6/8 |
| P01–P08 | 3/8 → 3/8 | 5/8 → 6/8 |
| Tổng | 11/16 → 8/16 | 13/16 → 12/16 |

Hạng bằng chứng trước → sau, dấu “—” nghĩa là không có trong top-3:

```text
Q01 1→—   Q02 1→—   Q03 1→1   Q04 1→1
Q05 1→2   Q06 1→1   Q07 1→1   Q08 1→1
P01 1→1   P02 2→2   P03 1→1   P04 —→—
P05 —→—   P06 2→2   P07 —→3   P08 1→1
```

Đối chiếu theo vùng bằng chứng đã xác định ở mục 11–13, gồm bằng chứng thay thế của P01, Q05 và bằng chứng dừng sớm trực tiếp của P06. Đây là kiểm tra debug, không phải chất lượng trả lời tổng quát; lỗi công thức Q08/P08 chưa được xử lý.

Ví dụ Q01: khi bỏ “là gì”, ba hạng đầu trở thành các đoạn mục lục lặp ở chương 4, 2 và 3, không có định nghĩa. P07 được cải thiện lên hạng 3 nhưng không bù được các câu bị mất. Kết luận: chưa chấp nhận cách bỏ từ này; giữ nguyên thuật toán hiện có.

Lệnh tự kiểm tra tại thư mục gốc dự án (không tạo output hoặc sửa dữ liệu):

```powershell
$ragPython = 'C:\Users\ADMIN\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $ragPython -B -X utf8 code/retrieval.py 'Bài toán liệt kê tổ hợp là gì?' --chunks data/processed/toan_roi_rac/chunks.jsonl -k 3
& $ragPython -B -X utf8 code/retrieval.py 'bài toán liệt kê tổ hợp' --chunks data/processed/toan_roi_rac/chunks.jsonl -k 3
```

Phép so sánh 16 câu được chạy bằng Python tạm qua PowerShell (`@' ... '@ | & $ragPython -B -X utf8 -`): lấy bảng câu hỏi riêng ở mục 11 và 13, kiểm tra đúng 16 ID duy nhất, gọi `search` với câu gốc rồi với câu đã lọc, đối chiếu vùng bằng chứng. Lần thử đầu lấy cả bảng kết quả do biểu thức tìm quá rộng; đã loại bỏ lần đó và chạy lại đúng 16 câu để lập bảng trên. Không tạo script mới và không thay bộ unit test vì chưa đổi code.

Bước tiếp theo: xem xét xử lý các đoạn mục lục lặp và so sánh retrieval ngữ nghĩa theo kế hoạch. Cần đo lại trên cả hai bộ câu trước khi chấp nhận bất kỳ thay đổi nào; không tiếp tục tinh chỉnh danh sách bỏ từ chỉ để khớp bộ debug.

## 15. Thử gộp đoạn trùng trong danh sách kết quả

Ngày 19/10/2026, chạy Python tạm qua PowerShell, chỉ đọc chunks và câu hỏi. Mỗi câu được chấm BM25 trên toàn bộ 417 chunk bằng `search(query, chunks, k=len(chunks))`; sau khi sắp hạng, giữ bản xuất hiện đầu tiên của mỗi nội dung giống nhau rồi lấy ba kết quả. Khóa so trùng là `' '.join(unicodedata.normalize('NFC', text).split())`, phân biệt hoa/thường và giữ dấu câu, số, ký hiệu. Không lọc riêng mục lục, không thay thống kê BM25, không xóa artifact hoặc mất bản nguồn trong dữ liệu gốc.

Kiểm kê: 417 chunk, 365 nội dung duy nhất và 16 nhóm có từ hai bản trùng trở lên. Ví dụ: trang giới thiệu môn/nhóm giảng viên lặp 10 lần, mục lục lý thuyết đồ thị lặp 6 lần, mục lục chương luồng lặp 6 lần. Chưa kiểm tra mọi nhóm bằng ảnh PDF, nên đây là thống kê trùng văn bản, không phải phân loại tự động trang mục lục.

| Tiêu chí trên Q01–Q08 và P01–P08 | Trước | Sau gộp |
|---|---:|---:|
| Có bằng chứng trực tiếp/phù hợp ở hạng 1 | 11/16 | 11/16 |
| Có bằng chứng trong top-3 | 13/16 | 13/16 |
| Câu có nội dung trùng nhau trong top-3 | 1/16 | 0/16 |

Q01 là câu duy nhất đổi danh sách top-3: hạng 3 trước đây lặp nguyên mục lục ở hạng 2; sau gộp, thay bằng một mục lục khác về chương liệt kê. Đã đọc đoạn thay thế: vẫn chưa thêm bằng chứng mới cho đáp án. Ba câu P04/P05/P07 chưa có đủ bằng chứng trong top-3 như trước. Q08/P08 vẫn còn lỗi công thức, không được coi là trích xuất công thức thành công.

Kết luận: gộp trùng có lợi cho độ đa dạng nội dung ở Q01 nhưng chưa tăng số câu tìm được bằng chứng trên bộ debug. Không triển khai thay đổi vào retrieval.py trong bước này. Gộp nội dung trùng cũng không đồng nghĩa loại mọi mục lục; chưa thử giảm điểm mục lục hoặc thay corpus tính BM25, nên không kết luận những cách đó vô hiệu.

Để tự xem ví dụ bị lặp, chạy lệnh hiện tại và so nội dung hạng 2–3:

```powershell
$ragPython = 'C:\Users\ADMIN\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $ragPython -B -X utf8 code/retrieval.py 'Bài toán liệt kê tổ hợp là gì?' --chunks data/processed/toan_roi_rac/chunks.jsonl -k 3
```

Bước tiếp theo nên tập trung cách tìm theo ý nghĩa để xử lý ba câu diễn đạt khác bị bỏ sót; cần chọn mô hình và cách chạy trước khi triển khai, giữ BM25 hiện tại làm mốc. Chưa tải mô hình, gọi API hoặc tạo chỉ mục embedding trong lần này.

## 16. Code embedding/FAISS và lệnh chạy

Bổ sung ngày 19/10/2026 vào retrieval.py, không thêm module/script. Cài thêm dependency trong code/.deps, khóa phiên bản trực tiếp trong requirements.txt; chưa chuyển sang uv/lock. PyMuPDF và hai artifact processed giữ nguyên.

**Luồng:** chunks → OpenAI text-embedding-3-small (1536 chiều) → chuẩn hóa vector → FAISS IndexFlatIP. Câu hỏi dùng cùng model/số chiều và chuẩn hóa để so cosine. Giữ BM25 mặc định, không bỏ từ phổ biến hoặc tự loại mục lục. Cách gọi dựa trên [OpenAI Docs: Embeddings API](https://developers.openai.com/api/reference/resources/embeddings/methods/create); phép tìm cosine theo [FAISS: MetricType and distances](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances).

Chỉ mục phát triển dự kiến ở runtime/indexes/toan_roi_rac/, có hai file thực sự cần: index.faiss (vector), metadata.json (model, số chiều, metric, checksum, thứ tự chunk_id và thống kê token). Chưa có chỉ mục thật tại đó. Không sao chép thêm chunks. Khi chunks thay đổi dù chỉ khoảng trắng, code yêu cầu chỉ mục tương ứng; không dùng lẫn. Lỗi API không tự retry; không xuất key hoặc nội dung lỗi dịch vụ. Lỗi giữa chừng có thể đã tốn phí các batch trước và chưa có cache/resume; chưa có active snapshot hoặc nối SQLite.

### Chạy từng bước trong PowerShell

Mở PowerShell tại KH DATN, dùng cùng cửa sổ đã đặt OPENAI_API_KEY:

```powershell
cd 'C:\Users\ADMIN\Desktop\KH DATN'
$ragPython = 'C:\Users\ADMIN\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'

# 1. Kiểm kê; không gọi embedding API, không cần key:
& $ragPython -B -X utf8 code/retrieval.py --chunks data/processed/toan_roi_rac/chunks.jsonl --plan-index

# 2. Tạo chỉ mục mới; gửi nội dung chunk tới OpenAI, có phí API:
& $ragPython -B -X utf8 code/retrieval.py --chunks data/processed/toan_roi_rac/chunks.jsonl --build-index runtime/indexes/toan_roi_rac

# 3. Tìm theo ngữ nghĩa; gửi câu hỏi tới OpenAI, có phí API:
& $ragPython -B -X utf8 code/retrieval.py 'Muốn áp dụng Dijkstra thì độ dài các cạnh phải đáp ứng ràng buộc nào?' --chunks data/processed/toan_roi_rac/chunks.jsonl --index runtime/indexes/toan_roi_rac -k 3

# 4. So cùng câu với BM25; không gọi API:
& $ragPython -B -X utf8 code/retrieval.py 'Muốn áp dụng Dijkstra thì độ dài các cạnh phải đáp ứng ràng buộc nào?' --chunks data/processed/toan_roi_rac/chunks.jsonl -k 3
```

Nếu chưa đặt key, nhập ẩn trong cửa sổ đó (không gửi key qua chat):

```powershell
$ragKey = Read-Host 'Nhap OpenAI API key' -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('', $ragKey).Password
Remove-Variable ragKey
[bool]$env:OPENAI_API_KEY
```

Key chỉ có hiệu lực với cửa sổ đó và tiến trình con. Không ghi key vào code hoặc README. --build-index từ chối thư mục tồn tại; mỗi batch tối đa 16 đoạn, không tự cắt input quá 8191 token. --subject lọc tên môn trước lấy top-k; chưa dùng subject_id từ SQLite. --plan-index có thể cần mạng lần đầu để tiktoken tải bảng mã tokenizer, nhưng không gửi văn bản cho embedding API.

**Đã chạy:** --plan-index trả 417 chunk, 64.583 token, dài nhất 438 token. 19/19 unit test pass: FAISS thật với vector giả, đảo thứ tự response, cosine, URI trang, lọc môn trước top-k, từ chối checksum/cấu hình sai, response sai số chiều, thiếu key và không xuất artifact khi lỗi. SDK import/khởi tạo client thành công nhưng không gọi API. BM25 Dijkstra vẫn trả chương 9/trang PDF 7.

**Chưa chạy được:** phiên trợ lý không có OPENAI_API_KEY. Lệnh --build-index đã thử và dừng với thông báo thiếu key, không gọi API hoặc tạo thư mục index. Vì vậy chưa có kết quả dense thật và chưa kết luận cải thiện so với BM25. Sau khi tạo chỉ mục trong PowerShell có key, chạy cùng 16 câu và đối chiếu bằng chứng như mục 11–13.

## 17. Chỉ mục thật và kết quả P05 do người dùng chạy

Cập nhật sau mục 16: người dùng đã thiết lập thanh toán API, chạy --build-index thành công trong PowerShell riêng và gửi kết quả. Model text-embedding-3-small, 1536 chiều, 417 chunk, 64.583 token đầu vào, chunk dài nhất 438 token. Đã kiểm tra tồn tại hai file index.faiss và metadata.json tại runtime/indexes/toan_roi_rac/. Chỉ mục này dùng để phát triển, chưa nối SQLite hoặc active snapshot. Không cần chạy lại --build-index để đặt câu hỏi.

Người dùng chạy P05: “Muốn áp dụng Dijkstra thì độ dài các cạnh phải đáp ứng ràng buộc nào?” và gửi nguyên kết quả terminal:

| Hạng | File / trang PDF / vùng theo nội dung | Cosine | Bằng chứng |
|---|---|---:|---|
| 1 | chap9_1.8m.pdf / 6 / dưới phải | 0.732 | Trọng số trên các cung không âm — đủ trả lời |
| 2 | chap9_1.8m.pdf / 7 / trên phải | 0.694 | Điều kiện dừng và định lý; liên quan nhưng không nêu điều kiện trọng số |
| 3 | chap9_1.8m.pdf / 7 / trên trái | 0.678 | Giả thiết w[u,v] ≥ 0 — đủ trả lời |

BM25 trước đây không tìm được bằng chứng P05 trong top-3; dense đưa bằng chứng lên hạng 1. Đây là cải thiện quan sát trên một câu, không suy ra chất lượng chung hoặc 73,2% chính xác từ cosine 0.732. Chưa có kết quả dense của 15 câu còn lại. Trợ lý chỉ đọc trạng thái và kết quả người dùng cung cấp trong bước ghi nhận, không gọi lại API.

Bước tiếp theo: thử hai câu từng bỏ sót P04 và P07 bằng --index hiện có, rồi so đủ Q01–Q08/P01–P08 trước khi triển khai hybrid.

## 18. Kiểm tra toàn bộ kho học liệu ngày 23/10/2026

Theo yêu cầu kiểm tra toàn bộ một lượt, đã thay phép lấy mẫu ban đầu bằng kiểm tra lớp chữ trên **cả 7.536 trang của 192 PDF**. Kho vẫn có **237 tệp trong 19 thư mục môn**: 192 PDF, 19 DOCX, 17 PPTX, 2 PPT, 4 ZIP và 3 RAR. Đây là tệp nguồn hiện có, chưa phải corpus đã nạp hoặc đã duyệt.

**Phạm vi và cách kiểm tra:** tính SHA-256 cho toàn bộ 237 tệp; mở từng PDF và đọc chữ, vị trí dòng, kích thước trang, ký tự font đặc biệt và vị trí ảnh trên từng trang bằng PyMuPDF. Đã render và xem trang giữa của từng PDF (192 trang thu nhỏ), cộng một trang nội dung KTLT ở kích thước lớn để đối chiếu dấu hiệu mất chữ. Với DOCX/PPTX, kiểm tra CRC toàn gói, phân tích XML và đọc lớp chữ; với PPT cũ, mở cấu trúc OLE và đọc bản ghi chữ. Tệp nén được đọc trong bộ nhớ để kiểm tra CRC và đối chiếu SHA-256 với bản giải nén, không tạo thêm bản tài liệu trên đĩa.

Đây là kiểm tra kỹ thuật toàn kho, không phải đọc hiểu toàn bộ học liệu hay xác minh từng hình/công thức. Chưa render từng trang PDF, Word hoặc từng slide PowerPoint; chưa đo chất lượng retrieval trên kho mới. Bố cục quan sát ở trang giữa cần được kiểm tra lại nếu một tài liệu có nhiều kiểu trang.

### PDF theo từng môn

Tất cả 192 PDF mở và đọc lớp chữ được mà không báo lỗi, không yêu cầu mật khẩu, không cần cơ chế sửa file của PyMuPDF. Điều này không có nghĩa mọi trang đều có chữ dùng được.

“Ít chữ” là dưới 40 ký tự chữ/số trên toàn trang; “font đặc biệt” là ít nhất 5 ký tự vùng Unicode riêng hoặc ký tự thay thế trên trang. Ngưỡng chỉ đánh dấu để rà soát, không dùng để tự loại tài liệu. Font đặc biệt có thể chỉ là dấu đầu dòng Wingdings, không đồng nghĩa văn bản hỏng.

| Thư mục môn | PDF | Trang | Trang ít chữ | Trang có font đặc biệt |
|---|---:|---:|---:|---:|
| ANDROID | 24 | 822 | 171 | 1 |
| BigData | 14 | 500 | 151 | 0 |
| CNW | 18 | 733 | 41 | 0 |
| CSDL | 11 | 421 | 31 | 10 |
| CTDL & TT | 15 | 654 | 57 | 15 |
| Hệ Nhúng | 10 | 386 | 34 | 0 |
| Hệ phân tán | 7 | 474 | 116 | 54 |
| Hệ Điều Hành | 1 | 136 | 3 | 1 |
| IOT | 1 | 349 | 94 | 0 |
| KTLT | 1 | 49 | 49 | 0 |
| Lập trình mạng | 0 | 0 | — | — |
| Mạng máy tính | 1 | 112 | 9 | 0 |
| Nhập môn CNTT & TT | 17 | 529 | 22 | 172 |
| OOP | 1 | 12 | 0 | 0 |
| PTTKHT | 14 | 574 | 2 | 163 |
| Toán Rời Rạc | 11 | 107 | 0 | 57 |
| TTUD | 14 | 479 | 89 | 6 |
| XLTH | 22 | 379 | 0 | 4 |
| ĐIện tử | 10 | 820 | 46 | 0 |
| **Tổng** | **192** | **7.536** | **915** | **483** |

Có 131 PDF chứa ít nhất một trang ít chữ; trong 915 trang ít chữ có 134 trang không đọc ra ký tự chữ/số và 791 trang có một ảnh chiếm ít nhất 45% diện tích trang. Các số này chồng lấp, không cộng với nhau; bao gồm cả trang tiêu đề, sơ đồ, trang trống và nội dung dạng ảnh. Không kết luận tất cả 915 trang cần OCR. Ngược lại, trang vượt ngưỡng 40 ký tự vẫn có thể mất nhãn sơ đồ, mã nguồn hoặc công thức trong ảnh.

Các điểm cần xử lý trước khi nạp rộng:

- **KTLT:** `lec1._ktlt_9.7m.pdf` có 49/49 trang không đọc ra chữ. Trang 10 nhìn rõ nội dung nhưng có 490 đối tượng nét vẽ và không có lớp chữ; không gọi đây là bản scan chỉ từ hiện tượng đó. Cần bản nguồn có chữ hoặc OCR trước khi dùng cho tìm kiếm.
- **BigData:** `4.6_presto_4.4m.pdf` có 34/52 trang ít chữ; `9_lambda_data_processing_architecture_3.2m.pdf` có 10/14 trang ít chữ. **TTUD:** `week10-chap5-graph-algorithms_DFS_3.7m.pdf` có 30/50 trang ít chữ. Đây là ba PDF ngoài KTLT có ít nhất nửa số trang bị đánh dấu; cần rà soát phần ảnh/sơ đồ, không tự bỏ cả file.
- **Bố cục bốn slide/trang:** đã thấy ở trang giữa của cả 11 PDF Toán Rời Rạc và PDF OOP `bai_01_-_tong_quan_oop_2.0m.pdf`. Dùng `slides-2x2` làm cấu hình ứng viên, kiểm tra thêm trang biên trước khi nạp. Không dùng `page-text` chung cho toàn kho.
- **Bố cục còn lại:** trang giữa của các PDF khác là một slide/trang hoặc trang tài liệu/thực hành; `page-text` là cấu hình ứng viên. Không tự coi mọi trang trong một file có cùng bố cục hoặc đủ chữ.
- **Ký hiệu và công thức:** 483 trang thuộc 50 PDF có dấu hiệu font đặc biệt. Kiểm tra font cho thấy phần lớn ký tự thường gặp đến từ Wingdings/Wingdings 2, ngoài ra có SymbolMT và CIDFont dùng cho toán học. Toán Rời Rạc, XLTH, Điện tử và các tài liệu thuật toán vẫn cần đối chiếu công thức/hình; số chữ đọc được không chứng minh công thức đúng.

### Word và PowerPoint

19 DOCX và 17 PPTX đều qua kiểm tra CRC và phân tích XML, đọc được chữ. Hai PPT cũ mở được cấu trúc OLE, đọc được các bản ghi chữ mà không gặp bản ghi vượt giới hạn dữ liệu; chưa kiểm tra trình chiếu bằng PowerPoint.

- **18 DOCX có mã học phần và thông tin học phần**, tương ứng 18 thư mục ngoài Toán Rời Rạc. Dùng để đối chiếu tên/mã môn, mục tiêu và đề cương; không coi đó là nội dung bài giảng đầy đủ. Các mã đọc được: ANDROID IT4785; BigData IT4931; CNW IT4409; CSDL IT3090; CTDL & TT IT3011; Hệ Nhúng IT4210; Hệ phân tán IT4611; Hệ Điều Hành IT3070; IOT IT4735; KTLT IT3040; Lập trình mạng IT4060; Mạng máy tính IT3080; Nhập môn CNTT & TT IT2000; OOP IT3100; PTTKHT IT3120; TTUD IT3170; XLTH IT4172; Điện tử IT3420. Chưa ghi các mã này vào DB.
- **Một DOCX hướng dẫn thực hành:** `Mạng máy tính/Lab_IT3080_Mang_may_tinh_20210405.docx`; giữ như học liệu, cần tránh nạp trùng nội dung với PDF thực hành nếu chọn cả hai định dạng. Chưa đối chiếu toàn văn hai định dạng để kết luận chúng tương đương hoàn toàn.
- **17 PPTX có 861 slide**, gồm Hệ Điều Hành: 1 file/52 slide; Lập trình mạng: 7 file/211 slide; Mạng máy tính: 4 file/464 slide; TTUD: 5 file/134 slide. Có 92 slide đọc ra dưới 40 ký tự chữ/số; đây cũng là dấu hiệu rà soát, không phải 92 slide hỏng.
- **Hai PPT cũ** thuộc Mạng máy tính, chương 2 và 5. Đọc được chữ trong bản ghi, nhưng bản ghi có thể chứa dữ liệu lịch sử; chưa dùng phép đếm bản ghi làm số slide hiện hành. Cần chuyển đổi có kiểm tra hoặc bổ sung bộ đọc trước khi nạp.

Pipeline hiện chỉ nhận PDF; DOCX/PPTX/PPT chưa phải đầu vào được hỗ trợ. Lập trình mạng hiện có nguồn slide, nhưng chưa có PDF để chạy pipeline hiện tại.

### Trùng lặp và tệp nén

**Không có hai tệp trong 237 tệp ngoài trùng hoàn toàn theo SHA-256.** Điều này không loại trừ nội dung giống nhau khác định dạng hoặc khác phiên bản. Hai PDF CNW `lec_8-backend-student_2.5m.pdf` và `lec_8-backend_2.5m.pdf` có phần nội dung chung qua ảnh mẫu nhưng toàn văn sau chuẩn hóa khoảng trắng khác nhau; giữ cả hai để chọn vai trò/phiên bản khi nạp, không tự xóa.

Đã kiểm tra CRC và đọc đủ **74 tệp thành viên** trong 7 tệp nén; từng tệp đều khớp SHA-256 với bản đã giải nén trong cùng thư mục môn:

| Tệp nén | Tệp thành viên khớp |
|---|---:|
| ANDROID/slides_-_soict_format_16.5m.zip | 24/24 |
| CSDL/it3090(e)_15.5m.rar | 11/11 |
| Mạng máy tính/slide_mang_may_tinh_(vn)_17.9m.zip | 6/6 |
| Mạng máy tính/tai_lieu_thuc_hanh_13.5m.zip | 2/2 |
| Nhập môn CNTT & TT/it2000-_thuc_hanh_3.0m.rar | 4/4 |
| Nhập môn CNTT & TT/nhap_mon_cntt_21.4m.rar | 13/13 |
| PTTKHT/ooad_8.1m.zip | 14/14 |

Khớp với xác nhận của người dùng: các bản nén chỉ đang được giữ lại. Bỏ qua ZIP/RAR khi nạp để tránh trùng, không cần giải nén lại. Giữ nguyên tệp nén theo trao đổi hiện tại.

### Kết luận để chọn bước nạp

Ưu tiên thử một PDF CSDL với `page-text` hoặc PDF OOP với `slides-2x2`, đăng ký môn và nạp vào output mới qua SQLite, rồi kiểm tra đoạn/trang nguồn. KTLT cần nguồn chữ/OCR; các PDF giàu ảnh và công thức cần kiểm tra nội dung tương ứng; Word/PowerPoint cần bộ đọc hoặc chuyển đổi trước. Không nạp toàn kho với một cấu hình hoặc tạo embedding hàng loạt khi chưa kiểm chứng chất lượng đầu ra.

**Trạng thái sau kiểm tra:** chưa đăng ký danh mục, chưa nạp tài liệu mới, chưa đổi code/DB, chưa chạy OCR hoặc gọi API. Hai artifact cũ vẫn tổng 435 chunk. DB chính vẫn schema v1, 0 môn/tài liệu/version ở lần kiểm tra chỉ đọc trong phiên trước. Metadata chỉ mục Toán Rời Rạc đọc được: `text-embedding-3-small`, 1536 chiều, 417 chunk; checksum chunks khớp ở lần đối chiếu trước. Không dùng kết quả kiểm tra kho nguồn để tuyên bố DB hoặc toàn kho đã tra cứu được.


## Sản phẩm học tập EduRAG (05/12/2026)

Các trang Thư viện, Luyện tập, Ôn tập, Tiến độ và Ghi chú (`learning_ui.py`) gọi service trong `edu/`. Các trang này cần DB schema v4: tạo mới thì tự có v4; DB v3 phải nâng cấp bằng `python -m edu.db migrate --db <đường dẫn>`. Hỏi đáp vẫn dùng Policy C, có thêm trần token theo ngày (`product/PRODUCT_BUDGET.json`). Sinh quiz, tóm tắt và thẻ hiện chạy offline, có nhãn. Hướng dẫn: [`product/PRODUCT_USER_GUIDE.md`](../product/PRODUCT_USER_GUIDE.md).
