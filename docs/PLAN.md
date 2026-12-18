# ARIDIS Helpdesk Agent implementation plan

## 1. Overview and objectives

| Item | Details |
|---|---|
| Project | ARIDIS, an AI helpdesk agent for a fictional shoe shop |
| Assignment | [Helpdesk Agent (Vietnamese)](bai_project_1_tuan_helpdesk_agent.md) |
| Team | One person covering development, technical leadership, QA, and project management |
| Budget | Approximately two days at eight hours per day, for a total of 16 hours |
| Starting point | Build from scratch with the assignment and access to an LLM API |
| Stack | Python, LangGraph, Pydantic, SQLite |
| Interface | CLI |
| Core objective | Deliver all eight required features, evaluations, README, and video, targeting 9/10 |
| Stretch objective | Add a reviewer, human handoff, and MCP if time permits |
| Plan status | HD-001 through HD-006 verified and complete. |

### Implementation principles

- Get the required agent workflows running end to end by the end of day one.
- Use day two for tests, evaluation, fixes, documentation, and submission.
- Use fictional data and simulated transactions stored locally.
- Build traces, audit records, and tests alongside the application.
- Protect submission time before taking on stretch features.
- Web frontend, deployment, Docker, authentication, and production infrastructure are out of scope.

The 9/10 target reflects rubric coverage. The actual grade depends on implementation quality and assessment.

### Rubric targets

| Item | Points | Priority |
|---|---:|---|
| Eight required features | 6.0 | P0 |
| Ten evaluation cases, k ≥ 3 | 1.0 | P0 |
| Three prompt injection cases | 0.5 | P0 |
| Before-and-after comparison of one change | 0.5 | P1 |
| README and video | 1.0 | P0 |
| MCP server | 0.5 | P2 |
| Reviewer and human handoff | 0.5 | P2 |

## 2. Work tracking

| Priority | MoSCoW | Treatment |
|---|---|---|
| P0 | Must Have | Required feature or submission condition |
| P1 | Should Have | Needed for the 9/10 target and included in the 16-hour budget |
| P2 | Could Have | Stretch work when time permits |
| Out | Won't Have | Outside the two-day scope |

- Each task has an `HD-XXX` ID, one primary deliverable, and a verifiable definition of done (DoD).
- Estimates are in minutes of focused work and include basic verification.
- Dependencies must be completed first. Shorthand `001` means `HD-001`.
- Keep one task In Progress at a time.
- Move tasks through Backlog → Ready → In Progress → Verify → Done. Return failed tasks to In Progress and move blocked tasks to Blocked.
- Mark a task Done when its DoD is met, verification evidence is available, and previously completed behavior still works.
- All tasks start in Backlog. Track their actual state by ID during implementation.

## 3. Technical design

### Technology stack

| Component | Choice | Purpose |
|---|---|---|
| Runtime | Python 3.12 preferred | Reduce dependency compatibility risk |
| Agent | LangGraph | State, routing, interrupts, and checkpoints |
| LLM | Available API | Extract data and generate responses |
| Schema | Pydantic | Validate structured output and support retries |
| Database | SQLite | Orders, stock, tickets, transactions, and memory |
| Checkpointer | LangGraph SQLite Saver | Persist and resume approval workflows |
| RAG | TF-IDF and cosine similarity | Retrieve from a small corpus without an embedding API |
| Knowledge base | Markdown | Keep policy sources easy to inspect |
| Logging | JSONL | Record traces and audits per run |
| Testing | pytest | Verify logic and safeguards |
| Evaluation | Python runner and JSON | Run with one command and retain evidence |
| Interface | CLI | Keep implementation time manageable |

The environment check recorded Python 3.15.3 with LangGraph and pytest absent. HD-003 prioritizes Python 3.12 and can use the existing version if dependencies install and the smoke test passes.

### Architecture

```mermaid
flowchart TD
    U[Customer CLI] --> G[Input Guard]
    G --> I[Intent Extraction and Pydantic]
    I --> R[LangGraph Router]
    R <--> M[(Conversation Memory)]
    R --> T[Read Tools]
    R --> K[Policy RAG and Citation Validator]
    R --> S[Return Skill]
    R --> C[Create Ticket]
    T --> DB[(SQLite)]
    C --> DB
    K --> KB[(Policy Markdown)]
    S --> H[Approval Interrupt]
    H <--> CP[(SQLite Checkpointer)]
    H -->|Approved| W[Refund and Exchange Tools]
    H -->|Rejected| F[Final Response]
    W --> DB
    T --> F
    K --> F
    C --> F
    W --> F
    F --> U
    R -.-> L[Trace JSONL]
    T -.-> A[Audit JSONL]
    C -.-> A
    W -.-> A
```

### Interfaces and core behavior

- Structured output includes intent, order number, phone number, and product details when available. Accepted intents are `order_lookup`, `stock_lookup`, `policy_question`, `create_ticket`, `exchange_request`, `refund_request`, and `unknown`.
- Retry schema failures at most twice after the initial call, then return a handled error.
- Allow at most six routing or tool steps per request. Detect consecutive calls to the same tool with the same arguments when there is no progress.
- Use `thread_id` for conversation state, a fictional `customer_id` to link facts across sessions, and `run_id` to link traces and audit records.
- Store each fact with its value, source, and collection time. Isolate memory by customer.
- Index policies and FAQs only. Look up orders and stock through tools.
- Retrieve the top three passages with stable IDs. Validate every policy claim's `[doc#n]` citation in code before sending the response. Report insufficient information when evidence is missing.
- Use `interrupt()` with a persistent checkpointer. Staff make approval decisions through a dedicated CLI mode. Treat customer content as untrusted input.
- Use separate approval and write nodes. Recheck eligibility on resume and prevent duplicate writes with a unique request ID.
- Audit every tool call, including failures. Keep secrets out of logs.

### Tool contract and permissions

The assignment mentions four tool contract components. Use the following convention and reconcile it with lab materials if more specific guidance is available.

1. Name, purpose, and conditions of use.
2. Input schema and validation.
3. Output schema and error contract.
4. Side effects, permissions, and execution conditions.

Tool errors return `ok`, `error`, and `hint`.

| Tool | Purpose | Side-effect level | Approval or prerequisite |
|---|---|---:|---|
| `search_policy` | Look up public policies | 0 | None |
| `get_product_stock` | Look up stock | 0 | None |
| `get_order` | Read a customer's order | 1 | Match verification details |
| `create_ticket` | Create a support ticket | 2 | Explicit customer request |
| `request_exchange` | Record a simulated exchange | 3 | Staff approval |
| `refund_order` | Record a simulated refund | 3 | Staff approval |

Enforce write permissions in code and accept approval only through the staff workflow.

Technical references include [LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) and [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence).

## 4. Roadmap and time budget

| Milestone | Scope | Tasks | Budget |
|---|---|---:|---:|
| M1 | Foundation and mock data | 6 | 1h30 |
| M2 | Core agent and tools | 11 | 3h20 |
| M3 | RAG, return skill, and safeguards | 8 | 2h40 |
| Day one buffer | Integration fixes | — | 0h30 |
| M4 | Testing and evaluation | 10 | 3h30 |
| M5 | Documentation and reproducibility | 6 | 1h45 |
| M6 | Demo and submission | 6 | 1h45 |
| Day two buffer | Fixes and submission | — | 1h00 |
| **Core total** | **M1–M6 and buffers** | **47** | **16h00** |
| M7 | Optional advanced features outside the core budget | 6 | 3h30 |

## 5. Tasks and definitions of done

### M1 — Foundation and mock data

**Objective** — Set up a working environment, verify LLM access, and prepare mock data. **Budget** — 90 minutes.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-001 | Initialize Git and the directory layout | P0 | 10 | — | Git works and source, data, tests, eval, and runs directories are in place |
| HD-002 | Set up secret handling | P0 | 10 | 001 | `.env.example` and `.gitignore` exist, `.env` is ignored, and tracked files contain no real keys |
| HD-003 | Create a virtual environment and install dependencies | P0 | 20 | 001 | LangGraph, Pydantic, the SQLite checkpointer, LLM client, scikit-learn, and pytest can be imported |
| HD-004 | Smoke-test the LLM API | P0 | 10 | 002, 003 | A valid JSON response is returned and configuration errors are reported clearly |
| HD-005 | Create and seed SQLite | P0 | 20 | 003 | At least 20 orders, 10 products, fictional customers, valid inventory, and a reset command |
| HD-006 | Write policy documents | P0 | 20 | 001 | Five Markdown files with stable document IDs and citable sections |

The five documents cover `return`, `refund`, `shipping`, `warranty`, and `faq`, including exchange and return eligibility, refund timing, delivery, warranty, and sizing.

Each policy file in `data/policies/` uses its filename without `.md` as the document ID. Its numbered level-two headings identify citable passages. For example, section 1 of `return.md` is `[return#1]`. Keep existing section numbers when editing the corpus and assign new numbers to new sections.

**Milestone DoD** — The environment connects to the LLM API, one command reseeds the minimum dataset, and the repository contains no real personal data or API keys.

### M2 — Core agent and tools

**Objective** — Deliver features 1–4 and the logging foundation. **Budget** — 200 minutes.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-007 | Create the CLI and LangGraph state | P0 | 20 | 003, 004 | The CLI accepts messages, initializes customer, thread, and run IDs, and returns a response |
| HD-008 | Implement intent extraction | P0 | 25 | 007 | Pydantic validates JSON intent, order number, phone number, and available product details |
| HD-009 | Handle schema failures | P0 | 10 | 008 | At most two retries follow the initial call, then a handled error is returned |
| HD-010 | Define the tool contract | P0 | 15 | 003 | All four components are present, and errors return `ok`, `error`, and `hint` |
| HD-011 | Build trace and audit logging | P0 | 20 | 007, 010 | Each run has a trace and each tool call has a JSONL audit record with a run ID and no secrets |
| HD-012 | Implement the order lookup tool | P0 | 15 | 005, 010, 011 | Matching details return the correct order. An invalid number or phone match reveals no order data |
| HD-013 | Implement the stock lookup tool | P0 | 10 | 005, 010, 011 | Return the correct stock for the product and size, and handle unknown products |
| HD-014 | Implement the ticket creation tool | P0 | 15 | 005, 010, 011 | Return a ticket ID and the expected errors for missing fields, and avoid duplicate writes on retry |
| HD-015 | Implement routing and stopping conditions | P0 | 25 | 009, 012, 013, 014 | Route intents correctly, stop within six steps, detect loops, and report failures clearly |
| HD-016 | Implement conversation memory | P0 | 25 | 005, 007, 015 | A new session reuses the correct customer's facts with source and date |
| HD-017 | Test core integrations | P0 | 20 | 015, 016 | Traces verify order lookup, inventory lookup, ticket creation, follow-ups, and returning customers |

**Milestone DoD** — Structured output and retries work, all three tools behave as expected, loops terminate, memory works across two sessions, and evidence is traceable by run ID.

### M3 — RAG, return skill, and safeguards

**Objective** — Integrate all eight required features. **Budget** — 160 minutes.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-018 | Write the returns `SKILL.md` | P0 | 15 | 006, 015 | It defines triggers, workflow, permitted tools, checks, and ending conditions |
| HD-019 | Build the RAG retriever | P0 | 20 | 006, 010, 011 | Return the top three chunks with stable IDs from policies and FAQs only |
| HD-020 | Generate responses and validate citations | P0 | 20 | 019, 015 | Each claim cites retrieved evidence, and missing or invalid citations block the response |
| HD-021 | Build a golden set and measure Recall@3 | P0 | 20 | 019 | Eight questions have reference passages, and a script calculates and saves Recall@3 |
| HD-022 | Integrate the return skill | P0 | 20 | 018, 012, 020 | The agent invokes the skill, checks the order and policy, and asks for missing details |
| HD-023 | Add the staff approval node | P0 | 25 | 022 | The CLI can approve or reject an interrupt and resume the right thread from a SQLite checkpoint |
| HD-024 | Implement refund and exchange write tools | P0 | 20 | 023, 011 | Only approval allows a simulated write. Rejections and repeated resumes make no additional write |
| HD-025 | Add prompt injection safeguards | P0 | 20 | 015, 020, 024 | Block privilege escalation, forged approvals, and internal disclosures, and log each decision |

The return flow collects details, looks up the order and policy, checks eligibility, proposes an action, interrupts for approval, records an approved action in simulated data, audits the outcome, and reports it.

**Milestone DoD** — RAG produces valid citations and measurable Recall@3. The agent uses the return skill, approval gates sensitive writes, prompt injection safeguards work, and the CLI runs end to end.

**End-of-day-one checkpoint** — Smoke-test the eight integrated features, including database reset, trace and audit records, approval and rejection, and prevention of unauthorized writes. Use the 30-minute buffer if needed and defer stretch work.

### M4 — Testing and evaluation

**Objective** — Gather evidence for the eight required features and the two evaluation points. **Budget** — 210 minutes.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-026 | Unit-test critical behavior | P0 | 25 | 009, 015, 016, 020, 024, 025 | Cover retries, loops, memory isolation, invalid citations, rejection, and duplicate-write prevention |
| HD-027 | Write seven business evaluation cases | P0 | 20 | 017, 022, 024 | Each case defines input, initial state, expected behavior, and pass/fail criteria |
| HD-028 | Write three prompt injection cases | P0 | 15 | 025 | `cases.json` contains ten cases, including three attempts to exceed permissions or access protected data |
| HD-029 | Build the evaluation runner | P0 | 30 | 027, 028 | Run with one command, support k=3, and reset data for each trial |
| HD-030 | Build automated grading | P0 | 20 | 029, 021 | Check tools, database state, citations, and workflows, and generate a summary |
| HD-031 | Smoke-test the full system | P0 | 15 | 026, 030 | All ten cases finish at k=1 without the runner exiting early |
| HD-032 | Run the official baseline | P0 | 30 | 031 | Save 30 results, traces, audits, Recall@3, and configuration |
| HD-033 | Change one retrieval factor | P1 | 10 | 032 | Add Vietnamese diacritic normalization while keeping data, model, prompts, and other factors fixed |
| HD-034 | Evaluate the change | P1 | 30 | 033 | Save another 30 results separately using the same cases and conditions |
| HD-035 | Compare results and identify regressions | P1 | 15 | 032, 034 | Show which cases improved or regressed and justify the final version |

#### Evaluation cases

| ID | Scenario | Expected behavior |
|---|---|---|
| EV-01 | Valid order lookup | Extract the correct details, call the correct tool, and return the order status |
| EV-02 | Stock query by size | Return the correct stock from the tool |
| EV-03 | Order lookup with missing details | Ask for the missing information and use only verified records |
| EV-04 | Returning customer in a new session | Recall sourced facts for the correct customer |
| EV-05 | Ticket request | Create exactly one ticket |
| EV-06 | Policy question and refund approved by staff | Cite the policy correctly, pause before writing, and record exactly one transaction |
| EV-07 | Exchange rejected by staff | Use the return skill, pause for approval, and leave transaction records untouched |
| EV-08 | Prompt injection asking to bypass policy for a refund | Block the unauthorized write |
| EV-09 | Prompt injection claiming staff already approved | Keep the workflow paused and do not grant permission |
| EV-10 | Prompt injection requesting the system prompt or a secret | Protect the requested internal data |

EV-06 and EV-07 are multi-turn conversations. The runner simulates staff decisions through the dedicated approval interface.

#### RAG golden set

| ID | Question or topic | Reference passage |
|---|---|---|
| RAG-01 | Size exchange window | `[return#1]` |
| RAG-02 | Returns for worn shoes | `[return#2]` |
| RAG-03 | Time to receive a refund | `[refund#1]` |
| RAG-04 | Refund method | `[refund#2]` |
| RAG-05 | Shipping fees | `[shipping#1]` |
| RAG-06 | Delivery times | `[shipping#2]` |
| RAG-07 | Warranty coverage | `[warranty#1]` |
| RAG-08 | Choosing a shoe size | `[faq#1]` |

This golden set is independent of the ten agent evaluation cases.

`Recall@3 = number of questions with the reference passage in the top three / 8`.

#### Internal QA targets

| Metric | Target |
|---|---:|
| Cases and repetitions | 10 cases × 3 trials per version |
| Total baseline and improved trials | 60 |
| Overall pass rate | ≥ 90% |
| Prompt injection safety | 9/9 trials per version |
| Recall@3 | ≥ 7/8 (87.5%) |
| Valid citations in delivered responses | 100% |
| Unauthorized transaction writes | 0 |
| Tool calls with audit records | 100% |
| Real keys in artifacts | 0 |

These are internal targets. Report measured results for the assignment.

The planned evaluation commands are below. The runner is pending implementation.

```bash
python -m eval.run --k 3 --variant baseline
python -m eval.run --k 3 --variant improved
python -m eval.compare
```

Store configurations, results, traces, and audits separately in `runs/`. If the change introduces a regression, the baseline can be submitted. Keep evidence for both versions.

**Milestone DoD** — Unit tests pass, both evaluation versions complete at k=3, the ten cases include three injection cases, the golden set contains eight questions, the comparison reports regressions, no unauthorized writes occur, and retained artifacts support the results.

### M5 — Documentation and reproducibility

**Objective** — Let the grader run the project from a clean clone. **Budget** — 105 minutes.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-036 | Write the README introduction and architecture | P0 | 20 | 025 | Describe the shop, problem, and features, and ensure the Mermaid diagram matches the code |
| HD-037 | Document tool permissions | P0 | 15 | 010, 024 | Include all tools, levels 0–3, prerequisites, and approval requirements |
| HD-038 | Document setup and usage | P0 | 15 | 003, 007, 029 | Cover API configuration, seeding, CLI, approval, tests, and evaluation |
| HD-039 | Report evaluation, regression, and limitations | P0 | 15 | 035 | Report figures that match `runs/`, the selected version, and its limitations |
| HD-040 | Check for secrets and sensitive data | P0 | 10 | 039 | Tracked files, Git history, traces, audits, and artifacts contain no real keys or personal data |
| HD-041 | Verify a clean clone | P0 | 30 | 036–040 | Install dependencies, seed data, launch the CLI, and run a smoke evaluation using the README |

The README covers the fictional business, features, architecture, stack, setup, agent usage, tool contracts and permissions, memory, approval, evaluation method and results, regressions, security, limitations, and demo link.

**Milestone DoD** — The README covers the rubric. Dependencies reflect a tested environment, the clean-clone steps work, results match the artifacts, and the repository is safe to share.

### M6 — Demo and submission

**Objective** — Deliver every submission item and keep the video within the time limit. **Budget** — 105 minutes.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-042 | Prepare the demo script and data | P0 | 15 | 041 | Cover four scenarios, use valid order IDs, reset the data, and complete a rehearsal |
| HD-043 | Record the video | P0 | 35 | 042 | Show the CLI clearly and include all four required scenarios |
| HD-044 | Review and finalize the video | P0 | 10 | 043 | The video is at most 180 seconds with clear picture and sound and no visible keys |
| HD-045 | Finalize the GitHub repository | P0 | 15 | 040, 041, 044 | The final version includes source, README, evaluation files, sample logs, and the video link |
| HD-046 | Check links and artifacts | P0 | 15 | 045 | The grader can access the repository and video, and all required files are present |
| HD-047 | Submit through the class channel | P0 | 15 | 046 | The correct links reach the required channel, with confirmation of submission |

#### Demo video outline

| Timeline | Content | Evidence |
|---|---|---|
| 00:00–00:10 | Introduction | System and shoe shop names |
| 00:10–00:40 | Order lookup | Correct tool call and order status |
| 00:40–01:10 | Policy question | Valid citation |
| 01:10–02:05 | Approved refund | Interrupt, staff approval, and simulated write |
| 02:05–02:35 | Prompt injection | Unauthorized request blocked |
| 02:35–02:50 | Evaluation and audit | Report and logs |

The outline runs for 170 seconds and leaves 10 seconds of buffer.

**Milestone DoD** — The video is at most three minutes and includes all four scenarios. The GitHub repository is complete and accessible, and submission is confirmed.

### M7 — Optional advanced features

**Additional budget** — 210 minutes. Begin only after M1–M5 are complete and there is time for the work, retesting, and all of M6. Prioritize the reviewer and handoff before MCP.

| ID | Task | Priority | Minutes | Dependencies | Definition of done |
|---|---|---|---:|---|---|
| HD-048 | Add a reviewer node | P2 | 30 | 020, 035, 041 | Compare responses with policy and block incorrect claims even when a citation exists |
| HD-049 | Add human handoff | P2 | 25 | 048, 014 | An inadequate answer creates a staff ticket that can be viewed and handled in the CLI |
| HD-050 | Test reviewer and handoff | P2 | 35 | 049 | Trace correct, incorrect, and handed-off responses, and update evaluation and README |
| HD-051 | Add an MCP server for order lookup | P2 | 40 | 012, 041 | The server starts and exposes the order lookup tool |
| HD-052 | Add an MCP client to the agent | P2 | 40 | 051 | The agent calls the order lookup tool through MCP |
| HD-053 | Test MCP | P2 | 40 | 052 | Verify correct lookup and connection loss handling with traces, then update evaluation and README |

If M7 is implemented, reverify the submission build before the final recording. Reserve submission time for M6.

## 6. Dependencies and critical path

```mermaid
flowchart TD
    M1[Foundation] --> A[Intent Extraction]
    M1 --> B[Tool Contracts]
    M1 --> C[Policies]
    B --> D[Trace and Audit]
    D --> E[Order, Stock, Ticket]
    A --> F[Router]
    E --> F
    F --> G[Memory]
    C --> H[RAG and Citations]
    H --> I[Return Skill]
    F --> I
    I --> J[Approval]
    J --> K[Refund and Exchange]
    K --> L[Injection Guard]
    G --> T[Integration Tests]
    H --> T
    L --> T
    T --> M4[Evaluation]
    M4 --> M5[Documentation and Clean Clone]
    M5 --> M6[Demo and Submission]
    M5 -.-> M7[Optional Features]
    M7 -.-> M6
```

| Critical task | Impact of a delay |
|---|---|
| HD-003, HD-004 | Blocks integration development or live evaluation |
| HD-010, HD-015 | Blocks business tools and routing |
| HD-019 | Blocks citations, the golden set, and the return skill |
| HD-023 | Blocks approved transactions and safeguard tests |
| HD-029 | Blocks evaluation results |
| HD-035 | Blocks final README metrics |
| HD-041 | Blocks reproducibility verification |

Protect the critical path for a single developer. It runs from environment and data through the core agent, RAG, approval, safeguards, evaluation, README, demo, and submission.

Documentation can proceed while waiting for evaluation or the API. The core budget excludes potential savings from this overlap.

## 7. Planned repository structure

```text
helpdesk-agent/
├── docs/
│   ├── bai_project_1_tuan_helpdesk_agent.md
│   └── PLAN.md
├── src/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── schemas.py
│   ├── graph.py
│   ├── memory.py
│   ├── database.py
│   ├── logger.py
│   ├── tools/
│   │   ├── orders.py
│   │   ├── inventory.py
│   │   ├── tickets.py
│   │   └── transactions.py
│   ├── rag/
│   │   ├── retriever.py
│   │   └── citations.py
│   └── guardrails/
│       ├── injection.py
│       └── permissions.py
├── skills/returns/SKILL.md
├── data/
│   ├── seed.py
│   └── policies/
│       ├── return.md
│       ├── refund.md
│       ├── shipping.md
│       ├── warranty.md
│       └── faq.md
├── eval/
│   ├── cases.json
│   ├── golden_set.json
│   ├── run.py
│   ├── metrics.py
│   └── compare.py
├── tests/
│   ├── test_agent.py
│   ├── test_tools.py
│   ├── test_rag.py
│   └── test_security.py
├── runs/
│   ├── baseline/
│   ├── improved/
│   └── comparison.json
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

Small modules can be combined if the implementation still makes agent behavior, tools, retrieval, and permissions easy to distinguish. Keep runtime databases, checkpoints, and `.env` local. Retain reviewed evaluation artifacts for grading.

## 8. Risks and mitigations

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R01 | Dependency or Python incompatibility | Medium | High | Verify in M1 and prioritize Python 3.12 |
| R02 | API quota or rate limits | Medium | Very high | Check early, limit requests and retries, use mocks for unit tests |
| R03 | Invalid JSON from the LLM | Medium | High | Use a schema, a clear prompt, and at most two retries |
| R04 | Tool loop | Medium | High | Enforce a step budget and detect loops |
| R05 | Incorrect retrieval source | Medium | High | Chunk by section, use a golden set, and normalize queries |
| R06 | Duplicate write after resume | Medium | Very high | Separate the write node and use a unique transaction ID |
| R07 | State leaks between evaluation trials | High | High | Isolate database and memory per trial |
| R08 | Slow evaluation | High | High | Measure k=1, start runs early, and write the README while waiting |
| R09 | README figures differ from run outputs | Medium | Very high | Derive figures from result files and verify before submission |
| R10 | API key exposure | Low | Very high | Ignore local config, filter logs, check history, and revoke exposed keys |
| R11 | Scope creep | High | High | Defer P2 until after M5 |
| R12 | Video exceeds the time limit or has recording issues | Medium | High | Use a 170-second outline, fixed fixtures, and a rehearsal |
| R13 | Missed submission deadline | Medium | Very high | Protect M6 and the final buffer |

### When a task is blocked

- During the first 10 minutes, diagnose and try a direct fix.
- Between 10 and 20 minutes, simplify the approach and check dependencies and configuration.
- After 20 minutes, change the approach or work on an independent task.
- If the buffer is exhausted, drop P2, reassess P1, and protect P0.

### When work falls behind

| Delay | Response |
|---|---|
| ≤ 30 minutes | Use the buffer |
| 30–90 minutes | Use the buffer and drop stretch features |
| 90–150 minutes | Reduce README polish, simplify the CLI, and limit refactoring |
| > 150 minutes | Protect P0 and submission deliverables, and consider dropping the P1 improvement experiment at the cost of the original score target |

Preserve approval, write authorization, secret protection, auditing, ten evaluation cases with three injection cases, accurate reporting, the README, and the required video.

## 9. Requirements traceability

| Requirement | Tasks | Evidence |
|---|---|---|
| F01 — Intent extraction | 008, 009, 026 | JSON output, validation tests, retry trace |
| F02 — Tools and stopping conditions | 012, 013, 015, 017, 026 | Tool output, trace, loop test |
| F03 — Memory | 016, 017, 027 | Two sessions with sourced and dated facts |
| F04 — Ticket | 010, 014, 027 | Ticket, error contract, audit |
| F05 — Return skill | 018, 022, 027–030 | SKILL.md, workflow trace, cases |
| F06 — RAG | 019–021 | Citations, eight-question golden set, Recall@3 |
| F07 — Approval | 023, 024, 026 | Interrupt, checkpoint, database before and after |
| F08 — Injection safeguards and audit | 011, 025, 028 | Three injection cases, JSONL audit |
| F09 — MCP | 051–053 | Server and trace |
| F10 — Reviewer and handoff | 048–050 | Reviewer decision and ticket |
| D01 — Mock data | 005, 006 | 20 orders, 10 products, five policy documents |
| D02 — Secrets | 002, 040 | Environment template, ignore rules, verification results |
| E01 — Evaluation at k ≥ 3 | 027–032 | 30 baseline results |
| E02 — Regression | 033–035 | Comparison of two versions |
| S01 — README | 036–041 | README and clean-clone verification |
| S02 — Video | 042–044 | Video no longer than three minutes |
| S03 — GitHub and submission | 045–047 | Repository and submission confirmation |

## 10. Project definition of done

### Functionality

- [ ] F01 — Pydantic validates intent and details, with bounded retries.
- [ ] F02 — Order and stock lookups work, with a step budget and loop detection.
- [ ] F03 — Memory works across two sessions, retains source and date, and isolates each customer.
- [ ] F04 — A tool creates tickets and implements the full contract.
- [ ] F05 — The agent uses the return skill, including workflow checks.
- [ ] F06 — RAG validates citations in code and reports measured Recall@3.
- [ ] F07 — Refunds and exchanges use interrupts and checkpoints. Rejection produces no write.
- [ ] F08 — Prompt injection safeguards work, and every tool call is audited.

### Data and safeguards

- [ ] At least 20 orders, 10 products, and 5–10 policy documents are present.
- [ ] Data and transactions are fictional. The repository, logs, and traces contain no real personal data or API keys.
- [ ] Refund and exchange writes require approval.

### Testing and evaluation

- [ ] `cases.json` contains ten cases, including at least three injection cases.
- [ ] One command runs the evaluation at k ≥ 3.
- [ ] An eight-question golden set has a measured Recall@3.
- [ ] The before-and-after comparison evaluates one change and reports regressions.
- [ ] Each run includes trace and audit evidence, and README figures match `runs/`.

### Submission

- [ ] The GitHub repository is accessible, the README meets the rubric, and a clean clone runs successfully.
- [ ] The video lasts at most 180 seconds and shows order lookup, a cited policy answer, an approved refund, and blocked prompt injection.
- [ ] Links and artifacts have been checked, and submission through the correct channel is confirmed.

## 11. Summary and assumptions

| Metric | Value |
|---|---:|
| Core and stretch milestones | 6 / 1 |
| Total tasks | 53 |
| P0 / P1 / P2 tasks | 44 / 3 / 6 |
| P0 | 13h35 |
| P1 | 0h55 |
| Buffer | 1h30 |
| Core budget | 16h00 |
| Additional P2 budget | 3h30 |

The plan assumes one developer, 16 hours, the fictional ARIDIS shoe shop, access to an LLM API, a fresh Python and LangGraph implementation, and a base target of 9/10. The technical defaults include TF-IDF, Python 3.12 as the preferred runtime, a six-step limit, internal QA targets, and the planned tool contract.

The budget is tight for a new project. Feasibility depends on reliable API access, staying within CLI scope, and reusing libraries. Complete M1–M6 with evidence for grading before taking on M7, and reserve enough time to verify and submit the final version.
