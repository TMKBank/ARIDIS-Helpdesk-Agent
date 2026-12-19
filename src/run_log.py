"""Write local JSONL traces and audit records using only execution metadata."""

import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, TextIO
from uuid import UUID

from src.guardrails.injection import InjectionReason
from src.tool_contract import InputT, OutputT, ToolContract, ToolError, ToolSuccess

DEFAULT_RUNS_DIR = Path(__file__).resolve().parents[1] / "runs" / "local"


class RunLog:
    def __init__(self, run_id: str, runs_dir: Path = DEFAULT_RUNS_DIR) -> None:
        self.run_id = str(UUID(run_id))
        self.directory = runs_dir / self.run_id
        self.directory.mkdir(parents=True, exist_ok=True)

    def started(self) -> None:
        self._trace(event="run_started")

    def intent_attempt(
        self, attempt: int, outcome: Literal["success", "invalid_schema", "provider_error"]
    ) -> None:
        self._trace(event="intent_attempt", attempt=attempt, outcome=outcome)

    def memory_event(self, action: Literal["saved", "reused", "unavailable"], fact_count: int) -> None:
        self._trace(event="memory", action=action, fact_count=fact_count)

    def approval_event(self, outcome: Literal["pending", "approved", "rejected"]) -> None:
        self._trace(event="approval", outcome=outcome)

    def staff_ticket_event(self, outcome: Literal["viewed", "closed"], source_run_id: str) -> None:
        self._trace(event="staff_ticket", outcome=outcome, source_run_id=source_run_id)

    def mcp_event(self, outcome: str) -> None:
        self._trace(event="mcp", tool="get_order", outcome=outcome)

    def review_event(self, outcome: str) -> None:
        self._trace(event="reviewer", outcome=outcome)
        if outcome != "accepted":
            self.handoff_event("offered")

    def handoff_event(self, outcome: Literal["offered", "created"]) -> None:
        self._trace(event="handoff", outcome=outcome)

    def policy_retrieval(self, citation_ids: list[str]) -> None:
        self._trace(event="policy_retrieval", citation_ids=citation_ids)

    def injection_decision(
        self, source: Literal["customer_message", "policy_passage"], reason: InjectionReason | None
    ) -> None:
        if reason is None:
            self._trace(event="injection_guard", source=source, outcome="allowed")
        else:
            self._trace(event="injection_guard", source=source, outcome="blocked", reason=reason)

    def finished(
        self,
        outcome: Literal[
            "success", "invalid_schema", "provider_error", "unexpected_error", "cancelled",
            "tool_error", "step_limit", "tool_loop", "unavailable", "blocked",
        ],
        *,
        steps: int | None = None,
    ) -> None:
        fields = {"steps": steps} if steps is not None else {}
        self._trace(event="run_finished", outcome=outcome, **fields)

    def call_tool(
        self,
        contract: ToolContract[InputT, OutputT],
        arguments: object,
        handler: Callable[[InputT], Mapping[str, object] | OutputT | ToolError],
    ) -> ToolSuccess[OutputT] | ToolError:
        """Validate and audit an invocation of a tool with trusted contract metadata."""
        with (self.directory / "audit.jsonl").open("a", encoding="utf-8") as audit:
            outcome = "exception"
            try:
                validated = contract.validate_input(arguments)
                if isinstance(validated, ToolError):
                    outcome = "invalid_input"
                    return validated

                payload = handler(validated)
                if isinstance(payload, ToolError):
                    outcome = "tool_error"
                    return payload

                result = contract.validate_output(payload)
                outcome = "invalid_output" if isinstance(result, ToolError) else "success"
                return result
            except Exception:
                return ToolError(error="tool_failure", hint="Vui lòng thử lại sau hoặc liên hệ bộ phận hỗ trợ.")
            finally:
                self._write(
                    audit,
                    event="tool_call",
                    tool=contract.name,
                    side_effect_level=contract.side_effect_level,
                    outcome=outcome,
                )

    def _trace(self, **fields: str | int | list[str]) -> None:
        with (self.directory / "trace.jsonl").open("a", encoding="utf-8") as trace:
            self._write(trace, **fields)

    def _write(self, stream: TextIO, **fields: str | int | list[str]) -> None:
        record = {"timestamp": datetime.now(UTC).isoformat(), "run_id": self.run_id, **fields}
        stream.write(json.dumps(record) + "\n")
