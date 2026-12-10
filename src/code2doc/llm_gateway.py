from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
from pydantic import BaseModel

from code2doc.config import LLMConfig


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    content: str
    usage: TokenUsage
    model: str
    latency_s: float


class BudgetExceeded(Exception):
    def __init__(self, used: int, limit: int):
        self.used = used
        self.limit = limit
        super().__init__(f"Token budget exceeded: {used} > {limit}")


class LLMGateway:
    def __init__(self, config: LLMConfig):
        self.config = config
        self.client = httpx.AsyncClient(timeout=config.timeout_s)
        self.session_tokens = TokenUsage()
        self.max_tokens = config.max_tokens_per_run

    async def close(self):
        await self.client.aclose()

    def _get_model(self, strength: str = "weak") -> str:
        if strength == "strong":
            return self.config.models.strong
        return self.config.models.weak

    def _check_budget(self, tokens: int):
        if self.session_tokens.total_tokens + tokens > self.max_tokens:
            raise BudgetExceeded(self.session_tokens.total_tokens + tokens, self.max_tokens)

    def _record_usage(self, usage: TokenUsage):
        self.session_tokens.input_tokens += usage.input_tokens
        self.session_tokens.output_tokens += usage.output_tokens
        self.session_tokens.total_tokens += usage.total_tokens

    async def _call_with_retry(
        self,
        model: str,
        messages: list[dict[str, str]],
        response_format: dict | None = None,
    ) -> dict[str, Any]:
        api_key = self.config.get_api_key()
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
        }
        if response_format:
            payload["response_format"] = response_format

        last_error = None
        for attempt in range(self.config.retries + 1):
            try:
                response = await self.client.post(
                    f"{self.config.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                return await response.json()
            except (httpx.HTTPStatusError, httpx.RequestError) as e:
                last_error = e
                if attempt < self.config.retries:
                    wait_time = 2**attempt
                    await asyncio.sleep(wait_time)

        raise last_error

    async def chat(
        self,
        messages: list[dict[str, str]],
        strength: str = "weak",
        response_format: dict | None = None,
    ) -> LLMResponse:
        model = self._get_model(strength)
        start_time = time.time()

        result = await self._call_with_retry(model, messages, response_format)
        latency = time.time() - start_time

        usage_data = result.get("usage", {})
        usage = TokenUsage(
            input_tokens=usage_data.get("prompt_tokens", 0),
            output_tokens=usage_data.get("completion_tokens", 0),
            total_tokens=usage_data.get("total_tokens", 0),
        )

        self._check_budget(usage.total_tokens)
        self._record_usage(usage)

        content = result["choices"][0]["message"]["content"]

        return LLMResponse(
            content=content,
            usage=usage,
            model=model,
            latency_s=latency,
        )

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        strength: str = "weak",
    ) -> dict[str, Any]:
        response = await self.chat(
            messages,
            strength=strength,
            response_format={"type": "json_object"},
        )
        return json.loads(response.content)

    def get_token_usage(self) -> TokenUsage:
        return self.session_tokens

    def reset_token_usage(self):
        self.session_tokens = TokenUsage()
