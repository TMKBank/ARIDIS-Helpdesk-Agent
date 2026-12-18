# ARIDIS Helpdesk Agent

ARIDIS is a fictional shoe shop. Its customer support agent is designed to run in a CLI, look up orders and inventory, answer policy questions with citations, and create support tickets. Exchanges and refunds are simulated and require staff approval before any write.

The Python environment, live LLM smoke test, and SQLite seed are verified on Windows. The helpdesk CLI, evaluation suite, and demo video are pending.

- [Assignment and grading rubric (Vietnamese)](docs/bai_project_1_tuan_helpdesk_agent.md)
- [Implementation plan and completion criteria](docs/PLAN.md)
- [Repository instructions for coding agents](AGENTS.md)

## Planned architecture

The CLI accepts messages, checks input, and uses Pydantic to validate the extracted intent. LangGraph routes requests to business tools, policy retrieval, or a staff approval flow. SQLite stores simulated business records, conversation memory, and checkpoints. Traces and audit records use JSONL.

```mermaid
flowchart LR
    CLI["Customer CLI"] --> Router["Input checks, intent extraction, and routing"]
    Router --> Tools["Lookup and ticket tools"]
    Tools --> DB[("SQLite")]
    Router --> RAG["Policy retrieval and citation validation"]
    RAG --> KB["Policies and FAQs"]
    Router --> Approval["Staff approval for exchanges or refunds"]
    Approval -->|Approved and eligibility rechecked| Write["Simulated transaction tool"]
    Approval -->|Rejected| Reply["Report the outcome"]
    Write --> DB
```

## Planned tool permissions

| Tool | Side-effect level | Condition |
| --- | ---: | --- |
| `search_policy` | 0 | Look up public policies or FAQs |
| `get_product_stock` | 0 | Look up stock by product and size |
| `get_order` | 1 | Match the order number and customer verification details |
| `create_ticket` | 2 | Receive an explicit support request from the customer |
| `request_exchange` | 3 | Obtain staff approval and recheck eligibility before writing |
| `refund_order` | 3 | Obtain staff approval and recheck eligibility before writing |

## Windows setup

With Python 3.12 and the Windows Python Install Manager available, run these commands from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

To prepare the local LLM configuration, copy the template and fill in `API_KEY` and `HELPDESK_MODEL` with the credentials and model ID from your provider. If you use an HCMUS FIT gateway key, uncomment `API_BASE_URL` in the local copy.

```powershell
Copy-Item -LiteralPath .env.example -Destination .env -ErrorAction Stop
```

Run the live LLM smoke test after saving your configuration.

```powershell
.\.venv\Scripts\python.exe -m src.llm_smoke
```

The smoke test prints `{"ok":true}` when the provider returns the expected JSON. It exits with code `2` for local configuration errors or `1` for API and response errors. Run `.\.venv\Scripts\python.exe -m pytest -q` from the project root to check the error paths with mocked LLM responses.

### Seed the demo database

```powershell
.\.venv\Scripts\python.exe -m data.seed
```

This creates the ignored local file `data/helpdesk.sqlite` with 20 orders, 10 products, 5 fictional customers, and 30 inventory records. Running the seed command again preserves existing data. Use `--reset` to discard changes to the demo rows and restore the original fixtures.

```powershell
.\.venv\Scripts\python.exe -m data.seed --reset
```

The fixtures use stable IDs and fixed order dates relative to December 18, 2026 so resets reproduce the same data.

## Data and privacy

Use fictional data for demos and tests. The proposed design stores orders, stock, tickets, conversation memory, and checkpoints in local SQLite. When the LLM integration is implemented, document what is sent to the provider and which fields appear in traces and audit records. Review artifacts for secrets and personal data before sharing them.

## Testing and evaluation

| Item | Plan | Status |
| --- | --- | --- |
| Tests | Use pytest to check tools, RAG, the approval flow, and write permissions | Pending implementation |
| Agent evaluation | Run 10 cases at least three times each, including at least three prompt injection cases | Pending first run |
| Retrieval evaluation | Measure Recall@3 on eight questions with reference passages | Pending measurement |
| Regression comparison | Compare baseline and improved runs on the same cases and keep evidence in `runs/` | Pending results |
| Demo video | Show order lookup, a cited policy answer, an approved refund, and a blocked prompt injection in at most three minutes | Pending recording |
