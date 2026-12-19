"""Shared access to the configured Chat Completions provider."""

from pathlib import Path

from dotenv import dotenv_values
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, OpenAIError
from openai.types.chat import ChatCompletionMessageParam
from pydantic import AnyHttpUrl, TypeAdapter, ValidationError

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
MAX_SCHEMA_RETRIES = 2
HTTP_HINTS = {
    400: "Hãy kiểm tra HELPDESK_MODEL và khả năng hỗ trợ Chat Completions của nhà cung cấp.",
    401: "Hãy kiểm tra API_KEY và API_BASE_URL trong tệp .env.",
    403: "Hãy kiểm tra quyền sử dụng mô hình của API_KEY.",
    404: "Hãy kiểm tra API_BASE_URL và HELPDESK_MODEL trong tệp .env.",
    429: "Hãy kiểm tra giới hạn tần suất và hạn mức của nhà cung cấp.",
}


class LLMError(Exception):
    """A provider or configuration failure with a safe message for the CLI."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def request_text(
    messages: list[ChatCompletionMessageParam], env_file: Path = ENV_FILE
) -> str | None:
    try:
        with env_file.open(encoding="utf-8-sig") as stream:
            settings = dotenv_values(stream=stream, interpolate=False)
    except FileNotFoundError:
        raise LLMError("Hãy tạo tệp .env từ .env.example rồi thiết lập API_KEY và HELPDESK_MODEL.", 2) from None
    except (OSError, UnicodeError):
        raise LLMError("Không đọc được tệp .env. Hãy kiểm tra quyền truy cập và lưu tệp dưới dạng UTF-8.", 2) from None

    api_key = (settings.get("API_KEY") or "").strip()
    if api_key in {"", "your-api-key"}:
        raise LLMError("Hãy đặt khóa API do nhà cung cấp cấp vào API_KEY trong tệp .env.", 2)
    model = (settings.get("HELPDESK_MODEL") or "").strip()
    if model in {"", "your-model-id"}:
        raise LLMError("Hãy đặt HELPDESK_MODEL trong tệp .env thành mã mô hình của nhà cung cấp.", 2)
    configured_url = (settings.get("API_BASE_URL") or "").strip() or "https://api.openai.com/v1"
    try:
        base_url = str(TypeAdapter(AnyHttpUrl).validate_python(configured_url))
    except ValidationError:
        raise LLMError("Hãy đặt API_BASE_URL trong tệp .env thành địa chỉ API đầy đủ dùng HTTP hoặc HTTPS.", 2) from None

    try:
        with OpenAI(api_key=api_key, base_url=base_url, timeout=30.0, max_retries=0) as client:
            completion = client.chat.completions.create(model=model, messages=messages)
    except APITimeoutError:
        raise LLMError("Yêu cầu đến mô hình đã quá thời gian chờ. Hãy kiểm tra trạng thái dịch vụ của nhà cung cấp.") from None
    except APIConnectionError:
        raise LLMError("Không kết nối được với nhà cung cấp mô hình. Hãy kiểm tra đường truyền và API_BASE_URL.") from None
    except APIStatusError as error:
        hint = HTTP_HINTS.get(error.status_code, "Hãy kiểm tra trạng thái dịch vụ và cấu hình nhà cung cấp.")
        raise LLMError(f"Nhà cung cấp mô hình trả về mã HTTP {error.status_code}. {hint}") from None
    except OpenAIError:
        raise LLMError("Không thể hoàn tất yêu cầu đến mô hình. Hãy kiểm tra cấu hình nhà cung cấp.") from None

    choices = getattr(completion, "choices", None)
    message = getattr(choices[0], "message", None) if isinstance(choices, list) and choices else None
    return getattr(message, "content", None)
