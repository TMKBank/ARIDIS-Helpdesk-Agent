"""Shared input, result, and permission contract for helpdesk tools."""

from dataclasses import dataclass
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints, ValidationError


class ToolModel(BaseModel):
    """Base schema for tool arguments and result payloads."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
InputT = TypeVar("InputT", bound=ToolModel)
OutputT = TypeVar("OutputT", bound=ToolModel)


def require_boolean(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError("ok must be a boolean")
    return value


class ToolError(ToolModel):
    ok: Annotated[Literal[False], BeforeValidator(require_boolean)] = False
    error: NonEmptyText
    hint: NonEmptyText


class ToolSuccess(ToolModel, Generic[OutputT]):
    ok: Annotated[Literal[True], BeforeValidator(require_boolean)] = True
    data: OutputT


@dataclass(frozen=True)
class ToolContract(Generic[InputT, OutputT]):
    """Describe a tool and validate its arguments and result payloads."""

    name: str
    purpose: str
    use_when: str
    input_schema: type[InputT]
    output_schema: type[OutputT]
    side_effect_level: Literal[0, 1, 2, 3]
    prerequisites: str

    def validate_input(self, arguments: object) -> InputT | ToolError:
        try:
            return self.input_schema.model_validate(arguments)
        except ValidationError:
            return ToolError(
                error="invalid_input",
                hint="Vui lòng kiểm tra các thông tin bắt buộc và định dạng của chúng.",
            )

    def validate_output(self, payload: object) -> ToolSuccess[OutputT] | ToolError:
        try:
            data = self.output_schema.model_validate(payload)
        except ValidationError:
            return ToolError(
                error="invalid_output",
                hint="Vui lòng thử lại sau hoặc liên hệ bộ phận hỗ trợ.",
            )
        return ToolSuccess(data=data)
