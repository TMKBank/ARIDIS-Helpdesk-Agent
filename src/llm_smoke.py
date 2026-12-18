"""Run one live LLM request and validate the JSON result."""

import sys
from pathlib import Path

from dotenv import dotenv_values
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, OpenAIError
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, TypeAdapter, ValidationError

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
HTTP_HINTS = {
    400: "Check HELPDESK_MODEL and the provider's Chat Completions support.",
    401: "Check API_KEY and API_BASE_URL in .env.",
    403: "Check API_KEY permissions for the configured model.",
    404: "Check API_BASE_URL and HELPDESK_MODEL in .env.",
    429: "Check the provider's rate limit and quota.",
}


class SmokeResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    ok: bool


def fail(message: str, code: int = 1) -> int:
    print(message, file=sys.stderr)
    return code


def main(env_file: Path = ENV_FILE) -> int:
    try:
        with env_file.open(encoding="utf-8-sig") as stream:
            settings = dotenv_values(stream=stream, interpolate=False)
    except FileNotFoundError:
        return fail("Create .env from .env.example and set API_KEY and HELPDESK_MODEL.", 2)
    except (OSError, UnicodeError):
        return fail("Could not read .env. Check permissions and save the file as UTF-8.", 2)

    api_key = (settings.get("API_KEY") or "").strip()
    if api_key in {"", "your-api-key"}:
        return fail("Set API_KEY in .env to the key issued by your provider.", 2)
    model = (settings.get("HELPDESK_MODEL") or "").strip()
    if model in {"", "your-model-id"}:
        return fail("Set HELPDESK_MODEL in .env to your provider's model ID.", 2)
    configured_url = (settings.get("API_BASE_URL") or "").strip() or "https://api.openai.com/v1"
    try:
        base_url = str(TypeAdapter(AnyHttpUrl).validate_python(configured_url))
    except ValidationError:
        return fail("Set API_BASE_URL in .env to an absolute HTTP or HTTPS API URL.", 2)

    try:
        with OpenAI(api_key=api_key, base_url=base_url, timeout=30.0, max_retries=0) as client:
            completion = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": 'Reply with exactly {"ok":true} as JSON.'}],
            )
    except APITimeoutError:
        return fail("The LLM request timed out. Check the provider's availability.")
    except APIConnectionError:
        return fail("The LLM provider could not be reached. Check the connection and API_BASE_URL.")
    except APIStatusError as error:
        hint = HTTP_HINTS.get(error.status_code, "Check the provider's availability and configuration.")
        return fail(f"The LLM provider returned HTTP {error.status_code}. {hint}")
    except OpenAIError:
        return fail("The LLM client could not complete the request. Check the provider configuration.")

    choices = getattr(completion, "choices", None)
    message = getattr(choices[0], "message", None) if isinstance(choices, list) and choices else None
    content = getattr(message, "content", None)
    try:
        result = SmokeResponse.model_validate_json(content)
    except ValidationError:
        result = None
    if result is None or not result.ok:
        return fail('The model did not return valid JSON matching {"ok":true}.')

    print(result.model_dump_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
