# ARIDIS · Trợ lý hỗ trợ khách hàng

ARIDIS là cửa hàng giày giả lập. Khách có thể tra đơn, hỏi tồn kho, xem chính sách có trích dẫn và tạo phiếu hỗ trợ bằng tiếng Việt có dấu hoặc không dấu. Khi khách muốn đổi cỡ hoặc hoàn tiền, trợ lý kiểm tra điều kiện và chuyển yêu cầu hợp lệ cho nhân viên duyệt.

[Đề bài](docs/bai_project_1_tuan_helpdesk_agent.md) · [Kế hoạch](docs/PLAN.md) · [Quy ước dự án](AGENTS.md)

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
Tra đơn ORD-0001 giúp tôi, số điện thoại +1 (202) 555-0100.
Sau khi được phê duyệt, tôi sẽ nhận tiền hoàn trong bao nhiêu ngày làm việc?
/ticket Giày bị bung chỉ
```

Nhập `/exit` để thoát. Khi mở lại CLI, thêm `--customer-id` kèm mã khách đã hiển thị để dùng lại ngữ cảnh.

**Chỉ dùng dữ liệu giả.** Nhà cung cấp LLM nhận tin nhắn hiện tại, kể cả số điện thoại nếu bạn nhập. Giữ kín `.env`.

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

Thử gửi yêu cầu sau trong CLI khi đơn mẫu còn đủ điều kiện.

> Tôi muốn hoàn tiền cho 1 đôi Harbor Canvas SKU-001, cỡ đã mua là EU 39, trong đơn ORD-0001 vì giày không vừa. Giày sạch, chưa qua sử dụng, còn đủ hộp gốc, tem nhãn và phụ kiện đi kèm. Số điện thoại đã dùng khi đặt hàng là +1 (202) 555-0100.

Đơn mẫu có ngày giao cố định. CLI tính hạn 14 ngày theo ngày hiện tại tại Việt Nam. Nếu đã quá hạn, dùng ca EV-06 trong bộ kiểm thử bên dưới để kiểm tra luồng duyệt với ngày giả lập.

Khi CLI báo chờ duyệt, mở PowerShell tại thư mục dự án. Thay `MA_PHIEN` và `MA_YEU_CAU` bằng hai mã vừa nhận. Nhập mã nhân viên khi được hỏi. Chạy `xem` trước, sau đó chọn **một** trong hai lệnh `duyet` hoặc `tu-choi`.

```powershell
.\.venv\Scripts\python.exe -m src.cli --staff xem --thread-id MA_PHIEN --request-id MA_YEU_CAU
.\.venv\Scripts\python.exe -m src.cli --staff duyet --thread-id MA_PHIEN --request-id MA_YEU_CAU
.\.venv\Scripts\python.exe -m src.cli --staff tu-choi --thread-id MA_PHIEN --request-id MA_YEU_CAU
```

Nếu ghi giao dịch thất bại, thử duyệt lại với cùng hai mã. [Công cụ giao dịch](src/transactions.py) dùng `request_id` để tránh ghi trùng.

## Kiến trúc

[CLI Python](src/cli.py) chuyển đề xuất từ [luồng khách hàng](src/graph.py) sang [luồng phê duyệt](src/approval.py). SQLite lưu trạng thái để nhân viên có thể xử lý sau khi khách thoát.

```mermaid
flowchart TD
    Customer["Khách hàng · CLI"] --> Classify
    subgraph CustomerGraph["LangGraph · Xử lý tin nhắn"]
        Classify["classify_message<br/>Kiểm tra đầu vào, phân loại bằng LLM"] -->|Hợp lệ| Route["route_message<br/>Chọn công cụ theo yêu cầu và ngữ cảnh"]
        Route -->|Đủ thông tin| Tool["run_tool<br/>Gọi công cụ và kiểm tra kết quả"]
        Tool -->|Cần kiểm tra tiếp| Tool
    end
    Classify -->|Bị chặn hoặc lỗi| Reply["CLI trả lời khách"]
    Route -->|Cần hỏi lại| Reply
    Tool -->|Có câu trả lời| Reply
    Tool -->|Có đề xuất| Submit["CLI · submit_proposal"]
    Submit --> Wait
    subgraph ApprovalGraph["LangGraph · Phê duyệt"]
        Wait["await_staff<br/>Tạm dừng và chờ quyết định"] -->|Duyệt| Record["record_transaction<br/>Kiểm tra lại quyền và điều kiện"]
    end
    Wait <--> Checkpoint[("SQLite · trạng thái phiên")]
    Staff["Nhân viên · CLI đã xác thực"] -->|Tiếp tục phiên| Wait
    Wait -->|Từ chối| Stop["Kết thúc, không ghi giao dịch"]
    Record -->|Không hợp lệ| Stop
    Record -->|Đủ điều kiện| DB[("SQLite · giao dịch mô phỏng")]
```

- **Điều phối.** Trợ lý chặn chỉ dẫn độc hại trước khi gọi LLM. Pydantic kiểm tra kết quả phân loại. Nếu sai định dạng, trợ lý thử lại tối đa hai lần. Mỗi yêu cầu có tối đa sáu bước điều phối và gọi công cụ, không lặp liên tiếp cùng thao tác.
- **Dữ liệu.** SQLite lưu đơn, tồn kho, phiếu và ngữ cảnh riêng từng khách. [Bộ truy xuất](src/rag/retriever.py) chọn tối đa ba đoạn từ [tài liệu](data/policies) bằng TF-IDF và độ tương đồng cosine. Trợ lý kiểm tra nội dung và [trích dẫn](src/rag/citations.py), báo rõ khi thiếu căn cứ.
- **[Nhật ký](src/run_log.py).** Trong `runs/local/<run_id>/`, `trace.jsonl` ghi các bước xử lý và `audit.jsonl` ghi từng lần gọi công cụ, kể cả khi lỗi.

## Kiểm thử và đánh giá

Chạy toàn bộ kiểm thử với LLM giả lập hoặc chỉ chạy ca duyệt hoàn tiền EV-06.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q tests/test_cli.py -k "business_eval_cases and EV-06"
```

Nếu pytest báo `WinError 5` ở thư mục tạm trên Windows, chạy lại với thư mục riêng.

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
.\.venv\Scripts\python.exe -m pytest -q --basetemp=".local/pytest-$([guid]::NewGuid())"
```

Để chạy thử [10 ca tiếng Việt](eval/cases.json) với LLM thật, dùng `--k 1`. Đổi thành `--k 3` để chạy mỗi ca ba lần. Bộ đánh giá tự tạo mã nhân viên tạm cho từng lượt và lưu kết quả trong `runs/local/eval/baseline/`.

```powershell
.\.venv\Scripts\python.exe -m eval.run --k 1 --variant baseline
```

### Kết quả đánh giá tiếng Việt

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
