from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAIError

from src import llm, llm_smoke


@pytest.fixture
def settings(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text(
        'API_KEY="mock-only-key"\n'
        "HELPDESK_MODEL=mock-model\n"
        "API_BASE_URL=https://gateway.example/v1\n",
        encoding="utf-8-sig",
    )
    return path


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    client = MagicMock()
    client.return_value.__enter__.return_value.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content='{"ok":true}'))
    ]
    monkeypatch.setattr(llm, "OpenAI", client)
    return client


def test_valid_json(settings, sdk, capsys):
    assert llm_smoke.main(settings) == 0
    sdk.assert_called_once_with(
        api_key="mock-only-key",
        base_url="https://gateway.example/v1",
        timeout=30.0,
        max_retries=0,
    )
    request = sdk.return_value.__enter__.return_value.chat.completions.create
    assert request.call_count == 1
    assert request.call_args.kwargs["model"] == "mock-model"
    assert capsys.readouterr().out.strip() == '{"ok":true}'


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        (None, "tạo tệp .env"),
        (b"\xff", "Không đọc được tệp .env"),
        (b"HELPDESK_MODEL=mock-model\n", "đặt khóa API"),
        (b"API_KEY=your-api-key\n", "đặt khóa API"),
        (b"API_KEY=mock-only-key\n", "đặt HELPDESK_MODEL"),
        (b"API_KEY=mock-only-key\nHELPDESK_MODEL=your-model-id\n", "đặt HELPDESK_MODEL"),
        (
            b"API_KEY=mock-only-key\nHELPDESK_MODEL=mock-model\nAPI_BASE_URL=bad-url\n",
            "đặt API_BASE_URL",
        ),
    ],
)
def test_configuration_errors_do_not_call_provider(tmp_path, sdk, capsys, contents, message):
    path = tmp_path / ".env"
    if contents is not None:
        path.write_bytes(contents)

    assert llm_smoke.main(path) == 2
    sdk.assert_not_called()
    assert message in capsys.readouterr().err


def test_default_provider_uses_openai(settings, sdk):
    settings.write_text("API_KEY=mock-only-key\nHELPDESK_MODEL=mock-model\n", encoding="utf-8")

    assert llm_smoke.main(settings) == 0
    assert sdk.call_args.kwargs["base_url"] == "https://api.openai.com/v1"


@pytest.mark.parametrize("content", [None, "not JSON", '{"ok":"true"}', '{"ok":false}'])
def test_invalid_model_output(settings, sdk, capsys, content):
    request = sdk.return_value.__enter__.return_value.chat.completions.create
    request.return_value.choices[0].message.content = content

    assert llm_smoke.main(settings) == 1
    assert "JSON hợp lệ" in capsys.readouterr().err


def test_empty_provider_choices(settings, sdk, capsys):
    request = sdk.return_value.__enter__.return_value.chat.completions.create
    request.return_value.choices = []

    assert llm_smoke.main(settings) == 1
    assert "JSON hợp lệ" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("status", "hint"),
    [(401, "API_KEY"), (403, "API_KEY"), (404, "HELPDESK_MODEL"), (429, "hạn mức"), (503, "trạng thái dịch vụ")],
)
def test_http_errors_hide_provider_body(settings, sdk, capsys, status, hint):
    request = sdk.return_value.__enter__.return_value.chat.completions.create
    response = httpx.Response(status, request=httpx.Request("POST", "https://gateway.example/v1"))
    request.side_effect = APIStatusError("mock-only-key", response=response, body=None)

    assert llm_smoke.main(settings) == 1
    error = capsys.readouterr().err
    assert f"HTTP {status}" in error
    assert hint in error
    assert "mock-only-key" not in error


@pytest.mark.parametrize(
    ("error_type", "message"),
    [(APITimeoutError, "quá thời gian chờ"), (APIConnectionError, "Không kết nối được")],
)
def test_connection_errors(settings, sdk, capsys, error_type, message):
    request = sdk.return_value.__enter__.return_value.chat.completions.create
    request.side_effect = error_type(request=httpx.Request("POST", "https://gateway.example/v1"))

    assert llm_smoke.main(settings) == 1
    assert message in capsys.readouterr().err


def test_client_error_hides_exception_details(settings, sdk, capsys):
    sdk.side_effect = OpenAIError("mock-only-key")

    assert llm_smoke.main(settings) == 1
    error = capsys.readouterr().err
    assert "kiểm tra cấu hình nhà cung cấp" in error
    assert "mock-only-key" not in error
