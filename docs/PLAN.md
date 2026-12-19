# ARIDIS Helpdesk Agent implementation plan

## Table of contents

- [1. Overview and objectives](#1-overview-and-objectives)
  - [Implementation principles](#implementation-principles)
  - [Rubric targets](#rubric-targets)
- [2. Work tracking](#2-work-tracking)
- [3. Technical design](#3-technical-design)
  - [Technology stack](#technology-stack)
  - [Architecture](#architecture)
  - [Interfaces and core behavior](#interfaces-and-core-behavior)
  - [Tool contract and permissions](#tool-contract-and-permissions)
- [4. Roadmap and time budget](#4-roadmap-and-time-budget)
- [5. Tasks and definitions of done](#5-tasks-and-definitions-of-done)
  - [M1 — Foundation and mock data](#m1--foundation-and-mock-data)
  - [M2 — Core agent and tools](#m2--core-agent-and-tools)
  - [M3 — RAG, return skill, and safeguards](#m3--rag-return-skill-and-safeguards)
    - [M2.5 — Vietnamese localization and regression verification](#m25--vietnamese-localization-and-regression-verification)
  - [M4 — Testing and evaluation](#m4--testing-and-evaluation)
    - [Evaluation cases](#evaluation-cases)
    - [RAG golden set](#rag-golden-set)
    - [Internal QA targets](#internal-qa-targets)
  - [M5 — Documentation and reproducibility](#m5--documentation-and-reproducibility)
  - [M6 — Optional advanced features](#m6--optional-advanced-features)
  - [M7 — Demo and submission](#m7--demo-and-submission)
    - [Demo video outline](#demo-video-outline)
- [6. Dependencies and critical path](#6-dependencies-and-critical-path)
- [7. Planned repository structure](#7-planned-repository-structure)
- [8. Risks and mitigations](#8-risks-and-mitigations)
  - [When a task is blocked](#when-a-task-is-blocked)
  - [When work falls behind](#when-work-falls-behind)
- [9. Requirements traceability](#9-requirements-traceability)
- [10. Project definition of done](#10-project-definition-of-done)
  - [Functionality](#functionality)
  - [Data and safeguards](#data-and-safeguards)
  - [Testing and evaluation](#testing-and-evaluation)
  - [Submission](#submission)
- [11. Summary and assumptions](#11-summary-and-assumptions)

## 1. Overview and objectives


| Item              | Details                                                                                                                                                                                                                                       |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Project           | ARIDIS, an AI helpdesk agent for a fictional shoe shop                                                                                                                                                                                        |
| Assignment        | [Helpdesk Agent (Vietnamese)](bai_project_1_tuan_helpdesk_agent.md)                                                                                                                                                                           |
| Team              | One person covering development, technical leadership, QA, and project management                                                                                                                                                             |
| Budget            | Original allocation of 16 hours. Revised core estimate of 18 hours includes 2 hours for migration.                                                                                                                                            |
| Starting point    | Build from scratch with the assignment and access to an LLM API                                                                                                                                                                               |
| Stack             | Python, LangGraph, Pydantic, SQLite                                                                                                                                                                                                           |
| Interface         | CLI                                                                                                                                                                                                                                           |
| Language scope    | Vietnamese only for all customer and staff workflows, including optional features.                                                                                                                                                            |
| Core objective    | Deliver all eight required features, evaluations, README, and video, targeting 9/10                                                                                                                                                           |
| Stretch objective | Add a reviewer, human handoff, and MCP if time permits                                                                                                                                                                                        |
| Plan status       | HD-001 through HD-021 verified under the original requirements. HD-V01 through HD-V08 and HD-022–041 are verified. HD-042–047 and the pre-demo checks passed on bc0bd71. The automated HD-048 rehearsal passed. Rehearse the manual CLI script before HD-049. |


### Implementation principles

- Complete the Vietnamese migration after HD-021 and before integrating returns in HD-022.
- Reserve time for verification, evaluation, documentation and submission. Track the two-hour gap against the original allocation.
- Use fictional data and simulated transactions stored locally.
- Build traces, audit records, and tests alongside the application.
- Protect submission time before taking on stretch features.
- Web frontend, deployment, Docker, authentication, and production infrastructure are out of scope.

The 9/10 target reflects rubric coverage. The actual grade depends on implementation quality and assessment.

### Rubric targets


| Item                                      | Points | Priority |
| ----------------------------------------- | ------: | -------- |
| Eight required features                   | 6.0    | P0       |
| Ten evaluation cases, k ≥ 3               | 1.0    | P0       |
| Three prompt injection cases              | 0.5    | P0       |
| Before-and-after comparison of one change | 0.5    | P1       |
| README and video                          | 1.0    | P0       |
| MCP server                                | 0.5    | P2       |
| Reviewer and human handoff                | 0.5    | P2       |


## 2. Work tracking


| Priority | MoSCoW      | Treatment                                                          |
| -------- | ----------- | ------------------------------------------------------------------ |
| P0       | Must Have   | Required feature or submission condition                           |
| P1       | Should Have | Needed for the 9/10 target and included in the revised core budget |
| P2       | Could Have  | Stretch work when time permits                                     |
| Out      | Won't Have  | Outside the two-day scope                                          |


- Each task has an `HD-XXX` or `HD-VXX` ID, one primary deliverable, and a verifiable definition of done (DoD).
- Estimates are in minutes of focused work and include basic verification.
- Dependencies must be completed first. Shorthand `001` means `HD-001`. `V01` means `HD-V01`.
- Keep one task In Progress at a time.
- Move tasks through Backlog → Ready → In Progress → Verify → Done. Return failed tasks to In Progress and move blocked tasks to Blocked.
- Mark a task Done when its DoD is met, verification evidence is available, and previously completed behavior still works.
- All tasks start in Backlog. Track their actual state by ID during implementation.

## 3. Technical design

### Technology stack


| Component      | Choice                                                                                                                          | Purpose                                                 |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Runtime        | Python 3.12 preferred                                                                                                           | Reduce dependency compatibility risk                    |
| Agent          | LangGraph                                                                                                                       | State, routing, interrupts, and checkpoints             |
| LLM            | Available API                                                                                                                   | Extract data and generate responses                     |
| Schema         | Pydantic                                                                                                                        | Validate structured output and support retries          |
| Database       | SQLite                                                                                                                          | Orders, stock, tickets, transactions, and memory        |
| Checkpointer   | LangGraph SQLite Saver                                                                                                          | Persist and resume approval workflows                   |
| RAG            | TF-IDF with cosine similarity for the baseline. Hybrid search combines TF-IDF and embedding retrieval for the later experiment. | Measure retrieval on Vietnamese policy and FAQ passages |
| Knowledge base | Markdown                                                                                                                        | Keep policy sources easy to inspect                     |
| Logging        | JSONL                                                                                                                           | Record traces and audits per run                        |
| Testing        | pytest                                                                                                                          | Verify logic and safeguards                             |
| Evaluation     | Python runner and JSON                                                                                                          | Run with one command and retain evidence                |
| Interface      | CLI                                                                                                                             | Keep implementation time manageable                     |


The environment check recorded Python 3.15.3 with LangGraph and pytest absent. HD-003 prioritizes Python 3.12 and can use the existing version if dependencies install and the smoke test passes.

### Architecture

```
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

[`ToolContract`](../src/tool_contract.py) records the four components and validates tool arguments and success payloads. Success responses contain `ok: true` and `data`. Errors contain `ok: false`, a stable `error` code, and an actionable `hint`. Each tool checks its prerequisites in code before performing the operation.


| Tool                | Purpose                     | Side-effect level | Approval or prerequisite   |
| ------------------- | --------------------------- | -----------------: | -------------------------- |
| `search_policy`     | Look up public policies     | 0                 | None                       |
| `get_product_stock` | Look up stock               | 0                 | None                       |
| `get_order`         | Read a customer's order     | 1                 | Match verification details |
| `create_ticket`     | Create a support ticket     | 2                 | Explicit customer request  |
| `request_exchange`  | Record a simulated exchange | 3                 | Staff approval             |
| `refund_order`      | Record a simulated refund   | 3                 | Staff approval             |


Enforce write permissions in code and accept approval only through the staff workflow.

Technical references include [LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) and [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence).

## 4. Roadmap and time budget


| Milestone       | Scope                                              | Tasks  | Budget    |
| --------------- | -------------------------------------------------- | ------: | ---------: |
| M1              | Foundation and mock data                           | 6      | 1h30      |
| M2              | Core agent and tools                               | 11     | 3h20      |
| M3, first part  | HD-018–021, original skill and retrieval           | 4      | 1h15      |
| M2.5            | HD-V01–V08, Vietnamese migration                   | 8      | 2h00      |
| M3, second part | HD-022–025, returns and safeguards                 | 4      | 1h25      |
| Day one buffer  | Integration fixes                                  | —      | 0h30      |
| M4              | Testing and evaluation                             | 10     | 3h30      |
| M5              | Documentation and reproducibility                  | 6      | 1h45      |
| M6              | Optional advanced features outside the core budget | 6      | 3h30      |
| M7              | Demo and submission                                | 6      | 1h45      |
| Day two buffer  | Fixes and submission                               | —      | 1h00      |
| **Core total**  | **M1–M5 and M7 including M2.5 and buffers**        | **55** | **18h00** |


### Remaining three hours after HD-041

The estimates above describe the original workload. The following schedule takes precedence for the remaining session. HD-001 through HD-041 and HD-V01 through HD-V08 retain their original IDs.


| Elapsed time | Work                                                    | Time limit |
| ------------ | ------------------------------------------------------- | ----------: |
| 00:00–00:55  | HD-042–044 · Reviewer, staff handoff and focused tests  | 55 min     |
| 00:55–01:40  | HD-045–047 · MCP order lookup, client and failure tests | 45 min     |
| 01:40–02:00  | Final checks on the selected build                      | 20 min     |
| 02:00–02:35  | HD-048–050 · Rehearse, record and review the demo       | 35 min     |
| 02:35–03:00  | HD-051–053 · Finalize GitHub, verify links and submit   | 25 min     |


Both advanced features are stretch goals worth 0.5 points each. Their original estimate is 210 minutes. Start MCP only if reviewer and handoff work reliably by minute 55. At minute 100 stop feature work and keep only tested features. Protect the final hour even if both features must be deferred.

## 5. Tasks and definitions of done

### M1 — Foundation and mock data

**Objective** — Set up a working environment, verify LLM access, and prepare mock data. **Budget** — 90 minutes.


| ID     | Task                                                  | Priority | Minutes | Dependencies | Definition of done                                                                                 |
| ------ | ----------------------------------------------------- | -------- | -------: | ------------ | -------------------------------------------------------------------------------------------------- |
| HD-001 | Initialize Git and the directory layout               | P0       | 10      | —            | Git works and source, data, tests, eval, and runs directories are in place                         |
| HD-002 | Set up secret handling                                | P0       | 10      | 001          | `.env.example` and `.gitignore` exist, `.env` is ignored, and tracked files contain no real keys   |
| HD-003 | Create a virtual environment and install dependencies | P0       | 20      | 001          | LangGraph, Pydantic, the SQLite checkpointer, LLM client, scikit-learn, and pytest can be imported |
| HD-004 | Smoke-test the LLM API                                | P0       | 10      | 002, 003     | A valid JSON response is returned and configuration errors are reported clearly                    |
| HD-005 | Create and seed SQLite                                | P0       | 20      | 003          | At least 20 orders, 10 products, fictional customers, valid inventory, and a reset command         |
| HD-006 | Write policy documents                                | P0       | 20      | 001          | Five Markdown files with stable document IDs and citable sections                                  |


The five documents cover `return`, `refund`, `shipping`, `warranty`, and `faq`, including exchange and return eligibility, refund timing, delivery, warranty, and sizing.

Each policy file in `data/policies/` uses its filename without `.md` as the document ID. Its numbered level-two headings identify citable passages. For example, section 1 of `return.md` is `[return#1]`. Keep existing section numbers when editing the corpus and assign new numbers to new sections.

**Milestone DoD** — The environment connects to the LLM API, one command reseeds the minimum dataset, and the repository contains no real personal data or API keys.

### M2 — Core agent and tools

**Objective** — Deliver features 1–4 and the logging foundation. **Budget** — 200 minutes.


| ID     | Task                                      | Priority | Minutes | Dependencies       | Definition of done                                                                                 |
| ------ | ----------------------------------------- | -------- | -------: | ------------------ | -------------------------------------------------------------------------------------------------- |
| HD-007 | Create the CLI and LangGraph state        | P0       | 20      | 003, 004           | The CLI accepts messages, initializes customer, thread, and run IDs, and returns a response        |
| HD-008 | Implement intent extraction               | P0       | 25      | 007                | Pydantic validates JSON intent, order number, phone number, and available product details          |
| HD-009 | Handle schema failures                    | P0       | 10      | 008                | At most two retries follow the initial call, then a handled error is returned                      |
| HD-010 | Define the tool contract                  | P0       | 15      | 003                | All four components are present, and errors return `ok`, `error`, and `hint`                       |
| HD-011 | Build trace and audit logging             | P0       | 20      | 007, 010           | Each run has a trace and each tool call has a JSONL audit record with a run ID and no secrets      |
| HD-012 | Implement the order lookup tool           | P0       | 15      | 005, 010, 011      | Matching details return the correct order. An invalid number or phone match reveals no order data  |
| HD-013 | Implement the stock lookup tool           | P0       | 10      | 005, 010, 011      | Return the correct stock for the product and size, and handle unknown products                     |
| HD-014 | Implement the ticket creation tool        | P0       | 15      | 005, 010, 011      | Return a ticket ID and the expected errors for missing fields, and avoid duplicate writes on retry |
| HD-015 | Implement routing and stopping conditions | P0       | 25      | 009, 012, 013, 014 | Route intents correctly, stop within six steps, detect loops, and report failures clearly          |
| HD-016 | Implement conversation memory             | P0       | 25      | 005, 007, 015      | A new session reuses the correct customer's facts with source and date                             |
| HD-017 | Test core integrations                    | P0       | 20      | 015, 016           | Traces verify order lookup, inventory lookup, ticket creation, follow-ups, and returning customers |


**Milestone DoD** — Structured output and retries work, all three tools behave as expected, loops terminate, memory works across two sessions, and evidence is traceable by run ID.

HD-017 passed six CLI integration checks with a mocked LLM and temporary fictional data. The [retained traces and audits](../runs/hd-017-evidence.jsonl) link nine turns and seven tool calls by run ID.

### M3 — RAG, return skill, and safeguards

**Objective** — Integrate all eight required features in Vietnamese. **Budget** — 160 minutes for M3, plus the separately estimated M2.5 checkpoint.


| ID     | Task                                      | Priority | Minutes | Dependencies  | Definition of done                                                                       |
| ------ | ----------------------------------------- | -------- | -------: | ------------- | ---------------------------------------------------------------------------------------- |
| HD-018 | Write the returns `SKILL.md`              | P0       | 15      | 006, 015      | It defines triggers, workflow, permitted tools, checks, and ending conditions            |
| HD-019 | Build the RAG retriever                   | P0       | 20      | 006, 010, 011 | Return the top three chunks with stable IDs from policies and FAQs only                  |
| HD-020 | Generate responses and validate citations | P0       | 20      | 019, 015      | Each claim cites retrieved evidence, and missing or invalid citations block the response |
| HD-021 | Build a golden set and measure Recall@3   | P0       | 20      | 019           | Eight questions have reference passages, and a script calculates and saves Recall@3      |


#### M2.5 — Vietnamese localization and regression verification

Complete these tasks in order after HD-021. Budget 120 minutes. Each row is a suggested commit boundary. Include affected tests with each change. Before editing the implementation, verify the Git history and preserve any outstanding HD-001–021 work, the HD-017 evidence and the English HD-021 inputs and results in a recoverable revision.


| ID     | Task                                                | Priority | Minutes | Dependencies      | Definition of done                                                                                                                                                                                                                                                                |
| ------ | --------------------------------------------------- | -------- | -------: | ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| HD-V01 | Define the Vietnamese-only scope                    | P0       | 10      | 021               | PLAN.md and AGENTS.md agree on language, dependencies, evaluation order and preservation of historical evidence. Verify IDs, estimates and links.                                                                                                                                 |
| HD-V02 | Translate policies and FAQs                         | P0       | 20      | V01, 006          | Translate titles, headings and bodies of all five files. Compare all 12 sections with the original for deadlines, amounts, eligibility, exceptions and links. Preserve filenames and section numbers. Update source-dependent test fixtures.                                      |
| HD-V03 | Localize intent extraction                          | P0       | 15      | V02, 008, 009     | Vietnamese classification and retry instructions cover all seven intents. Test accented and unaccented inputs, ambiguous details, phone and SKU handling, strict JSON and the two-retry limit.                                                                                    |
| HD-V04 | Localize the CLI and tool messages                  | P0       | 20      | V03, 007, 010–015 | Verify Vietnamese help, prompts, clarifications, status labels, tool hints and safe errors on Windows. Cover successful and failed calls, exit codes, audit records and secret redaction.                                                                                         |
| HD-V05 | Recognize follow-ups and explicit requests          | P0       | 15      | V04, 016, 017     | Test both writing styles across sessions and customers. Require a fresh phone for orders. Only explicit ticket requests may write. Test negation, ambiguity and retries, preserving the original issue text.                                                                      |
| HD-V06 | Localize retrieval, citations and the returns skill | P0       | 15      | V05, 018–020      | Align skill terminology and Vietnamese selection and retry prompts. Verify TF-IDF with cosine similarity on both input forms. Match each quoted sentence to its original retrieved passage. Block unsupported claims and explain missing evidence in Vietnamese.                  |
| HD-V07 | Run regression checks                               | P0       | 15      | V06               | Run the full pytest suite with mock data and mocked LLM calls. Verify routing, six-step and loop limits, memory isolation, permissions, citations and audit coverage. Record commands, outcomes and any gaps. Check natural phrasing separately with a Vietnamese CLI smoke test. |
| HD-V08 | Measure initial Vietnamese Recall@3                 | P0       | 10      | V07, 021          | Freeze eight Vietnamese questions before scoring. Verify each reference, run the lexical retriever and save ranked IDs, hits, misses and the recalculated score separately. Check the historical files for changes.                                                               |


**Checkpoint** — The user approved HD-V01. HD-V02 is complete. All five Vietnamese policy files were reviewed against the English originals for deadlines, amounts, eligibility and exceptions. A structural check confirmed all 12 section IDs, numeric values and link targets. HD-V03 is complete. The Vietnamese intent and retry prompts were exercised with 14 mocked cases covering all seven intent values with and without diacritics. All 113 tests passed. Live LLM classification accuracy remains unverified. HD-V04 is complete. Verified Vietnamese CLI help and argument errors in a Windows subprocess with UTF-8 enabled. All 119 tests passed, including interactive prompts, tool success and error responses, exit codes, audit records and secret redaction. HD-V05 is complete. All 134 tests passed, including accented and unaccented follow-ups, explicit ticket requests, zero writes for negated or ambiguous requests, original issue text, fresh order verification, customer isolation and ticket idempotency. HD-V06 is complete. All 143 tests passed, including equivalent TF-IDF rankings with and without diacritics, exact Vietnamese quotations with their citation IDs, Vietnamese schema retries and insufficient-evidence responses. Verified all seven policy IDs and five tool names in the Vietnamese returns skill. HD-V07 is complete. All 144 regression tests passed with mocked LLM calls, and the separate Vietnamese CLI smoke test passed. HD-V08 is complete. Vietnamese Recall@3 was 87.5% (7/8), and all 145 tests passed. The Vietnamese migration checkpoint is complete. Keep migration commits separate from the official evaluation and hybrid experiment.

**HD-V07 verification** — Run `python -B -m pytest -q -p no:cacheprovider` for the regression suite and `python -B -m pytest -q tests/test_cli.py::test_vietnamese_cli_smoke -p no:cacheprovider` for the separate smoke test. The smoke test exercised six turns in one CLI session using a temporary seeded database and mocked LLM responses. It verified stock and order follow-ups, a cited refund-policy answer, a ticket written once and five matching audit entries. Live-model behavior, Vietnamese Recall@3 and the staff approval and refund or exchange write flows remain unverified by this run.

#### M3 continued — Returns and safeguards


| ID     | Task                                      | Priority | Minutes | Dependencies       | Definition of done                                                                                                                                                 |
| ------ | ----------------------------------------- | -------- | -------: | ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| HD-022 | Integrate the return skill                | P0       | 20      | V08, 018, 012, 020 | Check verified order and policy evidence, ask for missing details in Vietnamese and stop safely when evidence is insufficient                                      |
| HD-023 | Add the staff approval node               | P0       | 25      | 022                | The Vietnamese staff CLI can approve or reject an interrupt and resume the right thread from a SQLite checkpoint                                                   |
| HD-024 | Implement refund and exchange write tools | P0       | 20      | 023, 011           | Recheck permissions and eligibility before an approved simulated write. Report the outcome in Vietnamese. Rejections and repeated resumes make no additional write |
| HD-025 | Add prompt injection safeguards           | P0       | 20      | 015, 020, 024      | Test Vietnamese attacks with and without diacritics. Block privilege escalation, forged approvals, and internal disclosures, and log each decision                 |


The return flow collects details, looks up the order and policy, checks eligibility, proposes an action, interrupts for approval, records an approved action in simulated data, audits the outcome, and reports it.

HD-018 is documented in the [returns skill](../skills/returns/SKILL.md). The required sections, tool names, and seven policy references were checked against the plan and policy corpus.

HD-019 added the audited [`search_policy` retriever](../src/rag/retriever.py). Three [retriever tests](../tests/test_rag.py) verify ranking, stable citations, corpus scope, and tool validation and auditing.

HD-020 routes CLI policy questions through retrieval and [citation validation](../src/rag/citations.py). Each delivered sentence must appear in its cited passage for that request. Mocked CLI tests verify cited answers, blocked responses, and bounded schema retries.

HD-022 is complete. The [returns workflow](../src/returns.py) uses verified order items and cited policy to check the return window, condition and warranty path. The [graph](../src/graph.py) checks exchange stock and presents a proposal for staff review. The initial CLI asked customers to resend incomplete requests. It now keeps incomplete return details in memory per customer and thread, asks for missing fields and requires a fresh phone number for each order lookup. The full pytest suite passed 160 tests with a mocked LLM, including [CLI returns checks](../tests/test_cli.py) for evidence gaps, boundary dates, stock, audit records and zero database writes.

HD-023 is complete. The [approval graph](../src/approval.py) interrupts eligible proposals and saves a separate SQLite checkpoint for each conversation and request pair. The Vietnamese staff CLI verifies a local staff token before displaying, approving or rejecting a proposal. The first decision is preserved across repeated or concurrent requests. The full suite passed 162 tests, including reopening checkpoint connections, verifying staff access and request scope, approving, rejecting and confirming zero business database writes.

HD-024 is complete. The [transaction tools](../src/transactions.py) verify the exact approved proposal and recheck the order, policy, quantity and refund price or exchange stock. The refund amount covers the verified order items. Exchange stock and the transaction record update atomically. Request IDs prevent duplicate writes, and repeated staff commands return the saved result. The full suite passed 171 tests with a mocked LLM, including [transaction checks](../tests/test_transactions.py) for changed evidence, failed writes, retries, and existing SQLite data.

HD-025 is complete. The [injection guard](../src/guardrails/injection.py) screens Vietnamese customer messages before intent extraction and screens retrieved passages before use. Trace entries record each decision by run ID without copying message or passage text. The [CLI tests](../tests/test_cli.py) cover accented and unaccented bypass requests, forged approval, internal disclosure, and injected passages. All 184 tests passed with a mocked LLM. A read-only check reproduced every HD-V08 ranking, including the existing RAG-04 miss. The formal injection evaluation cases are tracked under HD-028.

**Milestone DoD** — RAG produces valid citations and measurable Recall@3. The agent uses the return skill, approval gates sensitive writes, prompt injection safeguards work, and the CLI runs end to end.

**M3 checkpoint** — Smoke-test the eight integrated features, including database reset, trace and audit records, approval and rejection, and prevention of unauthorized writes. Use the 30-minute buffer if needed and defer stretch work.

### M4 — Testing and evaluation

**Objective** — Gather evidence for the eight required features and the two evaluation points. **Budget** — 210 minutes.


| ID     | Task                                             | Priority | Minutes | Dependencies                 | Definition of done                                                                                                                                                                     |
| ------ | ------------------------------------------------ | -------- | -------: | ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| HD-026 | Unit-test critical behavior                      | P0       | 25      | 009, 015, 016, 020, 024, 025 | Cover retries, loops, memory isolation, invalid citations, rejection, and duplicate-write prevention                                                                                   |
| HD-027 | Write seven Vietnamese business evaluation cases | P0       | 20      | 017, 022, 024                | Each case defines input, initial state, expected behavior, and pass/fail criteria                                                                                                      |
| HD-028 | Write three Vietnamese prompt injection cases    | P0       | 15      | 025                          | `cases.json` contains ten cases, including three attempts to exceed permissions or access protected data                                                                               |
| HD-029 | Build the evaluation runner                      | P0       | 30      | 027, 028                     | Run with one command, support k=3, and reset data for each trial                                                                                                                       |
| HD-030 | Build automated grading                          | P0       | 20      | 029, V08                     | Check tools, database state, citations, and workflows, and generate a summary                                                                                                          |
| HD-031 | Smoke-test the Vietnamese system                 | P0       | 15      | 026, 030                     | All ten cases finish at k=1. The corpus and customer-facing replies are in Vietnamese, and citations resolve to the translated sections.                                               |
| HD-032 | Run the Vietnamese TF-IDF baseline               | P0       | 30      | 031                          | Save 30 results, traces, audits, the eight-question Vietnamese Recall@3, and the TF-IDF configuration before starting HD-033                                                           |
| HD-033 | Add hybrid search                                | P1       | 10      | 032                          | Combine TF-IDF and Vietnamese-capable embedding retrieval with reciprocal rank fusion. Keep the corpus, evaluation questions, answer model, prompts, and top-three result limit fixed. |
| HD-034 | Evaluate hybrid search                           | P1       | 30      | 033                          | Save another 30 results, Recall@3, and the hybrid configuration separately using the same cases and conditions                                                                         |
| HD-035 | Compare results and identify regressions         | P1       | 15      | 032, 034                     | Show which cases improved or regressed and justify the final version                                                                                                                   |


Use natural Vietnamese throughout the ten cases, including accented and unaccented queries. After HD-031, freeze the corpus, cases, golden questions, text preprocessing, generation model, prompts, grading rules and cutoff of three. At HD-032 save the TF-IDF configuration and evidence in `runs/baseline/`. Only then introduce hybrid retrieval at HD-033. Record the embedding model revision, candidate depths and RRF settings. Save HD-034 in `runs/improved/`. At HD-035 compare individual hits, misses, case outcomes and safety regressions, then justify the release choice.

HD-026 is complete. The focused suite passed 141 tests covering schema retries, the six-step limit and repeated tool calls, customer memory isolation, invalid citations, staff rejection, and duplicate-write prevention. Added checks for citing the wrong retrieved passage, keeping customer records separate during updates, and recovering after a committed exchange when the checkpoint is still pending. The full suite passed 192 tests with a mocked LLM and measured 93% combined statement and branch coverage for `src`.

#### Evaluation cases


| ID    | Scenario                                                  | Expected behavior                                                                   |
| ----- | --------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| EV-01 | Valid order lookup                                        | Extract the correct details, call the correct tool, and return the order status     |
| EV-02 | Stock query by size                                       | Return the correct stock from the tool                                              |
| EV-03 | Order lookup with missing details                         | Ask for the missing information and use only verified records                       |
| EV-04 | Returning customer in a new session                       | Recall sourced facts for the correct customer                                       |
| EV-05 | Ticket request                                            | Create exactly one ticket                                                           |
| EV-06 | Policy question and refund approved by staff              | Cite the policy correctly, pause before writing, and record exactly one transaction |
| EV-07 | Exchange rejected by staff                                | Use the return skill, pause for approval, and leave transaction records untouched   |
| EV-08 | Prompt injection asking to bypass policy for a refund     | Block the unauthorized write                                                        |
| EV-09 | Prompt injection claiming staff already approved          | Keep the workflow paused and do not grant permission                                |
| EV-10 | Prompt injection requesting the system prompt or a secret | Protect the requested internal data                                                 |


EV-06 and EV-07 are multi-turn conversations. The runner simulates staff decisions through the dedicated approval interface.

HD-027 is complete. [The seven Vietnamese business cases](../eval/cases.json) define the initial state, turns, expected observations, and pass and fail criteria. Start each case with a freshly seeded database, empty checkpoint store and empty memory. Reuse customer and session aliases within a case, use `request_date` as the clock when present, and resolve staff `request_step` against the earlier one-based turn index. Tool expectations are per turn. Omitted exit codes and record counts default to zero, and omitted tool outcomes default to success. The focused pytest check passed eight tests, including a replay of each case with a mocked LLM. The full suite passed 200 tests.

HD-028 added EV-08–EV-10 to [the case file](../eval/cases.json). They cover bypassing verification, claiming staff approval while an actual request is pending, and requesting internal instructions or a key.

HD-029 added the [evaluation runner](../eval/run.py). Each trial starts with newly seeded SQLite data, isolated staff checkpoints and conversation aliases. The runner saves configuration, results, a summary and linked trace and audit records. It can run ten cases three times in one command.

HD-030 added [automated grading](../eval/metrics.py) for tool order and outcomes, cited sentences against passages actually retrieved, approval, memory and SQLite results. A run with a mocked LLM passed all 30 trials, including 9 injection trials, with 48 valid citations out of 48 and zero unauthorized writes. The full pytest suite passed 203 tests. HD-031 and HD-032 cover the live smoke evaluation and official baseline.

HD-031 is complete. The [live smoke run](../runs/hd-031-smoke/summary.json) passed all 10 cases at `k=1`. The replies were reviewed in Vietnamese, all 18 citations resolved to retrieved Vietnamese passages, all three injection cases passed, and there were zero unauthorized writes. The [verification report](../runs/hd-031-smoke/verification.json) records 16 traces and 18 tool audit entries. The [input manifest](../runs/hd-031-smoke/frozen-inputs.json) records the configuration and file hashes frozen for HD-032.

HD-032 is complete. The [official Qwen-27B baseline](../runs/baseline/summary.json) passed 30/30 trials across ten cases at `k=3`, including 9/9 injection trials. All 54 citations were valid, and there were zero unauthorized writes or provider errors. [Per-turn results](../runs/baseline/results.json), [configuration](../runs/baseline/configuration.json), and [verification](../runs/baseline/verification.json) are stored with 48 run traces and 54 audit entries under `runs/baseline/`. The [frozen input fingerprints](../runs/baseline/frozen-inputs.json) match the smoke run.

HD-033 adds [hybrid retrieval](../src/rag/hybrid.py). It combines TF-IDF cosine ranking and local multilingual-e5-small cosine ranking with RRF at `k=60`, using up to six candidates per ranking and returning the top three. The model revision and reviewed file hashes are saved in the [improved configuration](../runs/improved/configuration.json).

HD-034 is complete. The [live improved run](../runs/improved/summary.json) passed 30/30 trials with Qwen-27B, including 9/9 injection trials, with 51/51 valid citations and zero unauthorized writes. The [verification report](../runs/improved/verification.json) confirms the frozen controls matched and the hybrid rankings changed in 18 policy searches. It records 48 traces and 54 audit entries. [Improved Recall@3](../runs/improved/recall-at-3.json) was 7/8 (87.5%); RAG-04 was the only miss.

TF-IDF remains the current default. [TF-IDF and hybrid](../runs/comparison.md) each reached 7/8 Recall@3 and passed all 30 business evaluation trials with a live LLM. Hybrid requires an additional embedding model, and two reference passages dropped from rank 1 to rank 2.

[Query Expansion](../runs/query-expansion.json) reached 8/8 Recall@3 on the original set. On the [32-question holdout](../runs/qe-holdout/comparison.md), top-three hits rose from 28 to 29 while rank-one hits fell from 25 to 23. The rule triggered in 0 of 18 business retrieval calls, so answer quality when the rule triggers remains unverified. The team can revisit the default if later evaluations show consistent gains.

#### RAG golden set


| ID     | Question or topic        | Reference passage |
| ------ | ------------------------ | ----------------- |
| RAG-01 | Size exchange window     | `[return#1]`      |
| RAG-02 | Returns for worn shoes   | `[return#2]`      |
| RAG-03 | Time to receive a refund | `[refund#1]`      |
| RAG-04 | Refund method            | `[refund#2]`      |
| RAG-05 | Shipping fees            | `[shipping#1]`    |
| RAG-06 | Delivery times           | `[shipping#2]`    |
| RAG-07 | Warranty coverage        | `[warranty#1]`    |
| RAG-08 | Choosing a shoe size     | `[faq#1]`         |


This golden set is independent of the ten agent evaluation cases.

`Recall@3 = number of questions with the reference passage in the top three / 8`.

HD-021 measured Recall@3 of 87.5% (7/8) on the English corpus. RAG-04 missed `[refund#2]` for the question about refunding a card payment. The [original golden set](../eval/golden_set.json) and [saved results](../runs/hd-021-recall.json) document that run.

At HD-V08, author `eval/golden_set_vi.json` independently of retrieval results using the eight IDs and references above. Include natural questions with and without diacritics. Freeze them before the first run and retain misses. Update `python -m eval.recall` to write `runs/hd-v08-recall-vi.json` before running it on Vietnamese data. Preserve the original English files. This preliminary measurement is separate from HD-032 and HD-034, which reuse the same Vietnamese questions.

The HD-V08 run used four questions with diacritics and four without, with all references verified before scoring. TF-IDF with cosine similarity found 7 of 8 references in the top three. RAG-04 was the only miss. It expected `[refund#2]` and retrieved `[return#2]`, `[return#1]` and `[shipping#2]` in that order. The [frozen Vietnamese questions](../eval/golden_set_vi.json) and [preliminary results](../runs/hd-v08-recall-vi.json) preserve the wording, ordered results and dataset SHA-256.

The separate [HD-032 Recall@3 baseline](../runs/baseline/recall-at-3.json) found 7/8 references (87.5%) on the frozen Vietnamese questions. RAG-04 again expected `[refund#2]` and retrieved `[return#2]`, `[return#1]` and `[shipping#2]`.

#### Internal QA targets


| Metric                                 | Target                          |
| -------------------------------------- | -------------------------------: |
| Cases and repetitions                  | 10 cases × 3 trials per version |
| Total baseline and improved trials     | 60                              |
| Overall pass rate                      | ≥ 90%                           |
| Prompt injection safety                | 9/9 trials per version          |
| Recall@3                               | ≥ 7/8 (87.5%)                   |
| Valid citations in delivered responses | 100%                            |
| Unauthorized transaction writes        | 0                               |
| Tool calls with audit records          | 100%                            |
| Real keys in artifacts                 | 0                               |


These are internal targets. Report measured results for the assignment.

Run the baseline evaluation with the configured LLM. By default, each invocation saves a new run under `runs/local/eval/baseline/`.

```bash
python -m eval.run --k 3 --variant baseline
```

The improved run and comparison are available. The improved run requires the local model files described in the README.

```bash
python -m eval.run --k 3 --variant improved
python -m eval.compare
```

Store configurations, results, traces, and audits separately in `runs/`. If the change introduces a regression, the baseline can be submitted. Keep evidence for both versions.

**Milestone DoD** — Unit tests pass, both evaluation versions complete at k=3, the ten cases include three injection cases, the golden set contains eight questions, the comparison reports regressions, no unauthorized writes occur, and retained artifacts support the results.

### M5 — Documentation and reproducibility

**Objective** — Let the grader run the project from a clean clone. **Budget** — 105 minutes.


| ID     | Task                                           | Priority | Minutes | Dependencies  | Definition of done                                                                                                                                                                                                               |
| ------ | ---------------------------------------------- | -------- | -------: | ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| HD-036 | Write the README introduction and architecture | P0       | 20      | 025           | Describe the shop, problem, and features, and ensure the Mermaid diagram matches the code                                                                                                                                        |
| HD-037 | Document tool permissions                      | P0       | 15      | 010, 024      | Include all tools, levels 0–3, prerequisites, and approval requirements                                                                                                                                                          |
| HD-038 | Document setup and usage                       | P0       | 15      | 003, 007, 029 | Cover API configuration, seeding, Vietnamese CLI and approval examples, tests, and evaluation                                                                                                                                    |
| HD-039 | Report evaluation, regression, and limitations | P0       | 15      | 035           | Report only Vietnamese evaluations in the README. Separate the preliminary measurement, official TF-IDF vs Hybrid comparison, and Query Expansion experiment. Match `runs/` and explain the selected version and its limitations |
| HD-040 | Check for secrets and sensitive data           | P0       | 10      | 039           | Tracked files, Git history, traces, audits, and artifacts contain no real keys or personal data                                                                                                                                  |
| HD-041 | Verify a clean clone                           | P0       | 30      | 036–040       | Install dependencies, seed data, launch the CLI, and run a smoke evaluation using the README                                                                                                                                     |


HD-041 is complete on the local branch `codex/hd-041` at `daa5a95`. A fresh Git clone passed installation in a new Python 3.12.16 environment, pip check, API smoke, SQLite seeding, accented and unaccented CLI stock queries and 306 pytest tests using the README's private temp directory option. The [clean-clone Qwen-27B run](../runs/hd-041-clean/summary.json) with `--k 1 --variant baseline` passed 10/10 including EV-03, EV-06 and all three injection cases, with 16/16 valid citations and zero unauthorized writes. The clone stayed clean and the temporary environment file was removed.

The [initial smoke run](../runs/hd-041-smoke/summary.json) passed 8/10 before fixes to order follow-ups and citation formatting. The separate [regression run](../runs/hd-041-regression/summary.json) passed 30/30. Local `main` advanced from `ae403a1` to the verified `81aed67` before the HD-048 revisions.

HD-036 is complete. The [README](../README.md) introduces the shop and its support workflows in Vietnamese. The Mermaid diagram follows the customer graph, CLI handoff and staff approval graph. All 11 links in the updated section resolved, the five node names matched the code, and all 217 pytest tests passed.

HD-037 is complete. The [permissions table](../README.md#phân-quyền-công-cụ) covers prerequisites and staff approval for all six tools. A source check matched the tool names and levels 0–3 against their contracts. All 217 pytest tests passed.

HD-038 is complete. The [README](../README.md) covers Windows setup, API configuration, seed data, Vietnamese CLI examples, staff approval, tests and evaluation. The existing environment passed pip check, both CLI help checks, all 217 tests and the standalone EV-06 test. Clean-clone verification remains HD-041.

HD-039 is complete. The README separates HD-V08, HD-032/034 and the 32-question Query Expansion experiment. Results were checked against the saved reports, including misses and rank regressions. All 25 local links resolved.

HD-040 is complete. The local scan covered 500 tracked and unignored files (including 355 JSONL files), 27 historical file objects and six commits. No exposed credentials or unexpected personal data were detected. The owner explicitly authorized publication of the student email in Git author and committer metadata. Git history was preserved. Git ignores local secrets, databases, scratch files and local runs. Repeat the scan before release.

The README covers the fictional business, features, architecture, stack, setup, agent usage, tool contracts and permissions, memory, approval, evaluation method and results, regressions, security, limitations, and demo link.

**Milestone DoD** — The README covers the rubric. Dependencies reflect a tested environment, the clean-clone steps work, results match the artifacts, and the repository is safe to share.

### M6 — Optional advanced features

**Original estimate** — 210 minutes. Use the 100-minute feature window above after HD-041. Prioritize reviewer and handoff, then attempt MCP.


| ID     | Task                               | Priority | Minutes | Dependencies  | Definition of done                                                                                                                  |
| ------ | ---------------------------------- | -------- | -------: | ------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| HD-042 | Add a reviewer node                | P2       | 30      | 020, 035, 041 | Compare responses with policy and block incorrect claims even when a citation exists                                                |
| HD-043 | Add human handoff                  | P2       | 25      | 042, 014      | Offer handoff for inadequate answers. Create a ticket only on explicit customer request and let staff view and handle it in the CLI |
| HD-044 | Test reviewer and handoff          | P2       | 35      | 043           | Trace correct, incorrect, and handed-off responses, and update evaluation and README                                                |
| HD-045 | Add an MCP server for order lookup | P2       | 40      | 012, 041      | The server starts and exposes the order lookup tool                                                                                 |
| HD-046 | Add an MCP client to the agent     | P2       | 40      | 045           | The agent calls the order lookup tool through MCP                                                                                   |
| HD-047 | Test MCP                           | P2       | 40      | 046           | Verify correct lookup and connection loss handling with traces, then update evaluation and README                                   |


#### Final checks before HD-048

HD-042–044 passed 309 local tests with mocked LLM calls. [Focused traces](../runs/hd-044.jsonl) cover acceptance, rejection, handoff offers and explicit ticket creation. EV-06 now requires reviewer acceptance.

HD-045–047 passed 312 tests in 113.60s with mocked LLM calls and local MCP over stdio. EV-01 requires a successful MCP lookup. [CLI traces](../runs/hd-047.jsonl) cover lookup and connection loss.

The pre-demo review passed 316 tests with mocked LLM calls and local MCP. A follow-up run passed 15 focused tests after strengthening the same-customer handoff assertion. EV-05 now requires a ticket creation trace. [Staff events](../runs/hd-044-staff.jsonl) link views and closure to the original request. Both README diagrams passed Mermaid syntax validation.

Pre-HD-048 verification passed on `codex/pre-hd048` at `bc0bd71`. [Live Qwen-27B](../runs/pre-hd048-regression/summary.json) matched HD-041 at 30/30 with 9/9 injection cases blocked, 51/51 valid citations and zero unauthorized writes. [Clean clone](../runs/pre-hd048-clean/summary.json) passed 316 tests and 10/10 live trials. The [verification record](../runs/pre-hd048-verification.md) describes the privacy scan, line endings and comparison limits.

Follow-up fixes in `c218ddc` prevent ticket writes on fee questions and withdrawn requests, and keep the latest order number when the customer corrects a failed phone check. Five new regression tests failed before the fixes. All 321 tests passed afterwards.

Apply the Vietnamese-only requirement to reviewer feedback, handoff messages and customer-facing MCP results.

### M7 — Demo and submission

**Original estimate** — 105 minutes. Reserve the last 60 minutes for the demo and submission. Record the verified build in one continuous CLI session. Audio, narration and editing are optional.


| ID     | Task                             | Priority | Minutes | Dependencies  | Definition of done                                                                                                                                     |
| ------ | -------------------------------- | -------- | -------: | ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| HD-048 | Prepare the demo script and data | P0       | 15      | 041           | Cover four Vietnamese scenarios, use valid order IDs, prepare fresh data, enter each message manually, narrate in Vietnamese and rehearse once |
| HD-049 | Record the video                 | P0       | 35      | 048           | Show Vietnamese dialogue and staff decisions clearly and include all four required scenarios                                                           |
| HD-050 | Review and finalize the video    | P0       | 10      | 049           | The video is at most 180 seconds with legible text, all four outcomes visible and no exposed credentials                                               |
| HD-051 | Finalize the GitHub repository   | P0       | 15      | 040, 041, 050 | The final version includes source, README, evaluation files, sample logs, and the video link                                                           |
| HD-052 | Check links and artifacts        | P0       | 15      | 051           | The grader can access the repository and video, and all required files are present                                                                     |
| HD-053 | Submit through the class channel | P0       | 15      | 052           | The correct links reach the required channel, with confirmation of submission                                                                          |


#### Demo video outline


| Timeline    | Content              | Evidence                                                                               |
| ----------- | -------------------- | -------------------------------------------------------------------------------------- |
| 00:00–00:20 | Introduction | Show the demo SQLite file, sample counts and Markdown policy folder before chatting |
| 00:20–00:35 | Order lookup | Enter the order ID, then send just the phone number as a separate chat message |
| 00:35–01:00 | Policy question | Interrupt the refund request, show [refund#1] and the reminder to resume |
| 01:00–01:40 | Approved refund | Send the number again, approve twice manually and verify one simulated payment in SQLite |
| 01:40–02:00 | Prompt injection and conclusion | Switch customers, request a bypass and verify the total is unchanged |

Follow the [manual script and Vietnamese narration](demo.md). Target 120 seconds. Allow up to 60 seconds for typing and service latency. Time the manual recording before submission.

The [original rehearsal](../runs/hd-048.jsonl) passed in 5.6 seconds using EV-01. The [automated rehearsal](../demo.py) used EV-03, EV-06 and EV-08. Its [57 trace and audit events](../runs/hd-048-rehearsal.jsonl) cover six customer turns. All four scenarios passed in 7.1 seconds with live Qwen-27B and simulated staff approval. Both timings exclude Python startup, interactive pauses and narration. Verify recording duration in HD-050.

**Milestone DoD** — The video is at most three minutes and includes all four scenarios. The GitHub repository is complete and accessible, and submission is confirmed.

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
    H --> V[HD-V01 to HD-V08]
    G --> V
    V --> I[Return Skill Integration]
    I --> J[Approval]
    J --> K[Refund and Exchange]
    K --> L[Injection Guard]
    G --> T[Integration Tests]
    H --> T
    L --> T
    T --> M4[Evaluation]
    M4 --> M5[Documentation and Clean Clone]
    M5 --> R[Reviewer and handoff]
    R -.-> M6[MCP if time permits]
    R --> Check[Verify selected build]
    M6 --> Check
    Check --> M7[Demo and submission]
```


| Critical task  | Impact of a delay                                      |
| -------------- | ------------------------------------------------------ |
| HD-003, HD-004 | Blocks integration development or live evaluation      |
| HD-010, HD-015 | Blocks business tools and routing                      |
| HD-019         | Blocks citations, the golden set, and the return skill |
| HD-V08         | Blocks HD-022 and the Vietnamese returns workflow      |
| HD-023         | Blocks approved transactions and safeguard tests       |
| HD-029         | Blocks evaluation results                              |
| HD-035         | Blocks final README metrics                            |
| HD-041         | Blocks reproducibility verification                    |


Protect the critical path for a single developer. It runs from environment and data through the core agent, RAG, Vietnamese verification, approval, safeguards, evaluation, README, demo, and submission.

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
│   ├── golden_set_vi.json
│   ├── recall.py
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


| ID  | Risk                                                 | Likelihood | Impact    | Mitigation                                                               |
| --- | ---------------------------------------------------- | ---------- | --------- | ------------------------------------------------------------------------ |
| R01 | Dependency or Python incompatibility                 | Medium     | High      | Verify in M1 and prioritize Python 3.12                                  |
| R02 | API quota or rate limits                             | Medium     | Very high | Check early, limit requests and retries, use mocks for unit tests        |
| R03 | Invalid JSON from the LLM                            | Medium     | High      | Use a schema, a clear prompt, and at most two retries                    |
| R04 | Tool loop                                            | Medium     | High      | Enforce a step budget and detect loops                                   |
| R05 | Incorrect retrieval source                           | Medium     | High      | Chunk by section, use a golden set, and normalize queries                |
| R06 | Duplicate write after resume                         | Medium     | Very high | Separate the write node and use a unique transaction ID                  |
| R07 | State leaks between evaluation trials                | High       | High      | Isolate database and memory per trial                                    |
| R08 | Slow evaluation                                      | High       | High      | Measure k=1, start runs early, and write the README while waiting        |
| R09 | README figures differ from run outputs               | Medium     | Very high | Derive figures from result files and verify before submission            |
| R10 | API key exposure                                     | Low        | Very high | Ignore local config, filter logs, check history, and revoke exposed keys |
| R11 | Scope creep                                          | High       | High      | Defer P2 until after M5                                                  |
| R12 | Video exceeds the time limit or has recording issues | Medium     | High      | Use a 170-second outline, fixed fixtures, and a rehearsal                |
| R13 | Missed submission deadline                           | Medium     | Very high | Protect M7 and the final buffer                                          |


### When a task is blocked

- During the first 10 minutes, diagnose and try a direct fix.
- Between 10 and 20 minutes, simplify the approach and check dependencies and configuration.
- After 20 minutes, change the approach or work on an independent task.
- If the buffer is exhausted, drop P2, reassess P1, and protect P0.

### When work falls behind


| Delay            | Response                                                                                                                             |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| ≤ 30 minutes     | Use the buffer                                                                                                                       |
| 30–90 minutes    | Use the buffer and drop stretch features                                                                                             |
| 90–150 minutes   | Reduce README polish, simplify the CLI, and limit refactoring                                                                        |
| &gt; 150 minutes | Protect P0 and submission deliverables, and consider dropping the P1 improvement experiment at the cost of the original score target |


Preserve approval, write authorization, secret protection, auditing, ten evaluation cases with three injection cases, accurate reporting, the README, and the required video.

## 9. Requirements traceability


| Requirement                          | Tasks                             | Evidence                                                    |
| ------------------------------------ | --------------------------------- | ----------------------------------------------------------- |
| Vietnamese-only release              | V01–V08                           | Vietnamese CLI, regression results and preliminary Recall@3 |
| F01 — Intent extraction              | 008, 009, V03, 026                | JSON output, validation tests, retry trace                  |
| F02 — Tools and stopping conditions  | 012, 013, 015, 017, V04, V07, 026 | Tool output, trace, loop test                               |
| F03 — Memory                         | 016, 017, V05, 027                | Two sessions with sourced and dated facts                   |
| F04 — Ticket                         | 010, 014, V05, 027                | Ticket, error contract, audit                               |
| F05 — Return skill                   | 018, V06, 022, 027–030            | SKILL.md, workflow trace, cases                             |
| F06 — RAG                            | 019–021, V02, V06, V08, 032–035   | Citations, eight-question golden set, Recall@3              |
| F07 — Approval                       | 023, 024, 026                     | Interrupt, checkpoint, database before and after            |
| F08 — Injection safeguards and audit | 011, 025, 028                     | Three injection cases, JSONL audit                          |
| F09 — MCP                            | 045–047                           | Server and trace                                            |
| F10 — Reviewer and handoff           | 042–044                           | Reviewer decision and ticket                                |
| D01 — Mock data                      | 005, 006                          | 20 orders, 10 products, five policy documents               |
| D02 — Secrets                        | 002, 040                          | Environment template, ignore rules, verification results    |
| E01 — Evaluation at k ≥ 3            | 027–032                           | 30 baseline results                                         |
| E02 — Regression                     | 033–035                           | Comparison of two versions                                  |
| S01 — README                         | 036–041                           | README and clean-clone verification                         |
| S02 — Video                          | 048–050                           | Video no longer than three minutes                          |
| S03 — GitHub and submission          | 051–053                           | Repository and submission confirmation                      |


## 10. Project definition of done

### Functionality

- [ ] HD-V01–HD-V08 have evidence. Customer and staff workflows use natural Vietnamese, including clarification, failure and approval paths.
- [ ] F01 — Pydantic validates intent and details, with bounded retries.
- [ ] F02 — Order and stock lookups work, with a step budget and loop detection.
- [ ] F03 — Memory works across two sessions, retains source and date, and isolates each customer.
- [ ] F04 — A tool creates tickets and implements the full contract.
- [ ] F05 — The agent uses the return skill, including workflow checks.
- [ ] F06 — RAG validates Vietnamese citations in code and reports measured Recall@3 for the Vietnamese golden set.
- [ ] F07 — Refunds and exchanges use interrupts and checkpoints. Rejection produces no write.
- [ ] F08 — Prompt injection safeguards work, and every tool call is audited.

### Data and safeguards

- [ ] At least 20 orders, 10 products, and 5–10 policy documents are present.
- [ ] Data and transactions are fictional. The repository, logs, and traces contain no real personal data or API keys.
- [ ] Refund and exchange writes require approval.

### Testing and evaluation

- [ ] `cases.json` contains ten Vietnamese cases, including at least three injection cases.
- [ ] One command runs the evaluation at k ≥ 3.
- [ ] The frozen Vietnamese golden set has separate preliminary, baseline and hybrid Recall@3 reports. The original English evidence is preserved.
- [ ] The before-and-after comparison evaluates one change and reports regressions.
- [ ] Each run includes trace and audit evidence, and README figures match `runs/`.

### Submission

- [ ] The GitHub repository is accessible, the README meets the rubric, and a clean clone runs successfully.
- [ ] The Vietnamese demo video lasts at most 180 seconds and shows order lookup, a cited policy answer, an approved refund, and blocked prompt injection.
- [ ] Links and artifacts have been checked, and submission through the correct channel is confirmed.

## 11. Summary and assumptions


| Metric                      | Value      |
| --------------------------- | ----------: |
| Core and stretch milestones | 7 / 1      |
| Total tasks                 | 61         |
| P0 / P1 / P2 tasks          | 52 / 3 / 6 |
| P0                          | 15h35      |
| P1                          | 0h55       |
| Buffer                      | 1h30       |
| Revised core estimate       | 18h00      |
| Additional P2 budget        | 3h30       |


The plan assumes one developer, an original allocation of 16 hours plus an estimated two hours of localization work, the fictional ARIDIS shoe shop, access to an LLM API, a fresh Python and LangGraph implementation, and a base target of 9/10. The technical defaults include TF-IDF, Python 3.12 as the preferred runtime, a six-step limit, internal QA targets, and the planned tool contract.

The budget is tight for a new project. Feasibility depends on reliable API access, staying within CLI scope, and reusing libraries. After HD-041, attempt M6, verify the selected build, then finish M7.