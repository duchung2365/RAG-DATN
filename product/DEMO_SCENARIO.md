# Kịch bản demo (khoảng 8 phút; DB chính, AI bật)

Chuẩn bị:
1. Chạy app trên DB chính với `EDURAG_LIVE_GENERATION=1` (PRODUCT_USER_GUIDE §1). Tạo sẵn một đề AI trước giờ demo vì mỗi đề mất 30–60 giây.
2. Nếu muốn có dữ liệu sẵn, chạy trước `python -m edu.quality --out <thư mục tạm> --db <bản sao>` trên **một bản sao khác**.
3. Ảnh dự phòng khi máy lỗi: `product/screenshots/`.

| # | Thời gian | Màn hình | Làm gì | Nói gì |
|---|---|---|---|---|
| 1 | 0:00 | Tra cứu | Hỏi "Khóa chính và khóa ngoại khác nhau thế nào?" | Lõi RAG đã nghiên cứu (Policy C), câu trả lời có trích nguồn. Hội thoại được lưu lại. |
| 2 | 1:00 | Luyện tập → Tạo đề mới | "01-tongquan-kientruc", trang 1–20, 5 câu | Bản offline ra 0 câu ở tài liệu này; AI ra 5/5, nhãn "AI · kiểm tra tự động, chưa có người duyệt", hiện lý do các câu bị loại. |
| 3 | 2:00 | Thư viện | Mở một tài liệu, sang trang, *Mở PDF* | Điều hướng tới đúng trang của đúng phiên bản tài liệu. |
| 4 | 3:00 | Thư viện → Tóm tắt | Tóm tắt trang 1–10, bấm lần hai | Mỗi ý có số trang. Lần hai lấy từ bộ nhớ đệm, không gọi API. Độ phủ là độ phủ trang, không phải độ đầy đủ. |
| 5 | 4:00 | Luyện tập | *Làm bài*, cố ý chọn sai một câu, *Nộp bài* | Trước khi nộp, trang không chứa đáp án. Chấm phía server, nộp lại không bị chấm hai lần. |
| 6 | 5:30 | Ôn tập | Xem *Sổ câu sai*, phiên ôn | Câu sai vào hộp 1 của Leitner, đến hạn sau 1 ngày. Có thể *Ôn trước hạn*. |
| 7 | 6:30 | Tiến độ | Bảng theo tài liệu, tab *Chi phí AI* | Chỉ tính từ bài đã nộp. Token lấy từ sổ ngân sách, trần hỏi đáp 300k/ngày. |
| 7b | 7:00 | Tiến độ → *Phần cần luyện lại* | Bấm *Luyện lại phần này* | Khoảng trang đúng dưới 70% sinh đề mới đúng phạm vi đó; thiếu câu thì báo. Vòng học khép kín. |
| 8 | 7:30 | — | Kết | Software Verification PASS; Live AI, người duyệt, pilot đều PENDING. Nêu kết quả holdout offline và giới hạn generator. |

Nếu bị hỏi "câu AI có tốt không": đúng 96% nhưng chỉ 41% đạt cả 5 tiêu chí (agent review, không phải người duyệt), chưa đạt ngưỡng 80% đã chốt — nêu thẳng, kèm lỗi chính (câu vụn, distractor lạc đề).
