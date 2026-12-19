import json
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.run_log import RunLog
from src.tool_contract import NonEmptyText, ToolContract, ToolError, ToolModel


class TicketInput(ToolModel):
    issue: NonEmptyText


class TicketOutput(ToolModel):
    ticket_id: NonEmptyText


TICKET_CONTRACT = ToolContract(
    name="create_ticket",
    purpose="Open a support ticket.",
    use_when="The customer asks to open a ticket.",
    input_schema=TicketInput,
    output_schema=TicketOutput,
    side_effect_level=2,
    prerequisites="Confirm an explicit customer request before writing.",
)


def test_tool_contract_validates_arguments_and_success_payload():
    arguments = TICKET_CONTRACT.validate_input({"issue": "Damaged shoe box"})
    assert isinstance(arguments, TicketInput)
    assert arguments.issue == "Damaged shoe box"

    result = TICKET_CONTRACT.validate_output({"ticket_id": "TEST-TICKET-001"})
    assert result.model_dump(mode="json") == {
        "ok": True,
        "data": {"ticket_id": "TEST-TICKET-001"},
    }


@pytest.mark.parametrize(
    "arguments",
    [{}, {"issue": 42}, {"issue": " "}, {"issue": "Damaged box", "approved": True}],
)
def test_invalid_arguments_return_a_standard_error(arguments):
    result = TICKET_CONTRACT.validate_input(arguments)

    assert isinstance(result, ToolError)
    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": "invalid_input",
        "hint": "Vui lòng kiểm tra các thông tin bắt buộc và định dạng của chúng.",
    }


def test_invalid_output_returns_a_standard_error_without_payload():
    result = TICKET_CONTRACT.validate_output({"ticket_id": "TEST-TICKET-001", "extra": "private test data"})

    assert isinstance(result, ToolError)
    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": "invalid_output",
        "hint": "Vui lòng thử lại sau hoặc liên hệ bộ phận hỗ trợ.",
    }


@pytest.mark.parametrize("fields", [{"ok": True}, {"ok": 0}, {"error": " "}, {"hint": ""}, {"details": "private"}])
def test_tool_error_rejects_invalid_envelopes(fields):
    with pytest.raises(ValidationError):
        ToolError.model_validate({"error": "ticket_unavailable", "hint": "Try again later.", **fields})


def test_tool_invocations_audit_success_and_failures_without_payloads(tmp_path):
    run_id = str(uuid4())
    run_log = RunLog(run_id, tmp_path)
    run_log.started()
    arguments = {"issue": "private mock issue"}
    handler = Mock(
        side_effect=[
            {"ticket_id": "TEST-TICKET-001"},
            ToolError(error="private_error_code", hint="private mock hint"),
            {"invalid": "private mock output"},
            RuntimeError("private mock exception"),
        ]
    )

    invalid_input = run_log.call_tool(TICKET_CONTRACT, {"issue": 42}, handler)
    handler.assert_not_called()
    assert invalid_input.error == "invalid_input"
    assert run_log.call_tool(TICKET_CONTRACT, arguments, handler).ok is True
    assert run_log.call_tool(TICKET_CONTRACT, arguments, handler).error == "private_error_code"
    assert run_log.call_tool(TICKET_CONTRACT, arguments, handler).error == "invalid_output"
    assert run_log.call_tool(TICKET_CONTRACT, arguments, handler).error == "tool_failure"
    run_log.finished("success")

    directory = tmp_path / run_id
    trace = [json.loads(line) for line in (directory / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    audit = (directory / "audit.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in audit.splitlines()]
    assert {record["run_id"] for record in records} == {trace[0]["run_id"]} == {run_id}
    assert {record["tool"] for record in records} == {"create_ticket"}
    assert {record["side_effect_level"] for record in records} == {2}
    assert [record["outcome"] for record in records] == [
        "invalid_input", "success", "tool_error", "invalid_output", "exception"
    ]
    assert {tuple(sorted(record)) for record in records} == {
        ("event", "outcome", "run_id", "side_effect_level", "timestamp", "tool")
    }
    assert "private" not in audit
    assert "TEST-TICKET-001" not in audit


def test_tool_handler_does_not_run_when_audit_cannot_be_opened(tmp_path):
    run_log = RunLog(str(uuid4()), tmp_path)
    (run_log.directory / "audit.jsonl").mkdir()
    handler = Mock()

    with pytest.raises(OSError):
        run_log.call_tool(TICKET_CONTRACT, {"issue": "Damaged box"}, handler)

    handler.assert_not_called()
