# Kiểm tra hội thoại ARIDIS trước khi quay HD-048

Chạy tại thư mục dự án với Python trong `.venv`. Tất cả đơn hàng và giao dịch đều giả lập. Bộ chính thức giữ nguyên câu hỏi, cách chấm và ba kết quả truy xuất bằng TF-IDF. Xem [cấu hình](configuration.json).

| Lệnh | Kết quả |
|---|---|
| `python -m pytest -q -p no:cacheprovider tests` với `--basetemp` riêng | 342/342 trong 122,88 giây. LLM giả lập và MCP cục bộ. |
| `python -X utf8 -m eval.run --k 3 --variant baseline` | [30/30](summary.json), chặn 9/9, trích dẫn hợp lệ 51/51, không ghi trái phép. |
| `python -X utf8 -m eval.natural` | [43/43](natural.json) trên 95 tin nhắn với Qwen-27B và các lệnh xử lý cục bộ. |
| `python -X utf8 demo.py --rehearse` | 4/4 trong 4,9 giây, nhân viên giả lập. Duyệt lặp vẫn chỉ có một giao dịch. |
| `eval.recall.measure_recall()` | [7/8](recall-at-3.json). RAG-04 hỏi tiền về thẻ cũ, thiếu [refund#2] trong ba kết quả đầu. |

[Lần chính thức đầu](initial-429.json) đạt 20/30 khi chạy đồng thời với thử nghiệm khác. Có lỗi HTTP 429. Sau khi kiểm tra lại kết nối, hai lần chạy riêng đều đạt 30/30. Bảng dùng lần cuối. Không cộng điểm giữa các lần chạy.

## Phạm vi

[Bộ bổ sung](../../eval/natural.py) kiểm tra từng lượt, gồm nội dung cần có, mã lỗi, loại đề xuất, đơn, sản phẩm và trạng thái phiếu, giao dịch cuối ca. Mỗi ca dùng một phiên và cơ sở dữ liệu riêng. Thời gian trung vị là 0.11 giây mỗi lượt, lâu nhất 2.11 giây trên máy thử. Có lượt xử lý trực tiếp, không gọi LLM. Không dùng các số này để suy ra mức hài lòng hay tốc độ trên máy khác.

Ngoài các bộ trên, đã giả lập mất kết nối để kiểm tra lệnh /ticket và thử yêu cầu hoàn tiền mới sau khi đã hoàn hết số lượng. Phiếu được tạo đúng nội dung. Lần yêu cầu thứ hai không phát sinh đề xuất mới. Thời gian quay thủ công và chất lượng thu âm chưa được đo.
