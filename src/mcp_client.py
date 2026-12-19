"""Tra đơn qua tiến trình MCP cục bộ, không tự chuyển sang đọc SQLite."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import TypeAdapter

from src.database import DEFAULT_DATABASE
from src.order_tool import GET_ORDER, OrderDetails, OrderInput
from src.run_log import RunLog
from src.tool_contract import ToolError, ToolSuccess

ORDER_RESULT = TypeAdapter(ToolSuccess[OrderDetails] | ToolError)


async def _call_order(params: StdioServerParameters, details: OrderInput):
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            result = await session.call_tool(GET_ORDER.name, details.model_dump())
            if result.isError:
                raise ValueError("Máy chủ MCP từ chối yêu cầu.")
            return ORDER_RESULT.validate_python(result.structuredContent)


def get_order(
    arguments: object, run_log: RunLog, *, database_path: Path = DEFAULT_DATABASE
) -> ToolSuccess[OrderDetails] | ToolError:
    def lookup(details: OrderInput) -> OrderDetails | ToolError:
        params = StdioServerParameters(
            command=sys.executable, cwd=Path(__file__).resolve().parents[1],
            args=["-m", "src.mcp_server", "--database", str(database_path.resolve()),
                  "--runs", str(run_log.directory.resolve() / "server"), "--run-id", run_log.run_id],
        )
        try:
            result = asyncio.run(asyncio.wait_for(_call_order(params, details), timeout=15))
        except Exception:
            run_log.mcp_event("unavailable")
            return ToolError(error="mcp_unavailable", hint="Chưa thể kết nối để tra đơn. Vui lòng thử lại sau.")
        if not result.ok:
            run_log.mcp_event("tool_error")
            return result
        if result.data.order_number != details.order_number:
            run_log.mcp_event("invalid_output")
            return ToolError(error="invalid_output", hint="Chưa xác minh được đúng đơn hàng. Vui lòng thử lại.")
        run_log.mcp_event("success")
        return result.data

    return run_log.call_tool(GET_ORDER, arguments, lookup)
