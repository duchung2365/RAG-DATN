# Hướng dẫn sử dụng EduRAG (bản cục bộ)

## 1. Chạy ứng dụng

```powershell
cd code
$env:EDURAG_LIVE_GENERATION="1"   # bật sinh bằng AI (đã được duyệt ngân sách); bỏ dòng này để chạy offline
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

App dùng DB chính `runtime/app.sqlite3` (đã lên v4 ngày 07/12). Muốn chạy trên bản sao thì đặt `$env:RAG_DATABASE`. Nếu DB còn ở v3, các trang học tập sẽ hiện hướng dẫn nâng cấp.

## 2. Vòng học

| Bước | Trang | Thao tác |
|---|---|---|
| Chọn học liệu | **Thư viện** | Lọc theo môn và tìm tên tài liệu → *Mở tài liệu*. Đọc từng trang, mỗi trang có ảnh và chữ trích. Có *Mở PDF* đúng trang, *Hỏi AI về trang này*, tab *Tìm trong tài liệu*. |
| Hiểu bài | **Tra cứu** | Hỏi đáp như trước. Chế độ *Chuẩn* là Policy C, *Tiết kiệm (thử nghiệm)* là W12. Dưới mỗi câu trả lời có *Tạo câu luyện tập từ câu trả lời này* và *Lưu vào ghi chú*. Hội thoại được lưu lại. |
| Luyện tập | **Luyện tập** | *Tạo đề mới* (môn → tài liệu → khoảng trang → số câu) hoặc *Làm bài* với đề đã có. Đáp án chỉ hiện sau khi *Nộp bài*. Câu bỏ trống tính sai. |
| Chấm, giải thích | Kết quả bài làm | Mỗi câu có đáp án đúng, giải thích, câu trích nguyên văn, *Mở trang nguồn*, *Hỏi AI về câu này*. |
| Ôn lại | **Ôn tập** | *Phiên ôn* gồm câu sai và thẻ ghi nhớ đến hạn (Leitner 1/2/4/8/16 ngày). *Sổ câu sai* liệt kê câu đã sai kèm số lần sai. Nguồn đã rút sẽ được gắn nhãn và không đưa vào lượt ôn. |
| Theo dõi | **Tiến độ** | Tỉ lệ đúng và độ phủ trang theo tài liệu và khoảng trang, chỉ tính từ bài đã nộp. Lượt ôn thẻ thống kê riêng, không cộng vào quiz. Tab *Chi phí AI* hiện token theo ngày (không quy ra tiền). |
| Luyện lại | **Tiến độ** → *Phần cần luyện lại* | Khoảng trang đúng dưới 70% có nút *Luyện lại phần này*: tạo đề 5 câu đúng khoảng trang đó (báo nếu không đủ câu). |
| Bổ trợ | Thư viện → *Tóm tắt*, *Thẻ ghi nhớ*; **Ghi chú** | Tóm tắt theo khoảng trang có trích trang. Thẻ ghi nhớ mới tự vào hàng đợi ôn. Ghi chú tìm kiếm được. |

**Nhãn nguồn sinh.** Khi bật AI, đề/tóm tắt/thẻ gắn nhãn "AI (gpt-4o-mini) · kiểm tra tự động, chưa có người duyệt"; mỗi đề mất khoảng 30–60 giây. Khi AI lỗi hoặc chạm trần ngân sách thì tự rơi về offline với nhãn "Offline – không dùng AI…". Chất lượng câu hỏi offline có hạn (xem PRODUCT_QUALITY_REPORT.md). Muốn sinh bằng AI, chủ dự án phải cấp quyền gửi học liệu tới provider (OD1): đặt `product_live_generation_permitted: true` và trần `product` > 0 trong `PRODUCT_BUDGET.json`, đặt `EDURAG_LIVE_GENERATION=1`, và có API key.

## 3. Nâng cấp DB chính lên v4 (chủ dự án tự chạy)

Migration chỉ cộng thêm bảng, không sửa dữ liệu cũ. **Đã chạy trên DB chính ngày 07/12** (backup `runtime\backups\app_before_v4_20261207T080747Z.sqlite3`); phần dưới giữ để tham khảo/hoàn tác.

```powershell
cd code
# 0) Đóng mọi ứng dụng đang mở DB chính. Kiểm tra không còn tiến trình Streamlit:
#    Get-CimInstance Win32_Process | ? CommandLine -match 'streamlit'
#    Nếu DB vẫn bị phiên khác giữ, lệnh migrate từ chối và không tạo backup.
# 1) Tập dượt trên bản sao:
.\.venv\Scripts\python.exe -m edu.db copy --source ..\runtime\app.sqlite3 --dest ..\runtime\trial\app.sqlite3
.\.venv\Scripts\python.exe -m edu.db migrate --db ..\runtime\trial\app.sqlite3
# 2) Khi bản sao chạy tốt, nâng cấp DB chính (tự tạo backup trong runtime\backups trước khi đổi):
.\.venv\Scripts\python.exe -m edu.db migrate --db ..\runtime\app.sqlite3
```

Migration giữ khoá EXCLUSIVE từ lúc chép backup đến lúc COMMIT, lỗi giữa chừng thì ROLLBACK. Lệnh in ra đường dẫn file backup và kết quả kiểm tra: số bản ghi 12 bảng cũ không đổi, snapshot đang dùng giữ nguyên, `foreign_key_check` và `integrity_check` đều ok. Chạy lại lần hai sẽ trả `already_v4`.

Hoàn tác:
```powershell
.\.venv\Scripts\python.exe -c "from edu.db import restore_from; restore_from(r'<file backup>', r'..\runtime\app.sqlite3')"
```

## 4. Kiểm thử

```powershell
cd code
.\.venv\Scripts\python.exe -B -m pytest -q          # không gọi mạng, không tốn phí
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -B -m edu.quality --out ..\product\quality --db <bản sao DB v4>   # mutation + lô đánh giá
# --set dev|holdout chọn lô; --live chỉ khi đã có D1 (gửi học liệu + ngân sách)
```
