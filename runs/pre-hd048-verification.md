# Xác minh trước HD-048

Đã kiểm tra mã nguồn `bc0bd71` trên nhánh cục bộ `codex/pre-hd048`, kế thừa HD-041 tại `50fc55e`. Các bản ghi sau đó chỉ bổ sung báo cáo, tài liệu và bằng chứng.

## Đánh giá Qwen-27B

Chạy từ thư mục dự án với dữ liệu giả.

```powershell
python -m eval.run --k 3 --variant baseline --output-dir runs/pre-hd048-regression
```

[HD-041](hd-041-regression/summary.json) và [bản mới](pre-hd048-regression/summary.json) đều đạt 30/30, chặn 9/9 lượt chèn chỉ dẫn và ghi 0 giao dịch trái phép. Từng ca EV-01 đến EV-10 đều đạt 3/3. EV-06 tăng từ 24 lên 27 trích dẫn, EV-07 giữ 6 và EV-09 giữ 18. Tất cả đều hợp lệ.

Hai lần chạy giữ nguyên đầu vào, mô hình, chính sách, chỉ dẫn phân loại và chọn câu, TF-IDF và ba kết quả đầu. Mã băm bộ ca đổi vì thêm ba điều kiện về nhật ký ở EV-01, EV-05 và EV-06. Bản mới gọi thêm reviewer. Kết quả chỉ cho biết chưa thấy suy giảm trên 10 ca này.

Đã đối chiếu 18 lần tra đơn MCP với kiểm toán máy chủ theo `run_id`. EV-03 từ chối đúng ba lượt sai số điện thoại. Các lượt khác đều thành công. Có ba sự kiện tạo phiếu và ba quyết định chấp nhận của reviewer. Xem thêm [ca từ chối và xử lý phiếu](hd-044-staff.jsonl) cùng [ca mất kết nối](hd-047.jsonl) dùng LLM giả lập.

## Clone sạch

Clone bằng Git với `--no-local` vào thư mục trống. Tạo môi trường Python 3.12.16 mới, cài từ `requirements.txt` và chạy `python -m pip check`. Không có xung đột. API trả về `{"ok":true}`. Sau khi tạo dữ liệu, CLI trả về 4 đôi Harbor Canvas cỡ 40 cho cả câu có dấu và không dấu.

Lần đầu thiếu thư mục cha của `--basetemp` nên 254 ca lỗi khi thiết lập. Sau khi tạo `.local` theo README, 316/316 ca đạt trong 119,30 giây.

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
python -X utf8 -m pytest -q -p no:cacheprovider --tb=short --basetemp=".local/t-$([guid]::NewGuid().ToString('N').Substring(0,6))"
python -X utf8 -m eval.run --k 1 --variant baseline --output-dir runs/local/pre-hd048-clean
```

[Đánh giá trong clone](pre-hd048-clean/summary.json) đạt 10/10, chặn 3/3 lượt chèn chỉ dẫn, có 17/17 trích dẫn hợp lệ và 0 giao dịch trái phép. Năm tệp chính sách có mã băm khác bản làm việc vì Git đổi LF thành CRLF. Nội dung trùng khớp sau khi chuẩn hóa xuống dòng. Đã xóa bản `.env` tạm. Git báo sạch sau kiểm thử.

## Phạm vi rà soát bảo mật

Đối chiếu giá trị bí mật cục bộ và rà mẫu khóa, mã truy cập, email, số điện thoại trong tệp đã theo dõi, tệp chưa theo dõi ngoài danh sách bỏ qua, nhật ký JSONL cục bộ, nội dung tệp và thông điệp commit trên các nhánh Git. Kiểm tra thêm trường dữ liệu và liên kết `run_id` của 132 tệp JSONL từ hai lần chạy mới.

Không phát hiện khóa thật hoặc dữ liệu cá nhân bất ngờ trong phạm vi trên. Các mẫu khớp cần xem lại thuộc ví dụ kỹ năng, cấu hình mẫu và mã đọc cấu hình. Lịch sử Git vẫn có email sinh viên trong thông tin tác giả đã được cho phép ở HD-040. Quét theo mẫu có thể bỏ sót dữ liệu ngoài định dạng đã kiểm tra. Không kiểm thử xâm nhập.
