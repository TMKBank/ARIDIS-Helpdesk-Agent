"""Create an audited support ticket for an explicit customer request."""

from pathlib import Path
from uuid import UUID, uuid4

from src.database import DEFAULT_DATABASE, TICKET_SCHEMA, open_database
from src.run_log import RunLog
from src.tool_contract import NonEmptyText, ToolContract, ToolError, ToolModel, ToolSuccess


class TicketInput(ToolModel):
    issue: NonEmptyText


class TicketDetails(ToolModel):
    ticket_id: NonEmptyText


CREATE_TICKET = ToolContract(
    name="create_ticket",
    purpose="Open a support ticket and return its ID.",
    use_when="The customer explicitly asks to open a support ticket.",
    input_schema=TicketInput,
    output_schema=TicketDetails,
    side_effect_level=2,
    prerequisites="A trusted caller confirms the request and supplies the customer and request IDs.",
)


def create_ticket(
    arguments: object,
    run_log: RunLog,
    *,
    customer_id: str,
    request_id: UUID,
    customer_requested: bool = False,
    database_path: Path = DEFAULT_DATABASE,
) -> ToolSuccess[TicketDetails] | ToolError:
    def write_ticket(details: TicketInput) -> dict[str, object] | ToolError:
        if customer_requested is not True:
            return ToolError(
                error="permission_denied",
                hint="Vui lòng xác nhận bạn muốn tạo phiếu hỗ trợ.",
            )
        if not isinstance(customer_id, str) or not customer_id.strip() or not isinstance(request_id, UUID):
            return ToolError(error="invalid_context", hint="Vui lòng tạo yêu cầu hỗ trợ mới rồi thử lại.")

        key = (customer_id, str(request_id))
        with open_database(database_path) as connection:
            connection.execute(TICKET_SCHEMA)
            connection.execute(
                """
                INSERT INTO tickets (customer_id, request_id, ticket_id, issue)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (customer_id, request_id) DO NOTHING
                """,
                (*key, f"TKT-{uuid4()}", details.issue),
            )
            ticket_id, issue = connection.execute(
                "SELECT ticket_id, issue FROM tickets WHERE customer_id = ? AND request_id = ?",
                key,
            ).fetchone()
            if issue != details.issue:
                return ToolError(
                    error="request_conflict",
                    hint="Vui lòng gửi nội dung đã chỉnh sửa trong một yêu cầu hỗ trợ mới.",
                )
        return {"ticket_id": ticket_id}

    return run_log.call_tool(CREATE_TICKET, arguments, write_ticket)
