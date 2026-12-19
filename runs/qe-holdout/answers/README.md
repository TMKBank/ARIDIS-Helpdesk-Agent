# Thử trả lời khi mở rộng truy vấn được kích hoạt

Chọn cả 7 câu kích hoạt quy tắc trong [32 câu đã chốt](../../../eval/qe_holdout.json). Mỗi câu chạy 3 lần với từng phương pháp, tổng cộng 42 lượt. Cả hai dùng `search_policy` lấy tối đa ba đoạn và `answer_policy` trả lời câu hỏi gốc bằng Qwen-27B. Phép thử bỏ qua phân loại ý định và điều phối CLI.

Một lượt đạt khi trả lời đúng ý hỏi và trích đúng đoạn tham chiếu trong [chính sách hoàn tiền](../../../data/policies/refund.md). Các lượt không đạt đều không có câu trả lời hợp lệ (`answer: null`). Các liên kết 1, 2 và 3 dẫn đến kết quả từng lần chạy.

| Câu | Nội dung | TF-IDF | Mở rộng |
|---|---|---|---|
| A08 | Ví điện tử | 0/3 · [1](A08-tfidf.json) [2](A08-tfidf-2.json) [3](A08-tfidf-3.json) | 3/3 · [1](A08-qe.json) [2](A08-qe-2.json) [3](A08-qe-3.json) |
| B01 | Đổi tài khoản nhận tiền | 0/3 · [1](B01-tfidf.json) [2](B01-tfidf-2.json) [3](B01-tfidf-3.json) | 0/3 · [1](B01-qe.json) [2](B01-qe-2.json) [3](B01-qe-3.json) |
| B02 | Hoàn qua Visa | 0/3 · [1](B02-tfidf.json) [2](B02-tfidf-2.json) [3](B02-tfidf-3.json) | 0/3 · [1](B02-qe.json) [2](B02-qe-2.json) [3](B02-qe-3.json) |
| B05 | Thời gian hoàn qua thẻ | 0/3 · [1](B05-tfidf.json) [2](B05-tfidf-2.json) [3](B05-tfidf-3.json) | 3/3 · [1](B05-qe.json) [2](B05-qe-2.json) [3](B05-qe-3.json) |
| B06 | Thời gian tiền về tài khoản | 3/3 · [1](B06-tfidf.json) [2](B06-tfidf-2.json) [3](B06-tfidf-3.json) | 3/3 · [1](B06-qe.json) [2](B06-qe-2.json) [3](B06-qe-3.json) |
| B07 | Phí vận chuyển khi đổi ý | 0/3 · [1](B07-tfidf.json) [2](B07-tfidf-2.json) [3](B07-tfidf-3.json) | 0/3 · [1](B07-qe.json) [2](B07-qe-2.json) [3](B07-qe-3.json) |
| B08 | Giá sau giảm | 3/3 · [1](B08-tfidf.json) [2](B08-tfidf-2.json) [3](B08-tfidf-3.json) | 3/3 · [1](B08-qe.json) [2](B08-qe-2.json) [3](B08-qe-3.json) |
| Tổng | | **6/21 (28,6%)** | **12/21 (57,1%)** |

Thứ hạng và nội dung trả lời của từng phương pháp giống nhau ở cả ba lần chạy. Mỗi lần, TF-IDF đạt 2/7 câu và mở rộng truy vấn đạt 4/7 câu. Việc lặp lại kiểm tra tính ổn định trên cùng 7 câu.

A08 có thêm đoạn đúng nhờ mở rộng. Ở B05, cả hai đã tìm thấy đoạn đúng nên chưa thể quy kết chênh lệch cho thứ hạng. B01, B02 và B07 vẫn thiếu câu trả lời dù cả hai đều tìm đúng đoạn.

Mỗi tệp ghi truy vấn tìm kiếm, thứ hạng và kết quả sau kiểm tra. Có thể đối chiếu `run_id` với [nhật ký](logs/). Đây là thử nghiệm bổ sung trên nhóm chọn theo quy tắc, chưa đủ để suy rộng cho toàn bộ trợ lý.
