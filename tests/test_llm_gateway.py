from unittest.mock import AsyncMock, patch

import httpx
import pytest

from code2doc.config import LLMConfig, LLMModelsConfig
from code2doc.llm_gateway import BudgetExceeded, LLMGateway, TokenUsage


@pytest.fixture
def llm_config():
    return LLMConfig(
        base_url="http://localhost:8000",
        api_key_env="TEST_LLM_KEY",
        models=LLMModelsConfig(strong="qwen-max", weak="qwen-plus"),
        max_tokens_per_run=10000,
        timeout_s=30,
        retries=2,
    )


@pytest.fixture
def mock_response():
    return {
        "choices": [{"message": {"content": '{"result": "test"}'}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    }


@pytest.mark.asyncio
async def test_chat_basic(llm_config, mock_response, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)

    async def mock_post(*args, **kwargs):
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        response = await gateway.chat([{"role": "user", "content": "Hello"}], strength="weak")

        assert response.content == '{"result": "test"}'
        assert response.usage.total_tokens == 150
        assert response.model == "qwen-plus"

    await gateway.close()


@pytest.mark.asyncio
async def test_chat_strong_model(llm_config, mock_response, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)

    async def mock_post(*args, **kwargs):
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        response = await gateway.chat([{"role": "user", "content": "Hello"}], strength="strong")

        assert response.model == "qwen-max"

    await gateway.close()


@pytest.mark.asyncio
async def test_chat_json(llm_config, mock_response, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)

    async def mock_post(*args, **kwargs):
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        result = await gateway.chat_json([{"role": "user", "content": "Hello"}], strength="weak")

        assert result == {"result": "test"}

    await gateway.close()


@pytest.mark.asyncio
async def test_token_tracking(llm_config, mock_response, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)

    async def mock_post(*args, **kwargs):
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        await gateway.chat([{"role": "user", "content": "Hello"}])
        await gateway.chat([{"role": "user", "content": "World"}])

        usage = gateway.get_token_usage()
        assert usage.total_tokens == 300
        assert usage.input_tokens == 200
        assert usage.output_tokens == 100

    await gateway.close()


@pytest.mark.asyncio
async def test_budget_exceeded(llm_config, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    llm_config.max_tokens_per_run = 100
    gateway = LLMGateway(llm_config)

    mock_response = {
        "choices": [{"message": {"content": '{"result": "test"}'}}],
        "usage": {"prompt_tokens": 60, "completion_tokens": 50, "total_tokens": 110},
    }

    async def mock_post(*args, **kwargs):
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        with pytest.raises(BudgetExceeded) as exc_info:
            await gateway.chat([{"role": "user", "content": "Hello"}])

        assert exc_info.value.used == 110
        assert exc_info.value.limit == 100

    await gateway.close()


@pytest.mark.asyncio
async def test_retry_on_failure(llm_config, mock_response, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)

    call_count = 0

    async def mock_post(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise httpx.RequestError("Connection failed")
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        response = await gateway.chat([{"role": "user", "content": "Hello"}])
        assert response.content == '{"result": "test"}'
        assert call_count == 3

    await gateway.close()


def test_token_usage_model():
    usage = TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150)
    assert usage.input_tokens == 100
    assert usage.output_tokens == 50
    assert usage.total_tokens == 150


@pytest.mark.asyncio
async def test_reset_token_usage(llm_config, mock_response, monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")

    gateway = LLMGateway(llm_config)

    async def mock_post(*args, **kwargs):
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = lambda: None
        return mock_resp

    with patch.object(gateway.client, "post", side_effect=mock_post):
        await gateway.chat([{"role": "user", "content": "Hello"}])
        assert gateway.get_token_usage().total_tokens == 150

        gateway.reset_token_usage()
        assert gateway.get_token_usage().total_tokens == 0

    await gateway.close()
