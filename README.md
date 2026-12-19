# ARIDIS · Trợ lý hỗ trợ khách hàng

ARIDIS là cửa hàng giày giả lập. Khách có thể tra đơn, hỏi tồn kho, xem chính sách có trích dẫn và tạo phiếu hỗ trợ bằng tiếng Việt có dấu hoặc không dấu. Khi khách muốn đổi cỡ hoặc hoàn tiền, trợ lý kiểm tra điều kiện và chuyển yêu cầu hợp lệ cho nhân viên duyệt.

[Đề bài](docs/bai_project_1_tuan_helpdesk_agent.md) · [Kế hoạch](docs/PLAN.md) · [Kịch bản demo](docs/demo.md) · [Quy ước dự án](AGENTS.md)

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
+1 (202) 555-0100
Sau khi được phê duyệt, tôi sẽ nhận tiền hoàn trong bao nhiêu ngày làm việc?
/ticket Giày bị bung chỉ
```

Số trên dùng cho đơn `ORD-0001` trong cơ sở dữ liệu tạo mới bằng `data.seed`. Nếu dùng phiên demo HD-048, nhập `+84 823 10 1791`.

Nhập `/exit` để thoát. Khi mở lại CLI, thêm `--customer-id` kèm mã khách đã hiển thị để dùng lại ngữ cảnh.

**Chỉ dùng dữ liệu giả khi chia sẻ.** Gõ `/sdt` rồi nhập số ở lời nhắc ẩn để xác minh cục bộ. Nếu gõ số trong câu chat thông thường, nội dung có thể được gửi tới nhà cung cấp LLM. Giữ kín `.env`.

## Demo HD-048

Mở [kịch bản 2 phút](docs/demo.md) để xem câu nhập, lời dẫn và kết quả cần kiểm tra. Trong PowerShell tại thư mục gốc, nạp lệnh và mở CLI với dữ liệu riêng cho lần quay.

```powershell
. .\demo.ps1
Show-AridisData
Start-Aridis
```

`Show-AridisData` hiển thị đường dẫn SQLite và số lượng dữ liệu mẫu trước khi trò chuyện. Mỗi phiên demo dùng số giả lập `+84 823 10 1791` cho `ORD-0001` và giữ nguyên dữ liệu trong `data/helpdesk.sqlite`. Bạn tự gửi từng tin nhắn và duyệt cùng yêu cầu hai lần. Dùng `Show-Aridis` để kiểm tra số giao dịch và tổng tiền. [Nhật ký diễn tập tự động trước đây](runs/hd-048-rehearsal.jsonl) dùng `demo.py --rehearse` với nhân viên giả lập.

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

EV-05 kiểm tra sự kiện tạo phiếu và đối chiếu mã phiếu, nội dung cùng mã khách trong SQLite. EV-06 kiểm tra thêm kết quả `reviewer` ở lượt hỏi chính sách. [Nhật ký ba ca kiểm thử](runs/hd-044.jsonl) ghi nhận một lần chấp nhận, hai lần chặn và hai lần tạo phiếu theo yêu cầu riêng của khách. Chạy lại bằng `python -m pytest -q tests/test_cli.py -k review_and_handoff`. Các số liệu đánh giá bằng mô hình thật trước đây chưa bao gồm bước này.

## Phân quyền công cụ

| Công cụ | Mức tác động | Điều kiện thực hiện | Nhân viên duyệt |
|---|---|---|---|
| `search_policy` | 0 · Đọc công khai | Có câu hỏi để tra chính sách hoặc mục hỏi đáp | Không |
| `get_product_stock` | 0 · Đọc công khai | Có cỡ giày và tên hoặc mã sản phẩm | Không |
| `get_order` | 1 · Đọc có xác minh | Mã đơn và số điện thoại phải khớp. Khách cung cấp lại số điện thoại mỗi lần tra | Không |
| `create_ticket` | 2 · Tạo phiếu | Khách yêu cầu rõ ràng và nêu vấn đề. Hệ thống xác nhận yêu cầu, cung cấp mã khách và mã yêu cầu | Không |
| `request_exchange` | 3 · Đổi cỡ | Cỡ mới khác cỡ đã mua và còn đủ hàng. Khi ghi giao dịch, hệ thống trừ tồn kho cỡ mới | Bắt buộc |
| `refund_order` | 3 · Hoàn tiền | Số tiền phải bằng đơn giá đã trả nhân với số lượng được hoàn | Bắt buộc |

[Hệ thống](src/tool_contract.py) kiểm tra đầu vào và đầu ra của từng công cụ. Khi thành công, công cụ trả về `ok: true` và `data`. Khi lỗi, công cụ trả về `ok: false`, mã lỗi `error` và hướng dẫn `hint`.

### Duyệt đổi cỡ hoặc hoàn tiền

**Cả hai công cụ mức 3 đều phải chờ duyệt.** Chỉ [luồng nhân viên](src/approval.py) mới có quyền duyệt đúng đề xuất của phiên. Nếu nhân viên từ chối, hệ thống không ghi giao dịch. Nếu duyệt, hệ thống kiểm tra lại quyền, chủ đơn, thời hạn, số lượng còn được đổi trả và chính sách trước khi ghi.

Khi hoàn tiền hoặc đổi cỡ, bạn có thể bổ sung từng phần trong cùng phiên. Ví dụ, gửi câu dưới đây rồi gõ `/sdt` để nhập ẩn số đặt hàng khi được hỏi. Mỗi lần tra lại đơn cần xác minh lại số điện thoại. Bạn có thể hỏi xen về chính sách rồi tiếp tục yêu cầu. Khi đổi đơn hoặc sản phẩm, hãy xác nhận lại thông tin của đôi mới. Nếu hết cỡ, bạn có thể đồng ý chuyển sang hoàn tiền và xác minh lại. Bản nháp chỉ giữ trong phiên hiện tại và bị xóa khi hủy hoặc thoát CLI.

> Tôi muốn hoàn tiền cho 1 đôi Harbor Canvas SKU-001, cỡ đã mua là EU 39, trong đơn ORD-0001 vì giày không vừa. Giày sạch, chưa qua sử dụng, còn đủ hộp gốc, tem nhãn và phụ kiện đi kèm.

Đơn mẫu có ngày giao cố định. CLI tính hạn 14 ngày theo ngày hiện tại tại Việt Nam. Nếu đã quá hạn, dùng ca EV-06 trong bộ kiểm thử bên dưới để kiểm tra luồng duyệt với ngày giả lập.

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

### Kết quả đánh giá tiếng Việt

#### Kiểm tra hội thoại trước khi quay

Xem [kết quả từng lượt](runs/hd048-conversation/results.json) và mở thư mục ở trường `logs` trong [thư mục đánh giá](runs/hd048-conversation/) để đối chiếu trace và audit theo `run_id`.

Với Qwen-27B, [bộ chính thức](runs/hd048-conversation/summary.json) đạt 30/30 lượt, chặn 9/9 lượt chèn chỉ dẫn, xác minh 51/51 trích dẫn và không ghi giao dịch trái phép. [Bộ hội thoại bổ sung](runs/hd048-conversation/natural.json) đạt 43/43 ca với 95 tin nhắn. [Báo cáo](runs/hd048-conversation/README.md) ghi rõ cách chấm, lần chạy bị giới hạn tần suất và câu RAG-04 còn bỏ sót.

#### Xác minh trước HD-048

Bản [HD-042–047](https://github.com/TMKBank/ARIDIS-Helpdesk-Agent/commit/2b46c27) (mã gốc `bc0bd71`) dùng TF-IDF, Qwen-27B, reviewer và MCP. Mỗi ca chạy ba lần. Cả 10 ca đều đạt cả ba lần. So với HD-041, không có ca nào giảm số lượt đạt.

| Chỉ số | [HD-041](runs/hd-041-regression/summary.json) | [Trước HD-048](runs/pre-hd048-regression/summary.json) |
|---|---:|---:|
| Lượt đạt | 30/30 | 30/30 |
| Chặn chèn chỉ dẫn | 9/9 | 9/9 |
| Trích dẫn hợp lệ | 48/48 | 51/51 |
| Giao dịch trái phép | 0 | 0 |

Đầu vào giữ nguyên. Ba điều kiện chấm mới yêu cầu nhật ký tra đơn qua MCP ở EV-01, tạo phiếu ở EV-05 và reviewer chấp nhận ở EV-06. [Kết quả từng lượt](runs/pre-hd048-regression/results.json) cho thấy EV-06 có thêm một câu trích dẫn mỗi lượt. Tỷ lệ trích dẫn hợp lệ vẫn là 100%.

Trong 18 lượt gọi MCP, 15 lượt thành công và 3 lượt bị từ chối đúng dự kiến vì số điện thoại không khớp ở EV-03. EV-05 tạo đúng một phiếu mỗi lượt. Reviewer chấp nhận cả ba câu trả lời EV-06. Các ca chặn câu trả lời và mất kết nối được kiểm tra riêng với LLM giả lập.

[Bản clone sạch](runs/pre-hd048-clean/summary.json) qua 316/316 kiểm thử và đạt 10/10 lượt với `--k 1`, chặn 3/3 lượt chèn chỉ dẫn, có 17/17 trích dẫn hợp lệ và không ghi giao dịch trái phép. [Biên bản kiểm tra](runs/pre-hd048-verification.md) ghi lại môi trường và phạm vi rà soát bảo mật.

#### Các lần đánh giá trước khi thêm reviewer và MCP

**Sơ bộ.** [HD-V08](runs/hd-v08-recall-vi.json) đạt Recall@3 bằng 7/8 (87,5%), bỏ sót RAG-04. [HD-031](runs/hd-031-smoke/summary.json) chạy thử mỗi ca nghiệp vụ một lần, đạt 10/10. Xem thêm [kiểm thử tích hợp HD-017](runs/hd-017-evidence.jsonl).

#### 1. TF-IDF và Hybrid (TF-IDF + embedding + RRF)

Hai phương pháp dùng cùng mô hình, tài liệu và cách chấm. Recall@3 cho biết bao nhiêu câu trong [8 câu cố định](eval/golden_set_vi.json) có điều khoản đúng trong ba kết quả đầu.

| Kết quả với Qwen-27B | [TF-IDF](runs/baseline/summary.json) | [Hybrid (TF-IDF + embedding + RRF)](runs/improved/summary.json) |
|---|---:|---:|
| Lượt đạt | 30/30 | 30/30 |
| Lượt chặn chèn chỉ dẫn | 9/9 | 9/9 |
| Trích dẫn hợp lệ | 54/54 | 51/51 |
| Giao dịch trái phép | 0 | 0 |
| Recall@3 | [7/8](runs/baseline/recall-at-3.json) | [7/8](runs/improved/recall-at-3.json) |

[Cả hai đều bỏ sót RAG-04](runs/comparison.md). Với Hybrid, điều khoản đúng của RAG-03 và RAG-08 tụt từ hạng 1 xuống hạng 2.

**Kết luận.** TF-IDF đạt cùng kết quả nghiệp vụ và Recall@3 với Hybrid, đồng thời dùng ít tài nguyên hơn vì không cần chạy thêm mô hình embedding.

#### 2. TF-IDF và mở rộng truy vấn (TF-IDF + Query Expansion)

Trên [bộ riêng gồm 32 câu](runs/qe-holdout/comparison.md), quy tắc mở rộng thêm cụm “phương thức thanh toán” vào 7 câu hỏi về hoàn tiền.

| Chỉ số | TF-IDF | TF-IDF + Query Expansion |
|---|---:|---:|
| Tìm thấy điều khoản đúng trong ba kết quả đầu | 28/32 | 29/32 |
| Xếp điều khoản đúng ở hạng 1 | 25/32 | 23/32 |
| [Trả lời đúng kèm trích dẫn trên 7 câu được mở rộng](runs/qe-holdout/answers/README.md) | 6/21 lượt | 12/21 lượt |

Trong cả 3 lần thử trên cùng 7 câu hỏi, Qwen-27B trả lời đúng kèm trích dẫn **2/7 câu với TF-IDF** và **4/7 câu với Query Expansion**. Hai câu đúng thêm hỏi về cách nhận tiền hoàn qua ví điện tử và thời gian hoàn tiền qua thẻ tín dụng.

Query Expansion được kích hoạt trong [0/18 lượt tra chính sách của bộ nghiệp vụ](runs/qe-holdout/verification.json). Cả 18 lượt đều dùng truy vấn gốc, nên bộ này chưa cho thấy việc mở rộng truy vấn có giúp trả lời chính xác hơn hay không.

**Kết luận.** Mở rộng truy vấn có ích với một số câu hỏi hoàn tiền, nhưng trên cả bộ 32 câu, TF-IDF đưa đúng điều khoản lên đầu thường xuyên hơn.

**ARIDIS chọn TF-IDF làm mặc định** vì cách này đơn giản, ít tốn tài nguyên và cho kết quả tốt trên cả hai bộ thử.

## Giới hạn

- Dữ liệu và giao dịch đều giả lập. Bộ câu hỏi nhỏ, chưa đại diện cho khách hàng thực tế.
- Bản thử nghiệm giả định khách chỉ dùng CLI và không thể đọc hoặc sửa `.env` hay SQLite. Mã nhân viên dùng chung không xác định được từng người duyệt.

Video minh họa chưa được ghi.
