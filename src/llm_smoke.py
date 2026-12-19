"""Run one live LLM request and validate the JSON result."""

import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from src.llm import ENV_FILE, LLMError, request_text


class SmokeResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    ok: bool


def fail(message: str, code: int = 1) -> int:
    print(message, file=sys.stderr)
    return code


def main(env_file: Path = ENV_FILE) -> int:
    try:
        content = request_text(
            [{"role": "user", "content": 'Chỉ trả về đúng {"ok":true} dưới dạng JSON.'}],
            env_file,
        )
    except LLMError as error:
        return fail(str(error), error.exit_code)

    try:
        result = SmokeResponse.model_validate_json(content)
    except ValidationError:
        result = None
    if result is None or not result.ok:
        return fail('Mô hình không trả về JSON hợp lệ theo mẫu {"ok":true}.')

    print(result.model_dump_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
