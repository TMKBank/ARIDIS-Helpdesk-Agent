"""Read order details after verifying the order number and phone number."""

import sqlite3
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from src.database import DEFAULT_DATABASE, open_database
from src.order_fields import OrderNumber, PhoneNumber
from src.product_fields import ProductID, ProductName, ShoeSize
from src.run_log import RunLog
from src.tool_contract import NonEmptyText, ToolContract, ToolError, ToolModel, ToolSuccess


class OrderInput(ToolModel):
    order_number: OrderNumber
    phone_number: PhoneNumber


class OrderItem(ToolModel):
    product_id: ProductID
    product_name: ProductName
    size: ShoeSize
    quantity: Annotated[int, Field(gt=0)]
    returned_quantity: Annotated[int, Field(ge=0)] = 0
    unit_price_vnd: Annotated[int, Field(ge=0)]


class OrderDetails(ToolModel):
    order_number: OrderNumber
    customer_id: NonEmptyText
    status: Literal["processing", "shipped", "delivered", "cancelled"]
    ordered_on: str
    delivered_on: str | None
    items: list[OrderItem]


GET_ORDER = ToolContract(
    name="get_order",
    purpose="Tra trạng thái, ngày giao và sản phẩm đã mua trong đơn hàng.",
    use_when="Khách yêu cầu tra đơn hoặc cần xác minh đơn để đổi trả.",
    input_schema=OrderInput,
    output_schema=OrderDetails,
    side_effect_level=1,
    prerequisites="Mã đơn và số điện thoại phải khớp với đơn hàng.",
)


def get_order(
    arguments: object, run_log: RunLog, *, database_path: Path = DEFAULT_DATABASE
) -> ToolSuccess[OrderDetails] | ToolError:
    def lookup(details: OrderInput) -> dict[str, object] | ToolError:
        with open_database(database_path, read_only=True) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                """
                SELECT orders.order_number, orders.customer_id, orders.status, orders.ordered_on, orders.delivered_on
                FROM orders
                JOIN customers ON customers.customer_id = orders.customer_id
                WHERE orders.order_number = ? AND customers.phone = ?
                """,
                (details.order_number, details.phone_number),
            ).fetchone()
            if row is None:
                return ToolError(
                    error="order_not_verified",
                    hint="Vui lòng kiểm tra mã đơn hàng và số điện thoại đã dùng khi đặt hàng.",
                )
            # Cơ sở dữ liệu cũ có thể chưa tạo bảng giao dịch.
            returned = "0"
            if connection.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='transactions'").fetchone():
                returned = """(SELECT COALESCE(SUM(t.quantity), 0) FROM transactions t
                               WHERE t.order_number = order_items.order_number
                                 AND t.product_id = order_items.product_id AND t.purchased_size = order_items.size)"""
            items = connection.execute(
                f"""
                SELECT order_items.product_id, products.name AS product_name,
                       order_items.size, order_items.quantity, order_items.unit_price_vnd, {returned} AS returned_quantity
                FROM order_items
                JOIN products ON products.product_id = order_items.product_id
                WHERE order_items.order_number = ?
                """,
                (details.order_number,),
            ).fetchall()
        return {**dict(row), "items": [dict(item) for item in items]}

    return run_log.call_tool(GET_ORDER, arguments, lookup)
