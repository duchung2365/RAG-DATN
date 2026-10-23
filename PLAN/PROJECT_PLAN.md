# KẾ HOẠCH TỔNG HỢP — HỆ THỐNG RAG CHO TẤT CẢ CÁC MÔN ĐÃ HỌC

Cập nhật: 16/10/2026.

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

## 15. Trạng thái và thông tin còn thiếu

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

