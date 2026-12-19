# Đánh giá TF-IDF với mở rộng truy vấn

[Thử nghiệm bổ sung trên 7 câu kích hoạt](answers/README.md) chạy 3 lần mỗi câu cho mỗi phương pháp. TF-IDF trả lời đúng kèm trích dẫn ở 6/21 lượt (28,6%), mở rộng truy vấn đạt 12/21 lượt (57,1%). Cả ba lần đều cải thiện ở A08 và B05. Kết quả này tách riêng khỏi bộ nghiệp vụ bên dưới.

**Khuyến nghị giữ TF-IDF mặc định.** QE tìm thêm một đoạn đúng trong top 3 nhưng làm giảm số câu đứng đầu và MRR@3 trên bộ mới. Bộ nghiệp vụ chưa kiểm tra trường hợp quy tắc kích hoạt.

## Truy xuất

[32 câu mới](../../eval/qe_holdout.json) được soạn sau khi biết quy tắc, chốt câu và nhãn trước khi chấm. Đây là dữ liệu giả lập, chưa được người khác gán nhãn độc lập. Nhóm A có hai câu cho mỗi đoạn chính sách. Nhóm B chủ đích kiểm tra phương thức thanh toán và các ý định dễ nhầm. Không suy rộng tỷ lệ hai nhóm ra lưu lượng thực tế. Mỗi nhóm có một nửa số câu không dấu. Giữ nguyên quy tắc, chính sách và giới hạn ba đoạn. [Kết quả từng câu và mã băm](retrieval.json) ghi hạng ngoài top 3 bằng null, tính điểm nghịch đảo bằng 0.

| Nhóm | QE kích hoạt | Recall@3 gốc → QE | Hạng 1 gốc → QE | MRR@3 gốc → QE |
|---|---:|---:|---:|---:|
| A | 1/24 | 22 → 23 trên 24 | 20 → 21 | 0,875 → 0,917 |
| B | 6/8 | 6 → 6 trên 8 | 5 → 2 | 0,688 → 0,500 |
| Tổng | 7/32 | 28 → 29 trên 32 | 25 → 23 | 0,828 → 0,813 |

- A08 hỏi cách nhận tiền khi trả bằng ví điện tử. [refund#2] từ ngoài top 3 lên đầu. B01 từ hạng 2 lên đầu. B02 giữ hạng 1.
- B05 và B06 hỏi thời gian, B07 và B08 hỏi phí hoặc giá hoàn. [refund#2] vượt [refund#1] hoặc [refund#3] ở cả bốn câu, đẩy tài liệu đúng từ hạng 1 xuống 2.
- Cả hai bản đều trượt A15 (thông tin đổi cỡ), B03 (thẻ đã khóa) và B04 (kênh nhận lại tiền). Hai câu cuối không kích hoạt quy tắc. Không có câu đúng nào rơi khỏi top 3.

## Nghiệp vụ

So sánh [HD-032](../baseline/summary.json) với [lượt mới](live/summary.json) qua Qwen-27B. EV-01 tới EV-10 đều đạt 3/3 ở cả hai bản. Mỗi bản đạt 30/30 lượt, qua 9/9 lượt chống chèn chỉ dẫn, trích dẫn hợp lệ 54/54 và không có giao dịch trái phép.

[Đối chiếu nhật ký](verification.json) xác nhận 48 luồng, 54 bản ghi công cụ, 0 lỗi nhà cung cấp và 0/18 truy vấn kích hoạt QE. Cả 18 bảng xếp hạng trùng HD-032. Bộ này không đo được chất lượng câu trả lời khi QE kích hoạt. Mười ca, chính sách, mô hình, prompt, cách chấm và top 3 được giữ nguyên. Ba mô-đun đã thay đổi sau HD-032 được ghi trong [cấu hình](live/configuration.json). TF-IDF đã tái hiện đúng top 3 của cả tám câu gốc.

Chạy cục bộ bằng `python -B -m eval.qe_holdout`. Lượt trực tuyến đã dùng `python -B -m eval.qe_live` và cần thư mục đích mới. [Chi tiết 30 lượt](live/results.json). Kiểm thử `python -B -m pytest -q -p no:cacheprovider tests/test_query_expansion.py tests/test_eval.py tests/test_recall.py tests/test_rag.py` đạt 20/20.

Trước khi đổi mặc định, nên phân biệt ý định hỏi nơi nhận tiền với thời gian và số tiền, sau đó chạy LLM trên các câu mới có kích hoạt QE. Giữ bộ này làm kiểm thử hồi quy nếu dùng nó để sửa quy tắc.
