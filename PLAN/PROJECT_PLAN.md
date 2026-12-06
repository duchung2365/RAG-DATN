# KẾ HOẠCH TỔNG HỢP — HỆ THỐNG RAG CHO TẤT CẢ CÁC MÔN ĐÃ HỌC

Cập nhật kế hoạch nâng cấp: **25/11/2026**. Phần nền tảng được lập ngày 16/10/2026.

**Kế hoạch tiếp theo:** xem [mục 17 — Nâng cấp RAG có kiểm chứng](#17-kế-hoạch-nâng-cấp-rag-có-kiểm-chứng--25112026). [Mở bản HTML dễ đọc](RAG_NEXT_PLAN.html). Mục 17 là định hướng nâng cấp mới; các đoạn mô tả trạng thái chuẩn bị ở mục 15 là lịch sử tháng 10. Hiện trạng vận hành vẫn lấy từ [code/README.md](../code/README.md).

Đây là tài liệu kế hoạch chính, hợp nhất định hướng, phạm vi, dữ liệu, công nghệ, kiến trúc, cấu trúc dự án, thực nghiệm và quản lý phát triển. Tài liệu không bao gồm lịch thực hiện, phân chia theo tuần hoặc hạn hoàn thành. Phạm vi mới là **tất cả các môn người dùng đã học**, thay cho giới hạn 2 môn hoặc 3–5 môn trong các bản cũ. Các bản cũ được gom trong backups/before_cleanup_20261016.zip để tham khảo lịch sử; khi có khác biệt về phạm vi, dùng tài liệu này.

## 1. Đề tài và mục tiêu

**Nghiên cứu và xây dựng hệ thống hỏi đáp tài liệu các môn đã học sử dụng Retrieval-Augmented Generation (RAG), có trích dẫn nguồn và cơ chế cải tiến từ phản hồi đã xác minh.**

Bối cảnh xuất phát là học liệu tại SOICT/HUST. Phạm vi cá nhân bao gồm tất cả môn thực tế đã học, kể cả môn đại cương, cơ sở ngành, chuyên ngành và các nhóm khác nếu có trong danh sách của người dùng. Không tự giới hạn chỉ các môn CNTT.

Hệ thống giúp tìm đúng tài liệu và đoạn kiến thức, trả lời câu hỏi theo học liệu, mở được nguồn kiểm chứng, đồng thời cập nhật khi tài liệu thay đổi. RAG tìm bằng chứng rồi đưa cho LLM tạo câu trả lời; thêm tài liệu không đồng nghĩa huấn luyện lại model.

Mục tiêu đồ án gồm sản phẩm sử dụng được và kết quả thực nghiệm: phương pháp retrieval nào phù hợp với kho học liệu đa môn, ảnh hưởng của lọc môn và cách chia đoạn, chất lượng câu trả lời và đánh đổi về thời gian/chi phí.

## 2. Phạm vi tất cả môn đã học

### 2.1. Danh mục môn

Danh sách môn thực tế chưa được cung cấp. Không dùng các tên môn ví dụ trước đây như danh sách đã chốt. Nhập danh sách từ thông tin người dùng xác nhận hoặc bảng môn học do người dùng cung cấp; không cần lưu điểm hoặc thông tin cá nhân không phục vụ hệ thống.

Mỗi môn có mã ổn định `subject_id`, mã học phần nếu có, tên, tên viết tắt/tên tiếng Anh, nhóm môn và học kỳ đã học nếu cần. Một môn có thể xuất hiện trong nhiều học kỳ mà không nhân đôi kiến thức chung. Tài liệu dùng chung được liên kết với nhiều môn, không buộc sao chép file.

Danh mục môn được quản lý trong SQLite; `data/manifests/subjects.csv` là bản nhập/xuất để rà soát, không phải một cơ sở dữ liệu chỉnh sửa song song.

| Trạng thái dữ liệu của môn | Ý nghĩa |
|---|---|
| Chưa có tài liệu | Đã có trong danh mục nhưng chưa thể hỏi đáp từ nguồn |
| Đang xử lý | Đã nhận file, chưa công bố nguồn mới |
| Có thể tra cứu | Có tài liệu đã xử lý và chỉ mục hoạt động |
| Cần kiểm tra | Có file lỗi, thiếu văn bản hoặc vấn đề chất lượng |

Tất cả môn thuộc phạm vi quản lý. Chỉ môn có nguồn xử lý thành công mới có kiến thức để tra cứu. Giao diện thể hiện độ phủ thực tế, không tuyên bố đã trả lời được toàn bộ nội dung của một môn chỉ vì đã nạp một file.

### 2.2. Phạm vi hỏi đáp

- Chọn một môn, nhiều môn hoặc toàn bộ các môn có dữ liệu hoạt động.
- Có thể thu hẹp theo bộ tài liệu, loại tài liệu, bài/chương khi metadata có sẵn.
- Hiển thị phạm vi đã dùng cùng nguồn trích dẫn.
- Câu hỏi mơ hồ hoặc thuật ngữ trùng giữa môn cần làm rõ hoặc trình bày rõ các ngữ cảnh và nguồn; không âm thầm chọn một môn rồi khẳng định.
- Câu hỏi liên môn phải có bằng chứng tương ứng cho các phần được so sánh/tổng hợp.
- Nếu nguồn không đủ, thông báo chưa đủ căn cứ; không coi kiến thức chung của LLM là nội dung đã được tài liệu xác nhận.

Số môn không cố định trong code. Thêm môn bằng dữ liệu và metadata, không tạo package hay retriever riêng bằng mã nguồn cho từng môn.

## 3. Chức năng và giới hạn xử lý

### Chức năng cốt lõi

1. Quản lý danh mục tất cả môn đã học và độ phủ tài liệu.
2. Nạp PDF có văn bản, lưu nguồn gốc, môn liên quan, phiên bản và số trang.
3. Trích xuất, làm sạch, chia đoạn và lập chỉ mục có thể dựng lại.
4. Tìm kiếm BM25, dense và hybrid RRF; hỏi đáp theo phạm vi đã chọn.
5. Trả lời có citation mở đúng tài liệu/phiên bản/trang.
6. Thêm, thay thế, xóa; kiểm tra trùng, trạng thái xử lý và nguồn hoạt động.
7. Lưu lượt hỏi, bằng chứng, câu trả lời, cấu hình, độ trễ và token nếu API cung cấp.
8. Gửi và duyệt phản hồi; phân tích lỗi và đánh giá ít nhất một ứng viên cải tiến.
9. Xây benchmark và lưu kết quả thực nghiệm có thể tái lập.

### Khả năng mở rộng có điều kiện

OCR cho scan/ảnh rõ; đọc DOCX/PPTX/TXT; chia đoạn theo cấu trúc hoặc ngữ nghĩa; reranker; tự gợi ý môn; hội thoại nhiều lượt; xác thực và quyền nhiều người dùng. Mỗi khả năng chỉ được công bố khi có triển khai và kiểm tra tương ứng.

Phạm vi tất cả môn không đồng nghĩa mọi định dạng hoặc nội dung của các môn đều được hiểu đầy đủ. Bảng, sơ đồ, công thức, mã nguồn và chữ viết tay phải có kiểm tra riêng; PDF trích xuất được chữ chưa bảo đảm giữ được ngữ nghĩa của chúng. Với môn có nhiều nội dung này, ghi nhận phần chưa xử lý thay vì coi là nguồn hoàn chỉnh.

Fine-tuning, GraphRAG, agent, đa tác tử và hiểu đa phương thức sâu không thuộc kiến trúc cốt lõi đã chốt. Không tự thêm kỹ thuật nếu chưa có lỗi thực tế và phép đo chứng minh nhu cầu.

## 4. Công nghệ và công cụ quản lý

| Thành phần | Lựa chọn | Vai trò |
|---|---|---|
| Ngôn ngữ | Python | Mã nguồn ứng dụng và đánh giá |
| Kết nối pipeline | LangChain | Tích hợp xử lý, retrieval và model |
| Giao diện | Streamlit | Quản lý môn/tài liệu, hỏi đáp, phản hồi |
| PDF | PyMuPDF | Trích xuất văn bản và vị trí trang |
| Embedding | OpenAI `text-embedding-3-small` | Lựa chọn đã ghi trong kế hoạch; cùng cấu hình cho query và tài liệu |
| Vector search | FAISS | Chỉ mục dense |
| Keyword search | BM25 | Tìm thuật ngữ và từ khóa |
| Fusion | RRF | Ghép thứ hạng BM25 và dense |
| Sinh câu trả lời | DeepSeek API | Adapter đọc model ID từ cấu hình |
| Metadata và nghiệp vụ | SQLite | Môn, tài liệu, phiên bản, lượt hỏi, phản hồi |
| File gốc/artifact | Thư mục cục bộ | PDF, nội dung xử lý, chỉ mục |
| Phiên bản | Git | Quản lý mã nguồn, cấu hình và tài liệu |
| Môi trường/dependency | uv | `pyproject.toml`, `uv.lock`, `.venv` |
| Chất lượng code | Ruff | Kiểm tra và định dạng |
| Kiểm thử | pytest | Kiểm chứng các luồng quan trọng |

Kế hoạch trước ghi DeepSeek `deepseek-flash`; đây là lựa chọn được kế thừa từ tài liệu cũ, chưa phải xác nhận model ID hoặc chế độ API hiện còn khả dụng. Khi tích hợp phải xác minh model thực tế, tham số, giới hạn và giá; lưu model ID, cấu hình và ngày chạy. Không cố định tên model trong logic nghiệp vụ. Tài liệu này hợp nhất quyết định đã có, không báo cáo đã kiểm tra API hoặc cài đặt stack.

Các lựa chọn từng cân nhắc như Docling, embedding E5/BGE, Qdrant, FastAPI/React và các loại reranker được giữ là phương án thay thế nghiên cứu, không cài đồng thời mặc định. SQLite/FAISS là lựa chọn khởi đầu; dùng số đo bộ nhớ, tốc độ truy vấn và cập nhật để quyết định khi nào cần đổi kho tìm kiếm hoặc cơ sở dữ liệu.

## 5. Thiết kế dữ liệu

### 5.1. Ba nhóm dữ liệu tách biệt

- **Corpus:** học liệu gốc và nội dung trích xuất làm căn cứ trả lời.
- **Benchmark:** câu hỏi, đáp án tham khảo và nhãn bằng chứng để đánh giá.
- **Phản hồi:** ý kiến có trạng thái duyệt, dùng phân tích và đề xuất sửa.

Đáp án benchmark và phản hồi chưa duyệt không tự được đưa vào corpus. Câu trả lời LLM không trở thành kiến thức chuẩn.

### 5.2. Nguồn tài liệu

Thu thập slide, bài giảng, giáo trình, bài lab, bài tập và tài liệu liên quan của từng môn trong phạm vi quyền sử dụng. Ưu tiên file nguồn có văn bản rõ; hỗ trợ tài liệu tiếng Việt/Anh theo dữ liệu thực tế. Không lấy pháp luật, tư vấn học vụ hoặc dataset ngoài miền làm corpus chính chỉ vì có sẵn.

Với mỗi môn, kiểm kê tài liệu có/thiếu, định dạng, ngôn ngữ, số trang, khả năng trích xuất và nội dung cần OCR. Quy mô corpus được xác định từ danh mục môn và file thực tế, không giữ giới hạn 3–5 PDF/môn của bản kế hoạch cũ.

### 5.3. Thực thể chính

| Thực thể | Trường chính dự kiến |
|---|---|
| Subject | `subject_id`, mã học phần, tên, aliases, nhóm môn |
| Document | `document_id`, tên, loại, nguồn, quyền sử dụng |
| DocumentSubject | Liên kết tài liệu với một hoặc nhiều môn |
| DocumentVersion | `version_id`, `document_id`, checksum, đường dẫn, trạng thái, thời điểm |
| Page | Phiên bản, số trang PDF, văn bản; nhãn trang in nếu xác định được |
| Chunk | `chunk_id`, phiên bản, nội dung, vị trí trang/đoạn, bài/chương nếu có |
| IndexSnapshot | ID snapshot, danh sách phiên bản hoạt động, cấu hình embedding/chunking, vị trí artifact |
| QueryRun | Câu hỏi, phạm vi, snapshot, cấu hình, bằng chứng, câu trả lời, thời gian/token |
| Feedback | ID lượt hỏi, loại lỗi, góp ý, nguồn sửa, trạng thái, quyết định và lý do duyệt |

Dùng thống nhất `subject_id` trong mã nguồn và dữ liệu; ánh xạ `course_id` từ dữ liệu cũ nếu có. Trang PDF dùng mở nguồn phải phân biệt với số trang in trên nội dung. Một chunk qua nhiều trang lưu khoảng trang và ánh xạ đoạn nguồn đủ để kiểm chứng.

SQLite là nguồn trạng thái chính. Artifact processed/index và các file xuất liên kết bằng ID/phiên bản, không chỉnh sửa như bản dữ liệu chính thứ hai. Checksum giúp phát hiện file trùng; file được dùng cho nhiều môn cần bổ sung liên kết thay vì từ chối hoặc nhân đôi nội dung.

## 6. Luồng hoạt động

### Nạp và cập nhật

Chọn môn liên quan → nhận file và nguồn → kiểm tra checksum → tạo bản đang xử lý → trích xuất trang → làm sạch → chia đoạn → tạo vector → dựng BM25/FAISS trên cùng tập chunk → kiểm tra → công bố snapshot mới.

`document_service` sở hữu luồng này. Ingestion chuẩn bị nội dung; index manager xây artifact. Khi thay tài liệu, giữ bản cũ hoạt động đến khi bản mới hoàn tất. Với kho nhỏ có thể dựng lại chỉ mục; khi dữ liệu tăng cần đo để lựa chọn cập nhật từng phần. Không trộn hai chỉ mục thuộc các phiên bản corpus khác nhau.

SQLite và file không có một giao dịch chung: xây artifact ở vùng tạm, xác minh trước khi cập nhật con trỏ snapshot trong giao dịch DB; có quy tắc dọn artifact mồ côi và khôi phục sau lỗi. Bản cục bộ dùng một luồng ghi hoặc khóa cập nhật phù hợp.

### Hỏi đáp

Câu hỏi + phạm vi → lấy snapshot nhất quán → xác định tập nguồn hợp lệ → BM25/dense → RRF nếu dùng hybrid → chọn context theo ngân sách token → gán mã bằng chứng → gọi LLM → kiểm tra citation → hiển thị trả lời và nguồn → lưu lượt hỏi.

Lọc môn và phiên bản trước khi xếp hạng trong phạm vi đã chọn. Không lấy top-k toàn corpus rồi mới bỏ môn khác. Có thể tổ chức chỉ mục theo môn, ghép ứng viên và khử trùng khi chọn nhiều môn; chiến lược cụ thể cần kiểm tra tính nhất quán của điểm/thứ hạng. Không nạp toàn bộ mọi chỉ mục vào RAM nếu chưa đo tài nguyên.

Chọn nhiều môn hoặc tất cả môn phải xét nhiễu do thuật ngữ chung và khả năng một môn chiếm hết context. Ghi nguồn/môn của bằng chứng và đánh giá đủ bằng chứng cho câu liên môn, không chỉ tăng top-k không kiểm soát.

### Citation và thiếu căn cứ

Backend cấp mã bằng chứng và ánh xạ sang nguồn thật; không dùng đường dẫn do LLM tự tạo. Kiểm tra mã hợp lệ chưa chứng minh nội dung trích dẫn hỗ trợ phát biểu, nên phải đánh giá mức hỗ trợ riêng. Hiển thị rõ nguồn cũ không còn khả dụng. Nội dung tài liệu được coi là dữ liệu, không được thay chỉ dẫn hệ thống.

### Xóa tài liệu

Loại phiên bản khỏi snapshot hoạt động, làm mất hiệu lực cache liên quan nếu có, xác nhận lượt hỏi mới không dùng nguồn đó rồi mới báo hoàn tất. Lượt hỏi đang chạy giữ snapshot nhất quán; việc dọn file vật lý xét các lượt hỏi còn dùng và chính sách lưu nguồn cũ. Không giữ tài liệu riêng vô thời hạn chỉ để giữ lịch sử citation.

## 7. Phản hồi và cơ chế cải tiến

Phản hồi gồm hữu ích/không hữu ích, sai nội dung, thiếu nguồn, sai citation, sai phạm vi môn, thiếu tài liệu và góp ý sửa có bằng chứng. Trạng thái: chờ duyệt, chấp nhận, từ chối; lưu lý do và thời điểm quyết định.

Người duyệt kiểm tra nguồn và phân loại lỗi trích xuất/chunking/retrieval/generation/citation/phạm vi. Phản hồi chấp nhận là dữ liệu phân tích đã xác minh, không tự động sửa model hoặc trở thành tài liệu chuẩn. Nếu bổ sung một tài liệu từ phản hồi, tài liệu vẫn phải qua luồng quản lý nguồn và lập chỉ mục.

Một ứng viên cải tiến có vấn đề cụ thể, thay đổi có kiểm soát, baseline và phép đo độc lập. Nếu không cải thiện thì giữ baseline và báo kết quả. Nếu phản hồi mô phỏng, gắn nhãn rõ; lượt thích hoặc số lượt hỏi tăng không phải bằng chứng chất lượng tự tăng.

## 8. Thiết kế benchmark

Benchmark bao phủ danh mục môn có tài liệu, không chỉ những môn dễ trả lời. Báo số câu theo môn, loại câu, ngôn ngữ, độ khó và tình trạng nguồn. Môn chưa có nhãn phải ghi là chưa được đánh giá; không suy rộng kết quả từ vài môn sang tất cả môn.

Các nhóm câu gồm định nghĩa, tra cứu sự kiện/vị trí, thuật ngữ chính xác, giải thích, so sánh, nhiều đoạn, nhiều phần trong tài liệu, liên môn, câu mơ hồ và câu không có câu trả lời trong phạm vi. Với thuật ngữ trùng giữa môn, kiểm tra cả trường hợp đã chọn môn và tìm toàn kho.

Mỗi mẫu có `question_id`, câu hỏi, `subject_ids`, phạm vi tra cứu, loại câu, trạng thái có/không có đáp án, đáp án tham khảo và tập bằng chứng chuẩn. Bằng chứng lưu document/version/trang/vị trí/văn bản, không chỉ chunk ID. Câu có nhiều bằng chứng ghi rõ tập bắt buộc hoặc các tập thay thế hợp lệ.

Tách `debug`, `dev`, `test`; gom câu trùng/gần trùng trước chia. Debug để sửa pipeline; dev chọn cấu hình; test đánh giá độc lập. Nếu test đã được dùng để quyết định sửa, cần tập kiểm tra mới trước khi tuyên bố đánh giá độc lập.

Quy mô benchmark dựa trên số môn, loại câu và công gán nhãn thực tế; các con số 20–30 hoặc 60–80 trong bản cũ chỉ là đề xuất khi phạm vi nhỏ, không còn là tổng số cố định cho toàn bộ môn. Có thể chấm thủ công theo mẫu phân tầng nhưng phải báo rõ mẫu, độ phủ và giới hạn.

## 9. Câu hỏi nghiên cứu và thực nghiệm

### Câu hỏi nghiên cứu

- BM25, dense và hybrid khác nhau thế nào trên học liệu đa môn?
- Lọc theo môn ảnh hưởng thế nào đến chất lượng khi kho có tất cả môn đã học?
- Nhiễu retrieval thay đổi thế nào khi thêm môn và tài liệu?
- Phản hồi đã xác minh giúp sửa loại lỗi nào và thay đổi chất lượng ra sao?
- Nếu thực hiện: chunking theo cấu trúc/ngữ nghĩa hoặc reranker đem lại lợi ích gì so với chi phí tăng thêm?

### Baseline và so sánh

Baseline RAG: fixed-size chunking có overlap + dense retrieval + cùng LLM/prompt/context budget + citation. BM25 và hybrid RRF là các phương pháp so sánh bắt buộc; metadata cần cho tổ chức dữ liệu và phạm vi ngay từ thiết kế, không đợi như một tính năng bổ sung.

| Phép so sánh | Giữ cố định | Thay đổi |
|---|---|---|
| BM25 / dense / hybrid | Corpus, chunking, nhãn, phạm vi; generation nếu đo câu trả lời | Retriever |
| Lọc môn / toàn kho | Corpus đa môn, câu hỏi có phạm vi đã xác định, model, cấu hình | Chiến lược giới hạn nguồn |
| Fixed / cấu trúc hoặc semantic nếu làm | Corpus, retriever, generation, tập đánh giá | Chunking và chỉ mục xây lại tương ứng |
| Có / không reranker nếu làm | Corpus, chunking, retriever, context budget | Bước xếp hạng lại |
| Thêm học liệu | Model và cấu hình | Corpus; đo cả kiến thức mới và câu cũ |
| Cải tiến từ phản hồi | Corpus và tập kiểm tra độc lập | Một thay đổi được mô tả từ phân tích phản hồi |

Khi nhiều biến cùng thay đổi, chỉ kết luận về hiệu quả cả cấu hình; muốn quy nguyên nhân cho một kỹ thuật cần phép so sánh kiểm soát hoặc ablation tương ứng. Không yêu cầu hybrid hay kỹ thuật phức tạp phải thắng baseline.

### Chỉ số

- Retrieval: Recall@5, MRR@10, độ trễ; bổ sung Precision@K/nDCG khi nhãn phù hợp. Định nghĩa rõ relevance theo bằng chứng và quy tắc cho câu nhiều bằng chứng; không gọi tỷ lệ tìm được ít nhất một bằng chứng là recall đầy đủ.
- Câu trả lời: độ đúng, liên quan, bám nguồn, mức hỗ trợ/đầy đủ của citation và xử lý thiếu căn cứ. Lưu rubric, người/cách chấm và mẫu được chấm; chấm bằng LLM nếu có cần được kiểm tra thủ công.
- Đa môn: kết quả từng môn, trung bình theo môn và toàn bộ câu hỏi; tách câu liên môn, mơ hồ và no-answer. Không để môn nhiều câu che chất lượng môn ít câu.
- Hệ thống: thời gian indexing, độ trễ hỏi đáp, token, chi phí khi có đơn giá xác minh, dung lượng chỉ mục và RAM.

QA với bằng chứng chuẩn trên một tập mẫu giúp phân biệt lỗi tìm nguồn và lỗi model sinh. Câu no-answer được đo riêng về khả năng báo thiếu căn cứ, không đưa vào mẫu số retrieval có nguồn chuẩn mà không giải thích.

Mỗi lần chạy lưu cấu hình, model ID, thời điểm, phiên bản corpus/index, phiên bản benchmark, kết quả từng câu và phân tích lỗi. Không cam kết trước mức chính xác khi chưa đo.

## 10. Tổ chức code gọn, mở rộng theo chức năng

Quyết định tổ chức lại: dùng ít file theo nhóm trách nhiệm, không bắt buộc tạo nhiều package/module nhỏ. Cấu trúc không thay phạm vi tất cả môn, yêu cầu SQLite/phiên bản/citation, benchmark hoặc chức năng ở các mục khác. Code nằm trong `code/`; PDF và artifact tiếp tục ở ngoài để không trộn với mã nguồn.

```text
KH DATN/
├── code/
│   ├── ingestion.py      # Hiện có: PyMuPDF, làm sạch, chia đoạn và CLI
│   ├── retrieval.py      # Hiện có: BM25 và CLI; dense/FAISS/RRF bổ sung sau
│   ├── app.py            # Dự kiến: Streamlit
│   ├── rag.py            # Dự kiến: điều phối context, DeepSeek và citation
│   ├── storage.py        # Hiện có: metadata môn/tài liệu/version; run/phản hồi bổ sung sau
│   ├── config.py         # Dự kiến: cấu hình và biến môi trường
│   ├── evaluate.py       # Dự kiến: benchmark, metrics và xuất kết quả
│   ├── tests/            # Kiểm thử luồng đã triển khai
│   ├── requirements.txt  # Phụ thuộc hiện có; chuyển sang uv/pyproject sau
│   ├── README.md
│   └── AGENTS.md
├── datamonhoc/           # PDF gốc hiện tại
├── data/                 # Manifests, processed, benchmark, feedback
├── runtime/              # Dự kiến: SQLite, index snapshots, logs
├── experiments/          # Dự kiến: config, manifest và kết quả từng lần chạy
└── PLAN/PROJECT_PLAN.md  # Kế hoạch chính, không sao chép song song
```

Chỉ tạo file khi thực hiện chức năng. Bảy file chính là định hướng, không phải chỉ tiêu số lượng. Các nhóm trách nhiệm và hợp đồng bên dưới có thể được triển khai bằng hàm/lớp trong các file này. Chỉ tách thêm khi code khó quản lý hoặc kiểm thử.

### Ranh giới trách nhiệm

| File | Trách nhiệm |
|---|---|
| app.py | Hiển thị và thao tác; gọi luồng chung, không sao chép pipeline |
| ingestion.py | Đọc PDF, làm sạch, chia đoạn, giữ vị trí nguồn; không tự công bố chỉ mục hoạt động |
| retrieval.py | Embedding, BM25, dense/FAISS, RRF và quản lý artifact chỉ mục khi triển khai |
| rag.py | Điều phối tìm kiếm, context, LLM, citation; gọi storage cho nghiệp vụ và log |
| storage.py | SQLite và file, danh mục môn, liên kết tài liệu, version/snapshot, phản hồi và giao dịch |
| config.py | Cấu hình và môi trường; không import UI hoặc tự gọi API |
| evaluate.py | Dùng cùng hàm ingestion/retrieval/RAG, không dựng pipeline khác để đo |

Luồng phụ thuộc: UI/CLI/evaluate → hàm xử lý chung → ingestion/retrieval/storage/model adapter. Giữ hàm độc lập với Streamlit để kiểm thử được. Những tên service/module ở các mục khác diễn tả trách nhiệm logic, không yêu cầu mỗi tên là một file.

Hiện ingestion có hai chế độ được chọn thủ công: nguyên trang page-text (ưu tiên văn bản một cột) và slide 2x2. Đã kiểm thử chế độ nguyên trang trên PDF giả lập, chưa xác minh trên giáo trình thật. Chưa có nhận dạng bố cục, OCR, SQLite hoặc snapshot hoạt động. Không coi các file dự kiến như đã được xây dựng.

### Hợp đồng dữ liệu chính

| Thao tác dự kiến | Đầu vào | Đầu ra |
|---|---|---|
| `manage_subject` | Mã, tên, aliases, metadata môn | Môn hợp lệ và thống kê độ phủ |
| `ingest_document` | File, danh sách môn, nguồn | ID tài liệu/phiên bản, trạng thái, lỗi |
| `retrieve` | Câu hỏi, phạm vi, snapshot, phương pháp, top-k | Chunk xếp hạng cùng điểm, môn, tài liệu/phiên bản/trang |
| `answer_question` | Câu hỏi, phạm vi, cấu hình | Câu trả lời, citation, trạng thái, run ID |
| `submit_feedback` | Run ID, loại lỗi, góp ý, bằng chứng sửa | ID phản hồi, trạng thái chờ duyệt |
| `review_feedback` | ID phản hồi, quyết định, lý do | Trạng thái duyệt và thời điểm |

`AnswerResult` phân biệt có câu trả lời, thiếu bằng chứng và lỗi dịch vụ. Khi đổi embedding, số chiều hoặc chunking, xây lại chỉ mục tương ứng; không dùng lẫn vector khác cấu hình.

## 11. Quản lý phát triển và cấu hình

`pyproject.toml` sẽ khai báo dependency và cấu hình công cụ cho thư mục code gọn; không bắt buộc package trong `src/`. `uv.lock` được commit; `.venv` do uv quản lý. Baseline và candidate ghi model, chunking, retrieval, context, prompt version và tham số cần thiết. Tham số được chọn bằng dev, không mặc định là tối ưu.

Commit mã nguồn, cấu hình không chứa bí mật, tài liệu và dữ liệu được phép chia sẻ. Git bỏ qua `.env`, `.venv/`, `runtime/`, cache, dữ liệu riêng và artifact lớn. Với dữ liệu ngoài Git, có manifest/checksum, cách lấy lại hoặc bản sao lưu phù hợp. Sao lưu DB và file theo snapshot nhất quán để phục hồi được.

Sau khi đã khai báo package và cài dependency, dùng:

```powershell
uv sync
uv run ruff check .
uv run ruff format .
uv run pytest
uv run streamlit run app.py
```

API key đọc từ môi trường; `.env.example` chỉ chứa tên biến như `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`. Hai dịch vụ dùng key riêng. Log không ghi khóa hoặc dữ liệu cá nhân không cần thiết. Tài liệu gửi tới API phải phù hợp quyền sử dụng và chính sách dữ liệu đã chọn.

Bản cục bộ có thể có màn hình người dùng/người duyệt mà chưa có tài khoản đầy đủ. Nếu mở cho nhiều người, cần xác thực và kiểm soát quyền ở cả file, retrieval, citation và cache; chọn môn không thay thế kiểm soát quyền.

## 12. Kiểm thử và điều kiện nghiệm thu

- Danh mục có tất cả môn được người dùng xác nhận; hiển thị riêng môn chưa có nguồn, có lỗi và có thể tra cứu.
- Thêm môn và liên kết tài liệu dùng chung không đòi hỏi sửa logic retrieval hoặc tạo mã nguồn theo môn.
- Cùng luồng hỏi đáp chạy từ UI/CLI; đổi BM25/dense/hybrid bằng cấu hình.
- Lọc đúng một môn, nhiều môn và toàn kho; không bỏ sót nguồn do lọc sau top-k; không lặp context do file dùng chung.
- File lỗi, trùng, scan thiếu chữ và thay thế thất bại có trạng thái đúng; bản cũ vẫn dùng được khi cập nhật lỗi.
- BM25/FAISS cùng snapshot, một lượt hỏi dùng nguồn nhất quán, cập nhật đồng thời không công bố bản chưa hoàn chỉnh.
- Xóa hoàn tất thì nguồn không có trong lượt hỏi mới; citation cũ được xử lý rõ khi file không còn.
- Citation mở đúng file/phiên bản/trang và được chấm riêng về mức hỗ trợ nội dung.
- Có kiểm tra câu mơ hồ, câu liên môn, câu ngoài nguồn, API timeout và chỉ mục chưa sẵn sàng.
- Phản hồi chưa duyệt không trở thành kiến thức chuẩn; quyết định duyệt có lý do.
- Có benchmark, bảng kết quả theo môn/toàn bộ, baseline và ứng viên cải tiến với phép đo độc lập; ghi cả suy giảm hoặc kết quả không cải thiện.
- Lưu cấu hình và manifest để tái lập; hướng dẫn cài đặt, cập nhật tài liệu, chạy đánh giá và khôi phục dữ liệu.

Các điều kiện trên là yêu cầu cần kiểm chứng, không phải tuyên bố đã đạt. Độ phủ dữ liệu và đánh giá được báo trên toàn danh mục để phân biệt phạm vi sản phẩm với phần đã thực nghiệm.

## 13. Sản phẩm và đóng góp dự kiến

1. Kho học liệu của tất cả môn đã học, có danh mục, metadata và báo cáo độ phủ thực tế.
2. Ứng dụng quản lý tài liệu và hỏi đáp theo một/nhiều/toàn bộ môn, có nguồn kiểm chứng.
3. Benchmark có đáp án/bằng chứng xác minh và quy trình đánh giá thống nhất.
4. Kết quả so sánh BM25/dense/hybrid và ảnh hưởng của phạm vi môn; thí nghiệm chunking/reranker nếu thực hiện.
5. Luồng cập nhật, phiên bản và góp ý/duyệt; kết quả ít nhất một ứng viên cải tiến từ phản hồi.
6. Mã nguồn, cấu hình, manifest, báo cáo phân tích lỗi, hướng dẫn và kịch bản demo.

Phân biệt đóng góp dự kiến với kết quả đã đạt. Không tuyên bố tạo kỹ thuật mới nếu chỉ tích hợp các phương pháp sẵn có; giá trị có thể nằm ở corpus/benchmark, thiết kế hệ thống và thực nghiệm đa môn có kiểm soát.

## 14. Tổng hợp khảo sát trước đây

Các khảo sát bên dưới là lịch sử lựa chọn miền/dữ liệu, không phải quyết định nhập vào corpus học tập. Không kiểm tra lại trạng thái trực tuyến trong lần tổng hợp này; số liệu hoặc quyền sử dụng phải xác minh từ bản phát hành thực tế trước khi dùng.

| Nguồn từng khảo sát | Nội dung đã ghi nhận | Quyết định hiện tại |
|---|---|---|
| ALQAC 2025 | Miền pháp luật; bản khảo sát chỉ xem được danh sách file, nội dung bị giới hạn truy cập, chưa đọc license hay tải dữ liệu | Không thuộc corpus chính; chỉ tham khảo thiết kế bằng chứng và retrieval |
| EduCoQA | QA tư vấn giáo dục; bản khảo sát dẫn số liệu 511 records/262 contexts từ bảng benchmark | Không thay học liệu môn học; cần kiểm đếm/schema/license nếu dùng phụ trợ |
| CSConDa | Hỗ trợ khách hàng; bản khảo sát dẫn subset khoảng 1.000 records/contexts | Ngoài miền, không dùng mặc định |
| VlogQA | QA trên transcript vlog; khảo sát ghi 10.076 QA/1.230 transcript, điều kiện research-only/gated | Ngoài miền; không tự tải hoặc phân phối lại |
| ViRe4MRC | QA từ review; khảo sát ghi 6.603 QA/2.174 review | Ngoài miền, context ngắn không thay corpus giáo trình |
| ViHealthQA | QA sức khỏe; khảo sát ghi 10.015 cặp QA, research-only và có lưu ý dữ liệu cá nhân | Ngoài miền, không dùng mặc định |

Các cặp query–context không mặc nhiên có corpus tài liệu dài hoặc nhãn generation phù hợp. Nếu chuyển dataset đọc hiểu thành retrieval phải khử trùng corpus, giữ ánh xạ, kiểm tra split và ghi rõ phép chuyển đổi. License code không thay thế quyền dùng dữ liệu bên thứ ba.

Nguồn đã được các bản khảo sát ghi lại:

- ALQAC: https://huggingface.co/datasets/nguyenlab/ALQAC/tree/main/ALQAC_2025 và https://sites.google.com/view/alqac-2025/home
- ViRE/EduCoQA/CSConDa: https://github.com/longstnguyen/ViRE và https://aclanthology.org/2026.findings-eacl.110.pdf
- VlogQA: https://github.com/sonlam1102/vlogqa
- ViRe4MRC: https://aclanthology.org/2023.paclic-1.3/
- ViHealthQA: https://huggingface.co/datasets/tarudesu/ViHealthQA

Ý tưởng ban đầu nhắc tài liệu học RAG của Nir Diamant làm nguồn nhập môn; không coi đó là kết quả thực nghiệm hoặc bằng chứng rằng kỹ thuật nào chắc chắn tốt hơn. Giữ Simple RAG làm baseline và chỉ mở rộng khi có lý do đo được.

## 15. Trạng thái và thông tin còn thiếu — lịch sử 16/10/2026

Các đoạn bên dưới được giữ để truy vết kế hoạch ban đầu, **không mô tả hiện trạng ứng dụng tháng 11**. Xem code/README.md cho kết quả đã có; mục 17 cho công việc tiếp theo.

Đã có định hướng, lựa chọn công nghệ và prototype trích xuất/chia đoạn/BM25. Đã có 11 PDF Toán Rời Rạc, không phải corpus hoàn chỉnh cho tất cả môn. Chưa có ứng dụng hỏi đáp hoàn chỉnh, benchmark hoặc kết quả chất lượng được xác minh. Chưa xác nhận máy, môi trường, API key, ngân sách và model khả dụng.

Đã kiểm kê bộ PDF Toán Rời Rạc; chưa có danh sách đầy đủ tất cả môn và học liệu tương ứng, nên chưa chốt được tổng số môn, dung lượng corpus, mức phủ kiến thức hoặc số mẫu đánh giá cần thiết. Bản ý tưởng gốc ghi đã trao đổi định hướng SOICT với giảng viên; chưa có bằng chứng xác nhận phạm vi mới gồm tất cả môn đã học đã được duyệt.

Thông tin cần bổ sung vào thiết kế: danh mục môn đã học, tài liệu và quyền sử dụng theo môn, định dạng khó xử lý, tài nguyên máy/ngân sách API, yêu cầu người dùng và tiêu chí nghiệm thu của giảng viên. Đây là các đầu vào còn thiếu, không phải lịch thực hiện.

## 16. Tài liệu nguồn được hợp nhất

- `RAG_DATASET_PLAN.md`: định hướng, phạm vi, stack, dữ liệu và đánh giá.
- `RAG_IMPLEMENTATION_ROADMAP.md`: các yêu cầu kỹ thuật, cập nhật, phản hồi và nghiệm thu; loại toàn bộ lịch và mốc thời gian khi hợp nhất.
- `RAG_PROJECT_SUMMARY.md`: mục tiêu, luồng hoạt động và trạng thái chuẩn bị.
- `RAG_PROJECT_STRUCTURE.md`: kiến trúc, cây thư mục, hợp đồng dữ liệu và bộ công cụ.
- `ALQAC_2025_SURVEY.md`, `VIETNAMESE_NONLEGAL_DATASET_SURVEY.md`: lịch sử khảo sát và giới hạn dữ liệu.
- `C:\Users\ADMIN\Downloads\soict_rag_project_idea.md`: bối cảnh ban đầu, câu hỏi nghiên cứu và nguyên tắc giữ baseline; đã đọc trong lần tổng hợp này.

Quyết định phạm vi mới của người dùng được ưu tiên hơn các giới hạn số môn và lịch trong tài liệu cũ. File này đủ để đọc độc lập; các file nguồn lịch sử đã gom trong backups/before_cleanup_20261016.zip; xem code/README.md cho hiện trạng code và dữ liệu.

## 17. Kế hoạch nâng cấp RAG có kiểm chứng — 25/11/2026

### 17.1. Mục tiêu và phạm vi

Phát triển hệ thống hỏi đáp học liệu đa môn với **truy xuất bổ sung có giới hạn và kiểm chứng bằng chứng**. Hệ thống cần tìm đủ nguồn cho từng ý của câu hỏi, kiểm tra các nhận định trong câu trả lời, thử tìm bổ sung khi thiếu và thông báo đúng phần chưa đủ căn cứ. Hội thoại nhiều lượt là phần hoàn thiện trải nghiệm sau khi luồng một câu hỏi được đo và kiểm tra.

Tên đề tài đề xuất: **Nghiên cứu và xây dựng hệ thống hỏi đáp học liệu đa môn sử dụng RAG với truy xuất bổ sung và kiểm chứng bằng chứng.** Đây là hướng đề xuất để trao đổi với giảng viên, chưa phải tên đã được giảng viên phê duyệt.

Năm bước đã có bản triển khai và thực nghiệm. Bản chat hiện chọn cấu hình tìm kiếm tự động theo mục 17.11. Mục 17.10 ghi lại các lần so sánh trước khi chọn mặc định.

### 17.2. Nền tảng được kế thừa

Theo hồ sơ công bố 16/11/2026: ứng dụng đã có quản lý học liệu, đọc PDF native/OCR cục bộ, BM25/dense/hybrid RRF, câu trả lời AI có nguồn, snapshot và bộ đánh giá. Kho hoạt động có 145 PDF, 5.969 đoạn, 17 môn có nội dung tra cứu. Đây là mốc hồ sơ được kế thừa, không phải số đo vận hành mới ngày 25/11.

Reranker đã có bản thử nghiệm; chưa mặc định coi có hiệu quả trên kho mới. Lịch sử hội thoại đang được hiển thị nhưng chưa được dùng đầy đủ để hiểu câu hỏi tiếp nối. Kiểm tra mã citation chưa chứng minh từng nhận định được nguồn hỗ trợ. Luồng hỏi đáp chính vẫn tìm một lần rồi sinh câu trả lời; chưa có vòng tìm bổ sung dựa trên phần bằng chứng còn thiếu.

### 17.3. Tài liệu tham khảo và phần sẽ áp dụng

Nguồn: Nir Diamant, *RAG Made Simple: The Complete Visual Guide to Retrieval-Augmented Generation*, bản PDF 319 trang trên máy. Đường dẫn gốc: `C:\Users\ADMIN\Downloads\RAG Made Simple The Complete Visual Guide to Retrieval-Augmented Generation (Nir Diamant)_bibis.ir.pdf`. Các số trang dưới đây là **trang PDF**, không suy ra từ bản in khác. Kho ví dụ của tác giả: https://github.com/NirDiamant/RAG_Techniques.

| Chương / trang PDF | Ý tưởng trong sách | Quyết định áp dụng |
|---|---|---|
| 22 / 278–296 — RAG Evaluation | Đo tìm kiếm, độ bám nguồn, mức trả lời đúng câu hỏi, độ đầy đủ, thời gian và chi phí | Làm bộ chẩn đoán trước; đo trước/sau từng thay đổi |
| 8 / 110–120 — Context Enrichment Window | Tìm bằng đoạn nhỏ, đọc thêm đoạn lân cận | Thử mở rộng trong cùng vùng nội dung; giữ ánh xạ nguồn, bỏ chữ chồng lặp và giới hạn token |
| 13 / 174–186 — Reranking | Xếp lại ứng viên trước khi sinh câu trả lời | Đánh giá tiếp bản thử nghiệm hiện có; không mặc định bật hoặc thay model |
| 5 / 72–85 — Query Transformations | Viết lại, tìm kiến thức nền, tách truy vấn nhiều ý | Ưu tiên viết lại và tách phần cần tìm; giữ nguyên ý định và phạm vi môn |
| 3 / 43–56 — Reliable RAG | Lọc bằng chứng, kiểm tra bám nguồn, chỉ ra đoạn hỗ trợ | Tách kiểm tra trước sinh và đối chiếu nhận định sau sinh |
| 20 / 255–265 — Corrective RAG | Đánh giá kết quả tìm rồi chọn cách xử lý tiếp | Điều chỉnh thành tìm bổ sung trong kho đã chọn; tối đa hai vòng bổ sung ban đầu |
| 7 / 99–109 — Contextual Chunk Headers | Bổ sung tên tài liệu/mục vào nội dung dùng tìm kiếm | Chỉ thử khi lỗi đến từ đoạn mất ngữ cảnh; thay embedding đầu vào cần chỉ mục thử nghiệm riêng |
| 9 / 121–133 — Semantic Chunking | Chia theo thay đổi ý nghĩa | Chỉ thử nếu dữ liệu cho thấy chia đoạn là điểm nghẽn; ưu tiên ranh giới cấu trúc rõ của slide |
| 16 / 211–221 — Multi-Modal RAG with Captioning | Mô tả hình để tìm kiếm bằng chữ | Nhánh sau; mô tả ảnh phải truy vết và kiểm tra, không tự coi là nội dung đúng |
| 18 / 233–244 — Adaptive Retrieval | Chọn cách tìm theo loại câu hỏi | Chưa xây router phức tạp; ban đầu chỉ xét câu đơn giản, nhiều ý và phụ thuộc lịch sử |

Các khuyến nghị và ví dụ trong sách là cơ sở thiết kế, không phải bằng chứng rằng cấu hình đó sẽ thắng trên học liệu của dự án. Không sao chép ngưỡng 0,3/0,7 của chương 20 thành xác suất đúng. Một đoạn có điểm cao chưa chứng minh đủ nguồn cho câu nhiều ý. Phần hội thoại cần thiết kế quản lý lịch sử riêng, không coi chương 5 đã cung cấp toàn bộ giải pháp.

### 17.4. Luồng xử lý đề xuất

1. Nhận câu hỏi, môn đã chọn và lịch sử liên quan (khi tính năng hội thoại được triển khai).
2. Làm rõ câu hỏi; xác định các ý bắt buộc cần trả lời. Không thêm yêu cầu mà người dùng không hỏi.
3. Truy xuất bằng phương pháp đã chọn; thử nghiệm rerank riêng; mở rộng ngữ cảnh nếu phù hợp.
4. Kiểm tra bằng chứng cho từng ý. Nếu thiếu, viết truy vấn bổ sung cho phần thiếu và tìm trong cùng phạm vi/snapshot.
5. Giới hạn ban đầu: tối đa hai vòng tìm bổ sung; dừng sớm nếu đủ nguồn, không có nguồn mới, hết ngân sách hoặc gặp lỗi dịch vụ. Giới hạn số truy vấn con/token/chi phí cụ thể phải chốt trước khi chạy thực nghiệm có API.
6. Sinh câu trả lời từ nguồn hợp lệ; nêu rõ phần chưa có căn cứ nếu chỉ trả lời được một phần.
7. Tách nhận định và đối chiếu với nguồn được dẫn: được hỗ trợ / mâu thuẫn / chưa đủ bằng chứng. Kiểm tra đoạn trích thực sự tồn tại trong nguồn bằng code.
8. Cho phép tối đa một lần sửa bản trả lời ban đầu; kiểm tra lại. Nếu vẫn không đạt thì loại phần chưa có căn cứ hoặc từ chối, không lặp vô hạn.
9. Ghi lại các truy vấn, ID bằng chứng, quyết định mỗi vòng, lý do dừng, token và độ trễ. Lỗi API/JSON phải phân biệt với thiếu bằng chứng.

Ví dụ minh họa, không phải kết quả đã chạy: câu hỏi so sánh Presto và MapReduce về thực thi và lưu kết quả trung gian cần đủ nguồn cho bốn ô (hai hệ thống × hai khía cạnh). Nếu thiếu thông tin về kết quả trung gian của MapReduce thì tìm bổ sung đúng ô đó; không để nguồn Presto lấn hết ngữ cảnh.

### 17.5. Thứ tự thực hiện và điều kiện chuyển bước

| Bước | Công việc | Đầu ra cần có | Điều kiện để tiếp tục |
|---|---|---|---|
| 1. Đo bản hiện tại | Chọn khoảng 30 câu chẩn đoán, đối chiếu đáp án và nguồn; cố định cấu hình/snapshot | Bộ câu hỏi có nhãn, kết quả baseline và phân loại lỗi | Mỗi câu có phạm vi, khả năng trả lời và nguồn chuẩn; biết lỗi nằm ở đầu vào, tìm thiếu, xếp hạng, hiểu câu hỏi hay sinh câu trả lời |
| 2. Lấy đủ ngữ cảnh | Thử mở rộng đoạn liền kề và đánh giá reranker hiện có thành hai thay đổi riêng | So sánh baseline / thêm ngữ cảnh / rerank; log nguồn và token | Giữ được phiên bản/trang/vùng, không lấy phần chưa duyệt, không làm mất phủ định hoặc điều kiện; chọn cấu hình bằng tập phát triển |
| 3. Tìm bổ sung | Tách các ý bắt buộc, đánh giá đủ nguồn, viết truy vấn cho ý thiếu, dừng có giới hạn | Luồng có tối đa hai vòng bổ sung; có lý do tiếp tục/dừng | Đo tỷ lệ cứu được câu thiếu nguồn, lỗi mới, số vòng, token và thời gian; dừng đúng khi không có tiến triển |
| 4. Kiểm chứng câu trả lời | Đối chiếu từng nhận định với nguồn, sửa một lần hoặc loại phần chưa đạt | Bản trả lời kèm ánh xạ nhận định–bằng chứng và log kiểm tra | Giảm nhận định thiếu nguồn mà không tăng từ chối nhầm quá mức; đối chiếu bộ kiểm tra với người chấm |
| 5. Hội thoại nhiều lượt | Viết lại câu hỏi bằng lịch sử liên quan, nhận biết chuyển chủ đề và phạm vi môn | Chuỗi hội thoại có nguồn cho từng lượt | Hiểu đại từ/câu tiếp nối; không lẫn cuộc trò chuyện, không lấy câu trả lời cũ làm nguồn chuẩn |

Trình tự trên là kế hoạch phát triển; không mặc định mọi biến thể sẽ được giữ. Nếu không cải thiện hoặc chi phí không hợp lý, giữ baseline và báo kết quả. Câu đã dùng chẩn đoán/chỉnh cấu hình không được gọi là tập kiểm tra độc lập.

### 17.6. Thiết kế thực nghiệm

**Bộ chẩn đoán khởi đầu đã chốt 30 câu trên 5 môn.** Bộ gồm 18 câu debug/dev được rà lại nguồn và 12 câu KTLT/Presto dựa trên hồ sơ tài liệu đã duyệt. Có 25 câu có đáp án với 28 nhóm bằng chứng, cùng 5 câu thiếu dữ kiện. Tập này dùng chẩn đoán và so sánh trong quá trình phát triển. Hội thoại sẽ đánh giá bằng bộ chuỗi riêng ở bước 5. [Bộ câu hỏi chẩn đoán](../data/benchmark/rag_next_diagnostic.json).

**Bộ đánh giá mở rộng dự kiến: 100–150 câu đã đối chiếu**, nếu đủ công gán nhãn, trải trên các môn/loại tài liệu đại diện. Đây là quy mô dự kiến, không bảo đảm ý nghĩa thống kê hoặc đại diện toàn bộ 17 môn. Tách debug/dev/test; gom câu gần trùng và toàn bộ chuỗi hội thoại vào cùng split; không dùng đáp án chuẩn để truy xuất hay sinh câu trả lời.

Các cấu hình so sánh:

- A: baseline hiện tại được cố định.
- B: A + mở rộng ngữ cảnh.
- C: A + reranker hiện có (thử riêng, không gộp với B khi xác định tác động).
- D: cấu hình được chọn trên dev + tìm bổ sung có giới hạn.
- E: D + kiểm tra nhận định và sửa có giới hạn.
- F: cấu hình được chọn + lịch sử hội thoại, đánh giá trên bộ chuỗi riêng.

Giữ cùng corpus/snapshot, mô hình sinh, câu hỏi và ngân sách context khi so tác động; báo riêng mọi thay đổi ngân sách. Log toàn bộ chi phí của bước viết lại, kiểm tra, tìm bổ sung và sửa câu trả lời. Chạy lặp có kiểm soát cho so sánh chính khi ngân sách cho phép; báo biến động và số mẫu thực tế. Không dùng điểm benchmark cũ làm kết quả của kho/cấu hình mới.

| Chỉ số | Cách hiểu và cách dùng |
|---|---|
| Recall@K theo nhóm bằng chứng và tỷ lệ đủ mọi nhóm bắt buộc | Có tìm được các phần cần thiết, đặc biệt đủ cả hai vế của câu so sánh không? |
| MRR và độ liên quan của ứng viên | Đoạn hữu ích có xuất hiện sớm không? Nhãn relevance phải được đối chiếu |
| Nhận định được nguồn hỗ trợ | Số nhận định có căn cứ / tổng nhận định thực chất trong câu trả lời; đối chiếu thêm đúng nguồn được dẫn |
| Đúng và đầy đủ | So với đáp án/ý chuẩn; không thưởng cho câu trả lời ngắn nhưng bỏ hầu hết yêu cầu |
| Từ chối đúng / từ chối nhầm | Báo riêng trên câu có thể và không thể trả lời; không coi từ chối mọi câu là đạt |
| Hiệu quả tìm bổ sung | Số câu được cứu, câu bị làm xấu đi và số vòng cần dùng so với cùng câu ở baseline |
| Độ trễ và chi phí | Thời gian tổng/thành phần, p50/p95 khi số mẫu phù hợp, token, số lần gọi; giá API phải ghi thời điểm nếu quy ra tiền |

Bộ kiểm tra trực tuyến chỉ được dùng câu hỏi, bằng chứng và câu trả lời. Bộ đánh giá ngoại tuyến có thể dùng đáp án chuẩn. Không chuyển nguyên judge hiện tại có reference_answer vào luồng hỏi thật. LLM-as-judge cũng có thể sai; cần người chấm một tập mẫu độc lập và ghi mức bất đồng. Không coi tính nhất quán giữa nhiều lần AI trả lời là chứng minh đúng nguồn.

### 17.7. Điểm tích hợp trong code

| Module | Công việc dự kiến |
|---|---|
| `retrieval.py` | Lấy đoạn liền kề theo nguồn/vùng/vị trí; gộp và khử trùng các lượt tìm; dùng lại BM25/dense/hybrid và rerank |
| `rag.py` | Viết lại/tách truy vấn, kiểm tra đủ bằng chứng, vòng tìm bổ sung, đối chiếu nhận định và giới hạn sửa |
| `evaluate.py` | Bổ sung chấm theo nhóm bằng chứng, nhận định, độ đầy đủ, từ chối và so sánh biến thể |
| `app.py` | Truyền lịch sử khi triển khai bước 5; hiển thị phần thiếu và nguồn rõ; giữ giao diện hiện có |
| `storage.py` / `config.py` | Lưu vết các bước và cấu hình giới hạn; giữ nhất quán snapshot và tổng usage |
| `ingestion.py` | Chỉ chỉnh nếu cần metadata vị trí bổ sung; thử chunking/header trong nhánh riêng khi có lỗi chứng minh nhu cầu |

### 17.8. Phần để sau và giới hạn

OCR tự duyệt, tự nhận bố cục, mô tả sơ đồ tự động và hỗ trợ Office là nhánh đầu vào riêng. Tiếp tục ghi nhận khoảng trống, không dùng kiểm tra bám nguồn để che lỗi nguồn: câu trả lời bám sát OCR hoặc mô tả ảnh sai vẫn có thể sai. Không nạp câu trả lời AI hay lượt thích trực tiếp thành kiến thức chuẩn.

Chưa mở rộng đồng thời GraphRAG, multi-agent, fine-tuning, tìm kiếm web mặc định hoặc thay toàn bộ giao diện. Chỉ bổ sung khi phân tích lỗi chứng minh cần và có phép đo riêng. Chương 19 Explainable Retrieval giúp giải thích lý do chọn đoạn, không thay kiểm chứng nhận định.

Đầu ra mong đợi: ứng dụng nâng cấp có kiểm tra và tìm bổ sung; bộ câu hỏi/nguồn chuẩn; kết quả so sánh và phân tích đánh đổi; kịch bản demo câu đơn giản, câu thiếu một phần bằng chứng, câu phải từ chối và hội thoại tiếp nối. Không tuyên bố thuật toán mới chỉ từ việc tích hợp kỹ thuật trong sách.

### 17.9. Kết quả bước 1 — 25/11/2026

Chạy Hybrid + OpenAI trên snapshot `6916b5ee0f4f455e80e66145eae6f421`, lấy 5 đoạn mỗi câu với ngân sách 4.000 token ngữ cảnh và tắt reranker. Giữ được đủ nhóm nguồn đã gán nhãn cho **23/25 câu có đáp án**. AI chấm **21/25 câu có đáp án là có căn cứ** và **5/5 câu thiếu dữ kiện được từ chối phù hợp**. Thời gian trả lời trung vị khoảng 2,58 giây, chưa gồm thời gian chấm. Model sinh và model chấm cùng cấu hình `gpt-4o-mini`. Đây là một lần chạy trên tập chẩn đoán. [Kết quả và câu trả lời](../experiments/20261125_rag_next_baseline.json).

- **K01:** Đoạn mã đọc tên ở trang 33 đã có trong kho. Kết quả trả về các đoạn ở trang khác, nên bot từ chối nhầm.
- **B01:** Bước tìm bỏ sót trang 26 ghi Presto không phải cơ sở dữ liệu. Bot còn suy diễn từ sơ đồ kết nối và trả lời ngược lại. Câu này dùng để kiểm cả bước tìm nguồn và bước kiểm chứng.
- **C03/C04:** Khi đối chiếu, có ý AI chấm cho là thiếu nhưng thực tế xuất hiện trong câu trả lời hoặc nguồn. Giữ nguyên điểm chấm tự động và lưu nhận xét đối chiếu riêng.

### 17.10. Triển khai và đánh giá bản nâng cấp

Các biến thể thực nghiệm giữ phạm vi môn và snapshot trong cả lượt hỏi. Luồng tìm bổ sung dùng tối đa hai vòng và giữ các nguồn ban đầu trong ngân sách ngữ cảnh. Lần tìm thứ hai có thể chuyển sang từ khóa nếu lần trước không có đoạn mới. Biến thể kiểm chứng chọn mã đoạn để chương trình lấy nguyên văn. Bản nháp bị bác có thể sửa một lần.

| Cấu hình trên 30 câu chẩn đoán | Đủ nguồn / 25 | Có căn cứ / 25 | Từ chối đúng / 5 | Trung vị |
|---|---:|---:|---:|---:|
| Bản gốc A | 23 | 21 | 5 | 2,58 giây |
| B · Thêm đoạn trong cùng vùng | 23 | 21 | 5 | 2,63 giây |
| C · Rerank top 10 | 23 | 22 | 5 | 3,90 giây |
| D · Tìm bổ sung, giữ nguồn cũ | 24 | 24 | 5 | 5,95 giây |
| E · D + kiểm chứng nhận định | 24 | 21 | 5 | 7,41 giây |

Điểm có căn cứ chỉ tính câu đã trả lời và được AI chấm có căn cứ. Ví dụ bộ chấm từng gán nhãn có căn cứ cho lời từ chối ở K06. Phép tổng hợp đã sửa và giữ nhãn gốc để đối chiếu. Lần đo cặp dùng Hybrid, cùng snapshot, model sinh và model chấm `gpt-4o-mini`. Các kết quả là một lượt sinh mỗi cấu hình.

Trên bộ kiểm tra lịch sử tách riêng gồm 31 câu có đáp án và một câu thiếu dữ kiện, bản gốc đạt **22/31** câu có căn cứ và bản kiểm chứng đạt **23/31**. Cả hai lấy đủ nguồn cho 23/31 câu và từ chối câu thiếu dữ kiện. Trung vị lần đo lần lượt **2,77 giây** và **7,72 giây**. Trên bộ 8 lượt hội thoại, phép so sánh có lịch sử tăng từ **5/8 lên 6/8** câu có căn cứ. Lần kiểm tra lại bản cuối có lịch sử cũng đạt **6/8**, gồm câu nhận ra hai vòng lặp và trình bày dưới dạng bảng.

**Đối chiếu nguồn.** Tìm theo số trang đã cứu câu C++ K01. Bản kiểm chứng vẫn có thể chấp nhận sai B01 vì các đoạn sơ đồ chỉ nói về kết nối và trang 26 chứa định nghĩa chưa được tìm thấy. K06 cho thấy bộ kiểm chứng cũng có thể bác câu khi bằng chứng đã có. Đoạn liền kề và rerank tiếp tục có sẵn cho thực nghiệm.

Các lần chạy đầy đủ đo cấu hình giữ nguồn ban đầu trước chỉnh sửa cuối ở nhánh tìm từ khóa và cách làm rõ hội thoại. Chỉnh sửa cuối được thử riêng trên các câu trọng điểm và bộ hội thoại, lưu chung với kết quả để phân biệt hai phạm vi đo. Tập mở rộng 100–150 câu vẫn là phần có điều kiện theo công gán nhãn.

[Bộ hội thoại](../data/benchmark/rag_next_dialogue.json) · [Kết quả đầy đủ và lượt thử sau chỉnh sửa](../experiments/20261125_rag_next_final.json) · [Thử nghiệm lấy đoạn, rerank và kiểm chứng ban đầu](../experiments/20261125_rag_next_upgrade.json).

### 17.11. Cấu hình tự động trong giao diện

Người dùng chọn môn nếu cần thu hẹp phạm vi và nhập câu hỏi. Khi AI bật, ứng dụng chọn Hybrid nếu có FAISS và khóa embedding, đọc câu hỏi trước trong cùng phạm vi và tự tìm bổ sung khi cần. Nếu thiếu FAISS hoặc khóa embedding, tìm bằng từ khóa. Khi AI tắt hoặc thiếu khóa sinh, chỉ tìm từ khóa và hiển thị đoạn liên quan.

Chốt mặc định ngày 29/11 sau khi đối chiếu lần chạy đã lưu ngày 25/11. Trên bộ kiểm tra 32 câu, Hybrid có tìm bổ sung đạt **23/31 câu có đáp án được AI chấm có căn cứ**, ngang phép đo có kiểm chứng từng ý và cao hơn bản tìm một lần **1 câu**. Thời gian trung vị lần lượt là **6,11 giây**, **7,72 giây** và **2,77 giây**. Cả ba từ chối câu thiếu dữ kiện.

Trên bộ chẩn đoán, lần đo lại của cấu hình mặc định đưa đủ nhóm nguồn vào ngữ cảnh cho **24/25 câu** và đạt **21/25 câu có căn cứ**, so với **24/25 câu có căn cứ** ở lần đo tìm bổ sung trước đó. Câu C++ lấy đúng đoạn trang 33. Câu Presto vẫn phân loại sai do bỏ sót trang 26. Các phép đo dùng một lần sinh mỗi câu và AI chấm, nên chênh lệch nhỏ cần được hiểu cùng biến động giữa các lần chạy. [Kết quả đo lại cấu hình tự động](../experiments/20261125_rag_auto_selection.json).


## 18. Sản phẩm hỗ trợ học tập EduRAG — 05/12/2026

Lõi RAG (Policy C) được mở rộng thành vòng học khép kín, gồm Thư viện, Luyện tập, Ôn tập, Tiến độ và Ghi chú, trên nhánh `product/p0-foundation`. P0–P10 đã đóng (06/12): **Software Verification PASS · Live AI Validation PENDING (D1) · Human Quality Validation PENDING (D2) · USER_PILOT_PENDING**. Nội dung sinh chạy offline và có nhãn; holdout offline 57/110 câu, citation 57/57. Sinh bằng AI, người duyệt và nâng cấp DB chính chờ chủ dự án. Báo cáo cuối: [BAO_CAO_TONG_HOP_FINAL.md](../product/BAO_CAO_TONG_HOP_FINAL.md).

Chi tiết: [Báo cáo hoàn thành](../product/PRODUCT_COMPLETION_REPORT.md) · [Chất lượng](../product/PRODUCT_QUALITY_REPORT.md) · [Hướng dẫn sử dụng và migration](../product/PRODUCT_USER_GUIDE.md).
