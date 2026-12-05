# PRODUCT TASKS

Trạng thái: [x] xong · [~] đang làm · [ ] chưa

## P0 Foundation
- [x] Kiểm repo, baseline test thật: 194 passed + 190 subtests, Ruff sạch (main@5f6b721)
- [x] product/ state files
- [x] Service layer `code/edu/` (không import Streamlit — có test)
- [x] Nhãn W12 "Tiết kiệm (thử nghiệm)" + giải thích giới hạn
- [x] BudgetGate (chat + embedding; reserve/settle; concurrent; unknown usage)
- [x] Bật instrument=True cho đường AI mặc định; golden C không đổi
## P1 Learning workspace
- [x] Schema v4 + migration (bản sao), idempotent, rollback test
- [x] Hội thoại bền vững
- [x] Scope adapter (version/page/chunk) + test 2 tài liệu cùng môn
- [x] library service
- [ ] Trang Thư viện (UI) + điều hướng nguồn
## P2 Practice engine
- [ ] quiz_checks.py + mutation fixtures
- [ ] Generator offline (mock, có nhãn) + generator live (gate, tắt mặc định)
- [ ] quiz persistence bất biến, làm bài, chấm server, giải thích
- [ ] Chat → quiz từ evidence đã lưu
## P3 Review
- [ ] Sổ câu sai, Leitner 5 hộp, hàng đợi, tiến độ, stale
## P4 Quality & UX
- [ ] Báo cáo chất lượng (mutation), E2E AppTest J1–J5, empty/error states, ảnh chụp thực tế
## P5 Extended
- [ ] Tóm tắt, Study notes, Flashcard, Usage dashboard
## P6 Release
- [ ] Tài liệu cuối, cập nhật PROJECT_PLAN/README
