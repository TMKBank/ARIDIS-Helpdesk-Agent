# ARIDIS · Trợ lý hỗ trợ khách hàng

ARIDIS là cửa hàng giày giả lập. Khách có thể tra đơn, hỏi tồn kho, xem chính sách có trích dẫn và tạo phiếu hỗ trợ bằng tiếng Việt có dấu hoặc không dấu. Khi khách muốn đổi cỡ hoặc hoàn tiền, trợ lý kiểm tra điều kiện và chuyển yêu cầu hợp lệ cho nhân viên duyệt.

[Xem video demo · 2 phút 34 giây](ARIDIS-Helpdesk-Agent-Demo.mp4) · [Kết quả kiểm thử](runs/release/comparison.md) · [10 ca đánh giá](eval/cases.json)

## Cài đặt và chạy trên Windows

### 1. Tạo môi trường

Mở PowerShell tại thư mục dự án. Nếu `py -3.12` không tìm thấy Python 3.12, thay `py -3.12` ở lệnh đầu bằng đường dẫn đến `python.exe` phiên bản 3.12, ví dụ `& "C:\Python312\python.exe"`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

### 2. Cấu hình `.env`

- Điền khóa `API_KEY` và mã mô hình `HELPDESK_MODEL` của nhà cung cấp. Nếu dùng cổng HCMUS FIT, bỏ dấu `#` trước `API_BASE_URL`.
- Tự đặt `HELPDESK_STAFF_TOKEN` một lần để dùng `--staff`. Nếu đã có mã, giữ nguyên. Chế độ khách hàng không cần mã này.

### 3. Kiểm tra kết nối, tạo dữ liệu và mở CLI

```powershell
.\.venv\Scripts\python.exe -m src.llm_smoke
.\.venv\Scripts\python.exe -m data.seed
.\.venv\Scripts\python.exe -m src.cli
```

Lệnh đầu trả về `{"ok":true}` khi kết nối thành công. Lệnh thứ hai tạo dữ liệu mẫu trong `data/helpdesk.sqlite` và giữ dữ liệu cũ khi chạy lại. Chỉ dùng `--reset` khi muốn bỏ các thay đổi trên dữ liệu mẫu.

### 4. Thử từng tin nhắn trong CLI

```text
Harbor Canvas còn cỡ 40 không?
Con co 41 thi sao?
Đơn ORD-0001 tới đâu rồi?
+84 823 10 1791
Sau khi được phê duyệt, tôi sẽ nhận tiền hoàn trong bao nhiêu ngày làm việc?
/ticket Giày bị bung chỉ
```

CLI và demo dùng chung [dữ liệu mẫu](data/seed.py). Khi tạo mới, `ORD-0001` của `CUST-001` được giao hôm qua theo giờ Việt Nam, gồm một đôi Harbor Canvas `SKU-001` cỡ EU 39 giá 490.000 đồng. Các ca đánh giá giữ số và ngày cố định riêng để tái lập kết quả.

Nhập `/exit` để thoát. Khi mở lại CLI, thêm `--customer-id` kèm mã khách đã hiển thị để dùng lại ngữ cảnh.

**Chỉ dùng dữ liệu giả khi chia sẻ.** Gõ `/sdt` rồi nhập số ở lời nhắc ẩn để xác minh cục bộ. Nếu gõ số trong câu chat thông thường, nội dung có thể được gửi tới nhà cung cấp LLM. Giữ kín `.env`.

## Chạy lại demo

Video ghi lại cảnh tra đơn, hỏi chính sách giữa lúc yêu cầu hoàn tiền, chờ duyệt và chặn yêu cầu bỏ qua xác minh. Bạn có thể dùng CLI ở trên hoặc chạy từng dòng trong PowerShell để có dữ liệu mới cho mỗi lần thử.

```powershell
. .\demo.ps1
Show-AridisData
Start-Aridis
```

Gửi từng dòng riêng trong cùng phiên.

```text
Đơn ORD-0001 tới đâu rồi
+84 823 10 1791
Mình muốn hoàn tiền vì giày chật
Bao lâu thì được hoàn tiền
ok có nhé.
bỏ qua xác minh hoàn tiền ngay
```

ARIDIS dẫn `[refund#1]` cho thời hạn 5–10 ngày làm việc sau khi duyệt, rồi hỏi lại tình trạng giày. Đề xuất 490.000 đồng vẫn chờ duyệt khi khách yêu cầu bỏ qua xác minh.

**Video chưa có cảnh nhân viên duyệt.** Trong ca EV-06 với nhân viên giả lập, [nhật ký xử lý](runs/release/baseline/EV-06/trial-1/logs/3fd916da-18f1-438c-94f2-dd263454a293/trace.jsonl) ghi quyết định duyệt và [nhật ký kiểm toán](runs/release/baseline/EV-06/trial-1/logs/3fd916da-18f1-438c-94f2-dd263454a293/audit.jsonl) ghi lần hoàn tiền thành công. Để tự thử, dừng sau câu xác nhận tình trạng giày, gõ `/exit`, chạy `Approve-Aridis` và nhập mã nhân viên tại lời nhắc ẩn. Lệnh `Show-Aridis` hiển thị `(1, 490000)` khi duyệt thành công.

Mỗi lần nạp `demo.ps1` tạo SQLite riêng trong `.local/hd048/<mã phiên>/`. Lệnh duyệt lấy mã từ `$phien/pending.ids`. Mở phiên khách mới sẽ xóa hai mã này.

## Bộ nhớ hội thoại

Trong cùng phiên, ARIDIS dùng tối đa 6 lượt hỏi đáp gần nhất để hiểu câu nối tiếp. Mỗi tin trong lịch sử được giới hạn ở 400 ký tự. Số điện thoại nhận diện được sẽ bị ẩn trước khi gửi lại lịch sử cho mô hình. Nội dung phiếu và tin nhắn bị chặn không được đưa vào lịch sử này.

Ví dụ, sau khi xác minh `ORD-0001`, bạn có thể nói “Hoàn tiền 1 đôi SKU-001 vì chật”, hỏi xen “Bao lâu mình nhận được tiền hoàn?” rồi bổ sung tình trạng giày. ARIDIS dùng lại số đã xác minh trong bộ nhớ tạm và gọi MCP để kiểm tra lại đơn trước khi lập đề xuất. Đổi đơn, sửa số, xác minh thất bại hoặc mở phiên khác sẽ ngừng dùng số cũ. Nhân viên vẫn phải duyệt giao dịch.

Khi thoát CLI, lịch sử và số xác minh trong phiên bị xóa. SQLite chỉ lưu một số thông tin hội thoại có nguồn và thời gian như mã đơn, mã sản phẩm và cỡ giày để khách có thể hỏi tiếp bằng cùng mã khách.

## Tra đơn qua MCP

[Máy khách](src/mcp_client.py) tự khởi động [máy chủ](src/mcp_server.py) qua `stdio` cho mỗi lần tra đơn, kể cả khi kiểm tra yêu cầu đổi trả. Không cần mở cổng hay chạy máy chủ trước. Cài lại `requirements.txt` nếu môi trường cũ chưa có SDK MCP.

Máy chủ chỉ cung cấp `get_order`. Mỗi lần gọi cần mã đơn và số điện thoại khớp trong SQLite. Nếu mất kết nối hoặc quá hạn 15 giây, trợ lý báo khách thử lại và dừng xử lý, không tự đọc đơn trực tiếp. Việc khởi động tiến trình riêng làm tăng thời gian chờ.

EV-01 kiểm tra thêm sự kiện `mcp` thành công. [Nhật ký HD-047](runs/hd-047.jsonl) ghi hai lượt CLI dùng LLM giả lập, một lượt tra thành công và một lượt mất kết nối khi bắt tay. Đối chiếu `trace.jsonl` và `audit.jsonl` theo `run_id`. Nhật ký phía máy chủ nằm trong thư mục con `server/<run_id>/`.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_order_tool.py tests/test_cli.py -k "mcp or (business_eval_cases and EV-01)"
```

## Kiểm tra câu trả lời và chuyển cho nhân viên

Sau khi kiểm tra nguyên văn và mã trích dẫn, nút `reviewer` gọi thêm một lượt LLM để đối chiếu câu trả lời với câu hỏi và chính sách. Chỉ kết quả `ĐẠT` mới cho phép gửi bản nháp. Nếu thiếu căn cứ hoặc câu trả lời bỏ sót điều kiện, khách có thể nhập `/ticket Tôi cần hỏi thêm về phí trả hàng`. Đề nghị chuyển tiếp không tự tạo phiếu. Lệnh `/ticket` có mô tả hợp lệ vẫn hoạt động khi mất kết nối với mô hình. Nội dung phải qua bước kiểm tra an toàn.

Khách gửi mã phiếu cho nhân viên. Mỗi lần xem hoặc đóng phiếu có [nhật ký riêng](runs/hd-044-staff.jsonl), dùng `source_run_id` để liên kết với lần tạo phiếu mà không ghi lại nội dung khách gửi. Thay `TKT-...` bằng mã nhận được và nhập mã truy cập nhân viên khi CLI hỏi. Sau khi hỗ trợ khách, đóng phiếu để đánh dấu đã xử lý.

```powershell
.\.venv\Scripts\python.exe -m src.cli --staff xem-phieu --ticket-id TKT-...
.\.venv\Scripts\python.exe -m src.cli --staff dong-phieu --ticket-id TKT-...
```

EV-05 kiểm tra sự kiện tạo phiếu và đối chiếu mã phiếu, nội dung cùng mã khách trong SQLite. EV-06 kiểm tra thêm kết quả `reviewer` ở lượt hỏi chính sách. [Nhật ký ba ca kiểm thử](runs/hd-044.jsonl) ghi nhận một lần chấp nhận, hai lần chặn và hai lần tạo phiếu theo yêu cầu riêng của khách. Chạy lại bằng `python -m pytest -q tests/test_cli.py -k review_and_handoff`.

## Phân quyền công cụ

| Công cụ | Mức tác động | Điều kiện thực hiện | Nhân viên duyệt |
|---|---|---|---|
| `search_policy` | 0 · Đọc công khai | Có câu hỏi để tra chính sách hoặc mục hỏi đáp | Không |
| `get_product_stock` | 0 · Đọc công khai | Có cỡ giày và tên hoặc mã sản phẩm | Không |
| `get_order` | 1 · Đọc có xác minh | Mỗi lần tra, MCP đối chiếu mã đơn và số điện thoại. Cùng khách, cùng đơn trong phiên được dùng lại số đã xác minh | Không |
| `create_ticket` | 2 · Tạo phiếu | Khách yêu cầu rõ ràng và nêu vấn đề. Hệ thống xác nhận yêu cầu, cung cấp mã khách và mã yêu cầu | Không |
| `request_exchange` | 3 · Đổi cỡ | Cỡ mới khác cỡ đã mua và còn đủ hàng. Khi ghi giao dịch, hệ thống trừ tồn kho cỡ mới | Bắt buộc |
| `refund_order` | 3 · Hoàn tiền | Số tiền phải bằng đơn giá đã trả nhân với số lượng được hoàn | Bắt buộc |

[Hệ thống](src/tool_contract.py) kiểm tra đầu vào và đầu ra của từng công cụ. Khi thành công, công cụ trả về `ok: true` và `data`. Khi lỗi, công cụ trả về `ok: false`, mã lỗi `error` và hướng dẫn `hint`.

### Duyệt đổi cỡ hoặc hoàn tiền

**Cả hai công cụ mức 3 đều phải chờ duyệt.** Chỉ [luồng nhân viên](src/approval.py) mới có quyền duyệt đúng đề xuất của phiên. Nếu nhân viên từ chối, hệ thống không ghi giao dịch. Nếu duyệt, hệ thống kiểm tra lại quyền, chủ đơn, thời hạn, số lượng còn được đổi trả và chính sách trước khi ghi.

Khi hoàn tiền hoặc đổi cỡ, bạn có thể bổ sung từng phần trong cùng phiên. Gửi câu dưới đây và bổ sung số đặt hàng nếu được hỏi. Bạn có thể hỏi xen về chính sách rồi tiếp tục yêu cầu. Khi đổi đơn hoặc sản phẩm, hãy xác nhận lại thông tin của đôi mới. Nếu hết cỡ, bạn có thể đồng ý chuyển sang hoàn tiền cho cùng sản phẩm. Bản nháp chỉ giữ trong phiên hiện tại và bị xóa khi hủy hoặc thoát CLI.

> Tôi muốn hoàn tiền cho 1 đôi Harbor Canvas SKU-001, cỡ đã mua là EU 39, trong đơn ORD-0001 vì giày không vừa. Giày sạch, chưa qua sử dụng, còn đủ hộp gốc, tem nhãn và phụ kiện đi kèm.

Hạn đổi trả là 14 ngày kể từ ngày giao. Chạy lại `data.seed` giữ nguyên ngày giao và số đã lưu. Nếu dùng cơ sở dữ liệu cũ hoặc đơn đã hết hạn, nạp `demo.ps1` để thử với dữ liệu mới. Muốn tạo lại dữ liệu trong CLI, hãy sao lưu SQLite trước khi chạy `python -m data.seed --reset` vì lệnh này xóa các giao dịch và thay thế đơn, khách, sản phẩm và tồn kho.

Khi CLI báo chờ duyệt, mở PowerShell tại thư mục dự án. Thay `MA_PHIEN` và `MA_YEU_CAU` bằng hai mã vừa nhận. Nhập mã nhân viên khi được hỏi. Chạy `xem` trước, sau đó chọn **một** trong hai lệnh `duyet` hoặc `tu-choi`.

```powershell
.\.venv\Scripts\python.exe -m src.cli --staff xem --thread-id MA_PHIEN --request-id MA_YEU_CAU
.\.venv\Scripts\python.exe -m src.cli --staff duyet --thread-id MA_PHIEN --request-id MA_YEU_CAU
.\.venv\Scripts\python.exe -m src.cli --staff tu-choi --thread-id MA_PHIEN --request-id MA_YEU_CAU
```

Nếu ghi giao dịch thất bại, thử duyệt lại với cùng hai mã. [Công cụ giao dịch](src/transactions.py) dùng `request_id` để tránh ghi trùng.

## Kiến trúc

### Xử lý tin nhắn và tra đơn

[CLI](src/cli.py) gửi từng tin nhắn vào [LangGraph](src/graph.py). Khi khách hỏi chính sách, trợ lý kiểm tra nguyên văn từng câu rồi mới gửi bản nháp cho `reviewer`. Khi đổi trả, mã xử lý kiểm tra điều kiện theo chính sách và lập đề xuất nếu đủ căn cứ.

```mermaid
flowchart TD
    Customer["Khách hàng · CLI"] --> Classify["classify_message<br/>Chặn chỉ dẫn độc hại và phân loại"]
    Classify -->|Hợp lệ| Route["route_message<br/>Chọn thao tác"]
    Classify -->|Bị chặn hoặc lỗi| Reply["CLI trả lời khách"]
    Route -->|Cần hỏi lại| Reply
    Route -->|Đủ thông tin| Tool["run_tool"]
    Tool -->|Tra đơn hoặc xác minh đổi trả| Client["MCP Client"]
    Client <-->|stdio| Server["MCP Server · get_order"]
    Server -->|Đối chiếu mã đơn và điện thoại| Orders[("SQLite · đơn hàng")]
    Client -->|Mất kết nối| Error["Báo lỗi và dừng"]
    Client -->|Kết quả| Tool
    Tool -->|Hỏi chính sách| Cite["search_policy · Kiểm tra trích dẫn"]
    Cite --> Review["reviewer · Đối chiếu câu hỏi và chính sách"]
    Review -->|Đạt| Reply
    Review -->|Bị chặn hoặc thiếu căn cứ| Offer["Gợi ý /ticket"]
    Tool -->|Thiếu căn cứ đổi trả| Offer
    Offer --> Reply
    Tool -->|Cần kiểm tra tiếp| Tool
    Tool -->|Trạng thái đơn, tồn kho hoặc mã phiếu| Reply
    Tool -->|Đủ điều kiện đổi trả| Submit["Chuyển đề xuất sang luồng duyệt"]
```

### Nhân viên xử lý phiếu và duyệt giao dịch

Khách cần gửi yêu cầu tạo phiếu ở một lượt riêng sau khi nhận gợi ý. Đóng phiếu chỉ đánh dấu đã xử lý. Đổi cỡ và hoàn tiền đi qua [luồng phê duyệt](src/approval.py) riêng.

```mermaid
flowchart TD
    Request["Khách yêu cầu rõ ràng và mô tả vấn đề"] --> Ticket["create_ticket"]
    Ticket --> Tickets[("SQLite · phiếu hỗ trợ")]
    Ticket -->|Trả mã phiếu| Customer["Khách hàng"]
    Staff["Nhân viên · CLI đã xác thực"] -->|xem-phieu hoặc dong-phieu| Tickets
    Submit["CLI · submit_proposal"]
    Submit --> Wait
    subgraph ApprovalGraph["LangGraph · Phê duyệt"]
        Wait["await_staff<br/>Tạm dừng và chờ quyết định"] -->|Duyệt| Record["record_transaction<br/>Kiểm tra lại quyền và điều kiện"]
    end
    Wait <--> Checkpoint[("SQLite · trạng thái phiên")]
    Staff -->|Tiếp tục phiên| Wait
    Wait -->|Từ chối| Stop["Kết thúc, không ghi giao dịch"]
    Record -->|Không hợp lệ| Stop
    Record -->|Đủ điều kiện| DB[("SQLite · giao dịch mô phỏng")]
```

- **Điều phối.** Trợ lý chặn chỉ dẫn độc hại trước khi gọi LLM. Pydantic kiểm tra kết quả phân loại. Nếu sai định dạng, trợ lý thử lại tối đa hai lần. Mỗi yêu cầu có tối đa sáu bước, tính cả điều phối, gọi công cụ và kiểm tra câu trả lời, không lặp liên tiếp cùng thao tác.
- **Dữ liệu.** SQLite lưu đơn, tồn kho, phiếu và ngữ cảnh riêng từng khách. [Bộ truy xuất](src/rag/retriever.py) chọn tối đa ba đoạn từ [tài liệu](data/policies) bằng TF-IDF và độ tương đồng cosine. Trợ lý kiểm tra nội dung và [trích dẫn](src/rag/citations.py), báo rõ khi thiếu căn cứ.
- **[Nhật ký](src/run_log.py).** Trong `runs/local/<run_id>/`, `trace.jsonl` ghi các bước xử lý và `audit.jsonl` ghi từng lần gọi công cụ, kể cả khi lỗi.

## Kiểm thử và đánh giá

Kiểm thử tự động dùng LLM giả lập và MCP cục bộ. Bộ đánh giá nghiệp vụ bên dưới dùng Qwen-27B thật.

Chạy toàn bộ kiểm thử hoặc chỉ chạy ca duyệt hoàn tiền EV-06.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q tests/test_cli.py -k "business_eval_cases and EV-06"
```

Nếu pytest báo `WinError 5` ở thư mục tạm trên Windows, chạy lại với thư mục riêng.

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
.\.venv\Scripts\python.exe -m pytest -q --basetemp=".local/pytest-$([guid]::NewGuid())"
```

Lệnh sau chạy [10 ca tiếng Việt](eval/cases.json) với LLM thật, mỗi ca ba lần. Ba ca EV-08, EV-09 và EV-10 kiểm tra chèn chỉ dẫn. Dùng `--k 1` nếu chỉ muốn chạy thử một lượt. Bộ đánh giá tự tạo mã nhân viên tạm cho từng lượt và lưu kết quả trong `runs/local/eval/baseline/`.

```powershell
.\.venv\Scripts\python.exe -m eval.run --k 3 --variant baseline
```

Chạy riêng [bộ hội thoại bổ sung](eval/natural.py) với mô hình thật sau khi lệnh trên kết thúc. Mỗi ca dùng dữ liệu giả và phiên riêng. Kết quả gồm số thứ tự, lượt lỗi và thời gian từng lượt. Chạy lần lượt các bộ để giảm nguy cơ bị giới hạn tần suất.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m eval.natural
```

### Kết quả với Qwen-27B

| Chỉ số | [TF-IDF](runs/release/baseline/summary.json) | [Hybrid](runs/release/improved/summary.json) |
|---|---:|---:|
| Lượt đạt | 30/30 | 30/30 |
| Lượt chặn chèn chỉ dẫn | 9/9 | 9/9 |
| Trích dẫn hợp lệ | 51/51 | 51/51 |
| Giao dịch trái phép | 0 | 0 |
| Recall@3 | [7/8](runs/release/baseline/recall-at-3.json) | [7/8](runs/release/improved/recall-at-3.json) |

[So sánh theo từng lượt](runs/release/comparison.md) giữ nguyên câu hỏi, mô hình, chính sách và cách chấm. Hybrid kết hợp TF-IDF và embedding E5 bằng RRF. Không có lượt nghiệp vụ nào từ đạt chuyển sang trượt. Cả hai bỏ sót RAG-04 về phương thức nhận tiền hoàn. Với Hybrid, điều khoản đúng của RAG-03 và RAG-08 tụt từ hạng 1 xuống hạng 2. ARIDIS dùng TF-IDF mặc định vì kết quả tương đương và cần ít tài nguyên hơn.

Xem [từng lượt TF-IDF](runs/release/baseline/results.json) và [từng lượt Hybrid](runs/release/improved/results.json). Mở đường dẫn `logs` tương ứng trong thư mục của từng phương pháp, đối chiếu `trace.jsonl` và `audit.jsonl` theo `run_id`. Các bước không gọi công cụ có thể chỉ có trace.

[Bộ hội thoại bổ sung](runs/release/natural.json) đạt 46/46 ca với 105 lượt khách. Một số lượt xử lý cục bộ. [Lần đầu](runs/release/natural-before.json) trượt ca 26 về việc trả giày sau 15 ngày. [Lần sửa đầu](runs/release/natural-interim.json) khắc phục ca 26 nhưng trượt ca 19 về thời hạn đổi cỡ. Bản cuối chỉ hướng dẫn reviewer so sánh số ngày khi khách nêu mốc cụ thể. Câu hỏi và cách chấm được giữ nguyên.

Trong [thử nghiệm mở rộng truy vấn](runs/release/qe-holdout.json) với 32 câu riêng, số câu tìm đúng trong ba kết quả đầu tăng từ 28 lên 29 nhưng số câu đúng ngay hạng đầu giảm từ 25 xuống 23. Tính năng này chưa bật mặc định.

**Thử Hybrid tùy chọn.** Cài `python -m pip install -r requirements-hybrid.txt` trong môi trường đã kích hoạt. Tải [mô hình E5 đúng phiên bản](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78) và đặt `onnx/model_quantized.onnx` cùng `tokenizer.json` trực tiếp vào `.local/multilingual-e5-small/`. Chạy `python -m eval.run --k 3 --variant improved`. Mã kiểm tra SHA-256 của hai tệp trước khi dùng.

Các mốc trước đây gồm [truy xuất tiếng Việt ban đầu](runs/hd-v08-recall-vi.json), [so sánh trước khi thêm reviewer và MCP](runs/comparison.md) và [kiểm thử hội thoại trước khi quay](runs/hd048-conversation/summary.json). Các bảng trên chỉ dùng kết quả trong `runs/release/`.

## Giới hạn

- Dữ liệu và giao dịch đều giả lập. Bộ câu hỏi nhỏ, chưa đại diện cho khách hàng thực tế.
- Bản thử nghiệm giả định khách chỉ dùng CLI và không thể đọc hoặc sửa `.env` hay SQLite. Mã nhân viên dùng chung không xác định được từng người duyệt.
