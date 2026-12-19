"""Look up product inventory for a specific shoe size."""

import sqlite3
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, model_validator

from src.database import DEFAULT_DATABASE, open_database
from src.product_fields import ProductID, ProductName, ShoeSize
from src.run_log import RunLog
from src.tool_contract import ToolContract, ToolError, ToolModel, ToolSuccess


class StockInput(ToolModel):
    product_id: ProductID | None = None
    product_name: ProductName | None = None
    size: ShoeSize

    @model_validator(mode="after")
    def require_product(self) -> Self:
        if self.product_id is None and self.product_name is None:
            raise ValueError("Provide a product ID or name.")
        return self


class StockDetails(ToolModel):
    product_id: ProductID
    product_name: ProductName
    size: ShoeSize
    quantity: Annotated[int, Field(ge=0)]


GET_PRODUCT_STOCK = ToolContract(
    name="get_product_stock",
    purpose="Read the stock quantity for one product and shoe size.",
    use_when="The customer asks about product availability by size.",
    input_schema=StockInput,
    output_schema=StockDetails,
    side_effect_level=0,
    prerequisites="Public inventory lookup.",
)


def get_product_stock(
    arguments: object, run_log: RunLog, *, database_path: Path = DEFAULT_DATABASE
) -> ToolSuccess[StockDetails] | ToolError:
    def lookup(details: StockInput) -> dict[str, object] | ToolError:
        with open_database(database_path, read_only=True) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT products.product_id, products.name AS product_name,
                       :size AS size, inventory.quantity
                FROM products
                LEFT JOIN inventory
                    ON inventory.product_id = products.product_id AND inventory.size = :size
                WHERE (:product_id IS NULL OR products.product_id = :product_id)
                  AND (:product_name IS NULL OR products.name = :product_name COLLATE NOCASE)
                LIMIT 2
                """,
                details.model_dump(),
            ).fetchall()
        if not rows:
            return ToolError(error="product_not_found", hint="Vui lòng kiểm tra tên hoặc mã SKU của sản phẩm.")
        if len(rows) > 1:
            return ToolError(error="ambiguous_product", hint="Vui lòng cung cấp mã SKU của sản phẩm.")
        if rows[0]["quantity"] is None:
            return ToolError(error="size_not_found", hint="Vui lòng kiểm tra các cỡ của mẫu giày này.")
        return dict(rows[0])

    return run_log.call_tool(GET_PRODUCT_STOCK, arguments, lookup)
