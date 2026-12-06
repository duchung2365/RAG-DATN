# Kịch bản demo (khoảng 8 phút, offline, không tốn phí)

Chuẩn bị:
1. Chạy app trên bản sao v4 (xem PRODUCT_USER_GUIDE §1).
2. Nếu muốn có dữ liệu sẵn, chạy trước `python -m edu.quality --out <thư mục tạm> --db <bản sao>` trên **một bản sao khác**.
3. Ảnh dự phòng khi máy lỗi: `product/screenshots/`.

| # | Thời gian | Màn hình | Làm gì | Nói gì |
|---|---|---|---|---|
| 1 | 0:00 | Tra cứu | Hỏi "Khóa chính và khóa ngoại khác nhau thế nào?" | Lõi RAG đã nghiên cứu (Policy C), câu trả lời có trích nguồn. Hội thoại được lưu lại. |
| 2 | 1:00 | Tra cứu | Bấm *Tạo câu luyện tập từ câu trả lời này* | Đề được sinh từ chính các đoạn nguồn của câu trả lời, không truy xuất lại. Nhãn ghi rõ "Offline – không dùng AI". |
| 3 | 2:00 | Thư viện | Mở một tài liệu, sang trang, *Mở PDF* | Điều hướng tới đúng trang của đúng phiên bản tài liệu. |
| 4 | 3:00 | Thư viện → Tóm tắt | Tóm tắt trang 1–10, bấm lần hai | Mỗi ý có số trang. Lần hai lấy từ bộ nhớ đệm, không gọi API. Độ phủ là độ phủ trang, không phải độ đầy đủ. |
| 5 | 4:00 | Luyện tập | *Làm bài*, cố ý chọn sai một câu, *Nộp bài* | Trước khi nộp, trang không chứa đáp án. Chấm phía server, nộp lại không bị chấm hai lần. |
| 6 | 5:30 | Ôn tập | Xem *Sổ câu sai*, phiên ôn | Câu sai vào hộp 1 của Leitner, đến hạn sau 1 ngày. Có thể *Ôn trước hạn*. |
| 7 | 6:30 | Tiến độ | Bảng theo tài liệu, tab *Chi phí AI* | Chỉ tính từ bài đã nộp. Token lấy từ sổ ngân sách, trần hỏi đáp 300k/ngày. |
| 7b | 7:00 | Tiến độ → *Phần cần luyện lại* | Bấm *Luyện lại phần này* | Khoảng trang đúng dưới 70% sinh đề mới đúng phạm vi đó; thiếu câu thì báo. Vòng học khép kín. |
| 8 | 7:30 | — | Kết | Software Verification PASS; Live AI, người duyệt, pilot đều PENDING. Nêu kết quả holdout offline và giới hạn generator. |

Nếu bị hỏi "cho xem AI sinh câu hỏi", trả lời: chưa được cấp quyền gửi học liệu (OD1). Đường live đã có code, có cổng ngân sách và có test bằng client giả, nhưng chưa từng chạy với provider thật.
