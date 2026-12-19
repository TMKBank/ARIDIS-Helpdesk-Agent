"""Product fields shared by intent extraction and stock lookup."""

from typing import Annotated

from pydantic import Field, StringConstraints

ProductID = Annotated[str, StringConstraints(pattern=r"^SKU-[0-9]{3,}$")]
ProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
ShoeSize = Annotated[int, Field(gt=0)]
