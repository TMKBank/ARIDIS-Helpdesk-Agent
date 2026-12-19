"""Order identifiers shared by intent extraction and order verification."""

from typing import Annotated

from pydantic import StringConstraints

OrderNumber = Annotated[str, StringConstraints(pattern=r"^ORD-[0-9]{4,}$")]
PhoneNumber = Annotated[str, StringConstraints(pattern=r"^(\+[1-9][0-9]{7,14}|[0-9]{10})$")]
