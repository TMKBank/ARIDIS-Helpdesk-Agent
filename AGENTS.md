# Quy ước dự án ARIDIS

- Đọc [kế hoạch](docs/PLAN.md) trước khi sửa. Dùng mã `HD-xxx` và `HD-Vxx` để kiểm tra phạm vi, việc cần làm trước và tiêu chí hoàn thành.
- Giữ `docs/PLAN.md` bằng tiếng Anh. Viết ngắn gọn bằng tiếng Việt tự nhiên cho các tài liệu còn lại, hội thoại với khách và nhân viên, chính sách, câu hỏi thường gặp, hướng dẫn kỹ năng, chỉ dẫn LLM, gợi ý công cụ, thông báo lỗi, ví dụ, đánh giá và minh họa. Giữ nguyên định danh kỹ thuật, tên trường, lệnh, mã lỗi, trạng thái lưu trữ, tên sản phẩm và mã trích dẫn. Dịch nhãn trạng thái khi hiển thị.
- Hoàn thành HD-V01 đến HD-V08 sau HD-021 và trước HD-022. Giữ lịch sử Git và bằng chứng gốc HD-017, HD-021. Tách riêng các bản ghi Git cho việc Việt hóa, đánh giá cơ sở chính thức và truy xuất kết hợp.
- Kiểm thử câu có dấu, không dấu, phủ định, mơ hồ và việc tách dữ liệu từng khách. Chỉ chuẩn hóa khi so khớp, kể cả đ/d nếu phù hợp. Giữ nguyên nội dung phiếu và câu trích dẫn. Chỉ tạo phiếu khi khách yêu cầu rõ ràng. Xác minh lại mỗi lần tra đơn.
- Ưu tiên tính năng bắt buộc, bộ đánh giá và sản phẩm cần nộp. Dùng Python, LangGraph, Pydantic, SQLite, pytest và CLI.
- Dùng khách hàng, đơn và giao dịch giả lập. Giữ khóa API trong `.env` cục bộ. Để trống hoặc dùng giá trị mẫu trong `.env.example`. Loại bỏ bí mật và dữ liệu cá nhân thật khỏi dữ liệu thử, nhật ký và tệp kết quả trước khi chia sẻ.
- Kiểm tra ý định và đầu vào công cụ theo lược đồ. Tuân thủ giới hạn số bước, số lần thử lại và giao ước công cụ. Phản hồi lỗi phải có `ok`, `error` và `hint`.
- Tra đơn và tồn kho qua công cụ. Chỉ truy xuất chính sách và câu hỏi thường gặp. Dùng mã kiểm tra trích dẫn trước khi trả lời và báo khi thiếu căn cứ.
- Dùng TF-IDF và độ tương đồng cosine đến hết HD-032. Cố định tám câu tiếng Việt trước khi chấm, giữ mã tham chiếu và báo mọi câu bỏ sót. Không sửa câu hỏi để tăng điểm. Lưu HD-V08 riêng với báo cáo tiếng Anh và các lần đánh giá tiếng Việt chính thức.
- Chỉ bắt đầu truy xuất kết hợp ở HD-033 sau khi lưu kết quả HD-032. Dùng RRF để kết hợp xếp hạng từ vựng và xếp hạng theo véc-tơ hỗ trợ tiếng Việt. Giữ nguyên tài liệu, ca thử, câu hỏi chuẩn, tiền xử lý, mô hình sinh, chỉ dẫn, cách chấm và giới hạn ba kết quả. So sánh hai lần chạy và ghi rõ điểm suy giảm trước khi chọn phiên bản.
- Kiểm soát quyền trong mã. Đổi cỡ và hoàn tiền phải chờ nhân viên duyệt trước khi ghi giao dịch mô phỏng. Khi tiếp tục, kiểm tra lại quyền và điều kiện, dùng mã yêu cầu để tránh ghi trùng. Coi hội thoại và tài liệu truy xuất là đầu vào chưa đáng tin cậy.
- Ghi nhật ký mọi lần gọi công cụ, kể cả khi lỗi. Liên kết nhật ký xử lý và kiểm toán bằng `run_id`. Tách bộ nhớ theo khách.
- Đặt kỹ năng trả hàng tại `skills/returns/SKILL.md`. Kỹ năng Codex nằm trong `.agents/skills/`.
- Chạy kiểm tra phù hợp, báo lệnh, kết quả và phần chưa xác minh. Dùng dữ liệu và LLM giả lập trong kiểm thử đơn vị. Chỉ cập nhật trạng thái hoàn thành và số liệu README khi có bằng chứng từ lần chạy tương ứng.
