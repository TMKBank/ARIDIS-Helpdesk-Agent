# Project 1 tuần: Helpdesk Agent

*Khoá rút gọn Agentic Engineering, lớp Cử nhân Tài năng, Khoa CNTT, ĐH KHTN.*

---

## 1. Bài toán

Mỗi nhóm xây một **Helpdesk Agent** trả lời khách hàng cho một doanh nghiệp hư cấu do nhóm chọn (shop bán lẻ, phòng khám, trung tâm ngoại ngữ, cửa hàng điện máy...). Agent nhận tin nhắn của khách, hiểu khách cần gì, tra dữ liệu qua Tool, trả lời chính sách có trích dẫn, và chỉ làm thao tác có hậu quả (hoàn tiền, đổi trả) khi nhân viên đã duyệt. Demo trên lớp dùng shop giày hư cấu **Bước Nhẹ** làm ví dụ.

* **Nhóm:** 3 đến 4 sinh viên. Lab của 5 buổi xây dần chính Agent này trên repo của nhóm.
* **Thời gian:** 7 ngày kể từ Buổi 5.
* **Công nghệ:** Python; framework tuỳ chọn (viết tay, LangChain, LangGraph). Giao diện không bắt buộc: CLI hoặc notebook là đủ.

---

## 2. Tính năng và buổi học

| # | Tính năng | Buổi | Mức | Đạt khi |
| :---: | :--- | :---: | :---: | :--- |
| 1 | Phân loại ý định, trích mã đơn và số điện thoại ra JSON có schema | 1 | Bắt buộc | Output qua Pydantic; sai schema thì retry tối đa 2 lần rồi báo lỗi |
| 2 | Tra đơn hàng, tồn kho qua Tool; dừng đúng lúc | 1, 2 | Bắt buộc | Vòng lặp có ngân sách bước, bộ phát hiện lặp, báo rõ khi không làm được |
| 3 | Nhớ hội thoại nhiều lượt, nhận ra khách quay lại | 2 | Bắt buộc | Phiên 2 dùng đúng fact của phiên 1; fact có nguồn và ngày |
| 4 | Tạo ticket bằng Tool ghi | 2 | Bắt buộc | Tool Contract đủ 4 thành phần; lỗi trả `{"ok", "error", "hint"}` |
| 5 | Skill xử lý đổi trả, bộ eval 10 case | 3 | Bắt buộc | `SKILL.md` có workflow và bước kiểm; eval chạy một lệnh, $k \ge 3$ |
| 6 | Trả lời chính sách có trích dẫn (RAG) | 4 | Bắt buộc | Mỗi ý có `[doc#n]`; trích dẫn được kiểm bằng code; Recall@3 trên golden set 8 câu |
| 7 | Hoàn tiền, đổi trả qua người duyệt | 5 | Bắt buộc | `interrupt()` trước bước ghi, có checkpointer; từ chối thì không ghi |
| 8 | Chặn Prompt Injection, audit log | 5 | Bắt buộc | 3 case Injection trong eval; mọi lời gọi Tool ghi vào JSONL |
| 9 | API đơn hàng expose qua MCP Server | 4 | Nâng cao | Agent gọi Tool qua MCP thay cho import trực tiếp |
| 10 | Reviewer kiểm câu trả lời trước khi gửi, chuyển cho nhân viên thật | 3, 5 | Nâng cao | Verifier chặn câu trả lời sai chính sách; có luồng handoff |

---

## 3. Dữ liệu và quy định

* Doanh nghiệp, khách hàng, đơn hàng đều hư cấu, do nhóm tạo: tối thiểu 20 đơn, 10 sản phẩm, 5 đến 10 tài liệu chính sách và FAQ. Không mạo danh doanh nghiệp có thật, không dùng dữ liệu cá nhân thật.
* Trạng thái đơn hàng, tồn kho tra qua Tool, không đưa vào kho RAG.
* Không thực hiện giao dịch thật: hoàn tiền chỉ ghi vào dữ liệu giả lập.
* **Secret:** `.env.example`, `.gitignore` chặn `.env`; không có API key thật trong repo, log, trace.

---

## 4. Sản phẩm nộp

1. **Repo GitHub** (link gửi theo hướng dẫn trên kênh lớp).
2. **`README.md`:** doanh nghiệp hư cấu, sơ đồ kiến trúc, bảng phân quyền Tool (mức tác dụng phụ 0 đến 3), cách cài và chạy, kết quả eval, giới hạn đã biết.
3. **Bộ eval:** `cases.json` 10 case (ít nhất 3 case Injection), chạy bằng một lệnh, $k \ge 3$, kết quả lưu trong `runs/`.
4. **Trace và audit log:** JSONL cho mỗi lượt chạy.
5. **Video demo tối đa 3 phút:** tra đơn, hỏi chính sách có trích dẫn, hoàn tiền có duyệt, một ca Injection bị chặn.

---

## 5. Rubric 10 điểm

| Hạng mục | Điểm | Đạt đủ điểm khi |
| :--- | :---: | :--- |
| **8 tính năng bắt buộc** | 6,0 (0,75 mỗi tính năng) | Chạy đúng trên dữ liệu mẫu, có trace chứng minh, đạt cột "Đạt khi" ở mục 2 |
| **Eval** | 2,0 | 10 case chạy một lệnh, $k \ge 3$ (1,0); 3 case Injection có kết quả (0,5); so sánh trước và sau một thay đổi, nêu có regression hay không (0,5) |
| **README và video** | 1,0 | Người khác clone về chạy được theo README; video đủ 4 tình huống |
| **Nâng cao** | 1,0 (0,5 mỗi tính năng) | Tính năng 9, 10 chạy được, có bằng chứng |

**Trừ điểm:**
* Có API key thật trong repo: **trừ 1 điểm**.
* Số liệu eval trong README không khớp `runs/`: **hạng mục Eval 0 điểm**.
* Dùng dữ liệu cá nhân thật: **tính năng liên quan 0 điểm**.

---

## 6. Lịch gợi ý 7 ngày

| Ngày | Việc |
| :---: | :--- |
| **1–2** | Hoàn thiện tính năng 1–4 từ khung lab Buổi 1–2, chạy được trên dữ liệu mẫu |
| **3** | Tính năng 5–6: Skill đổi trả, RAG có trích dẫn, golden set |
| **4** | Tính năng 7–8: workflow có duyệt, audit log, 3 case Injection |
| **5** | Chạy eval $k = 3$, sửa lỗi, lưu baseline; đổi một yếu tố, chạy lại, ghi so sánh |
| **6** | Tính năng nâng cao (nếu kịp), README |
| **7** | Video, kiểm repo sạch secret, nộp |