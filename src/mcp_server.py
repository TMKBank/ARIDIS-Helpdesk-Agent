"""Máy chủ MCP cục bộ chỉ cho phép tra đơn đã xác minh."""

import argparse
from pathlib import Path
from uuid import uuid4

from mcp.server.fastmcp import FastMCP

from src.database import DEFAULT_DATABASE
from src.order_fields import OrderNumber, PhoneNumber
from src.order_tool import GET_ORDER, get_order
from src.run_log import DEFAULT_RUNS_DIR, RunLog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS_DIR)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    server = FastMCP("ARIDIS", log_level="ERROR")

    @server.tool(name=GET_ORDER.name, description=GET_ORDER.purpose)
    def lookup(order_number: OrderNumber, phone_number: PhoneNumber) -> dict[str, object]:
        log = RunLog(args.run_id or str(uuid4()), args.runs)
        return get_order(
            {"order_number": order_number, "phone_number": phone_number}, log, database_path=args.database,
        ).model_dump()

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
