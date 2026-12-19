# Phạm vi workspace

- Code và bản tổng kết hiện trạng: code/README.md; quy tắc chi tiết: code/AGENTS.md. Mặc định chỉ tìm/đọc trong code/ khi sửa code.
- datamonhoc/: PDF gốc, không sửa. data/: benchmark, manifests, processed (toan_roi_rac/, dien_tu_gioi_thieu/).
- runtime/: DB và trạng thái khi chạy. experiments/: kết quả nghiên cứu, research_runner.py đọc manifest/candidate_lock/m3.
- product/PRODUCT_BUDGET.json và research/RESEARCH_BUDGET.json: cờ ngân sách mà code đọc, không xoá.
- Kế hoạch, tài liệu nghiên cứu/sản phẩm, báo cáo, slide, backup cũ đã chuyển sang C:\Users\ADMIN\Desktop\DATN\KH_DATN_luu_tru\ (không còn được code dùng).
- Không quét .deps, cache hoặc nạp toàn JSONL khi chỉ cần tổng quan. Không sinh báo cáo/script trùng lặp.
- Trao đổi tiếng Việt, giải thích từng bước. Không mở thêm nhiều giai đoạn khi chỉ được yêu cầu kiểm tra/tổng kết.
