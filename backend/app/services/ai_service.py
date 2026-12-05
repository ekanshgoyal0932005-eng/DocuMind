
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import time
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

import litellm

from app.core.config import Settings

logger = logging.getLogger(__name__)

litellm.suppress_debug_info = True


class AIConfigurationError(RuntimeError):
    """Raised when the requested AI model is unsupported or unavailable."""


class AIService:
    """Provider-agnostic AI gateway powered by LiteLLM."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._sync_env_keys()

    def _sync_env_keys(self) -> None:
        configured_keys = {
            "GEMINI_API_KEY": self.settings.gemini_api_key,
            "OPENAI_API_KEY": self.settings.openai_api_key,
            "ANTHROPIC_API_KEY": self.settings.anthropic_api_key,
        }

        for env_name, key in configured_keys.items():
            if key and not key.startswith("replace_"):
                os.environ[env_name] = key

    @staticmethod
    def _provider_for_model(model: str) -> str | None:
        target = model.strip().lower()

        if target.startswith(("gemini/", "gemini-")):
            return "gemini"

        if target.startswith(("openai/", "gpt-", "o1", "o3", "o4")):
            return "openai"

        if target.startswith(("anthropic/", "claude-")):
            return "anthropic"

        return None

    def _generation_kwargs(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        timeout: int,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "timeout": timeout,
        }

        if self._provider_for_model(model) != "gemini":
            kwargs["temperature"] = temperature

        return kwargs

    def has_key_for_model(self, model: str | None = None) -> bool:
        target = model or self.settings.primary_llm_model
        provider = self._provider_for_model(target)

        if provider == "gemini":
            key = os.environ.get("GEMINI_API_KEY") or self.settings.gemini_api_key
        elif provider == "openai":
            key = os.environ.get("OPENAI_API_KEY") or self.settings.openai_api_key
        elif provider == "anthropic":
            key = os.environ.get("ANTHROPIC_API_KEY") or self.settings.anthropic_api_key
        else:
            return False

        return bool(key and not key.startswith("replace_"))

    def _require_key(self, model: str) -> None:
        if not self._provider_for_model(model):
            raise AIConfigurationError("The requested AI model is not supported.")

        if not self.has_key_for_model(model):
            raise AIConfigurationError(
                "The API key for the requested AI provider is not configured."
            )

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        model = self.settings.embedding_model
        self._require_key(model)

        vectors: list[list[float]] = []
        expected_dimension = self.settings.embedding_dimension

        token_budget = 24000
        max_batch_tokens = 6000
        max_batch_size = 32
        window_seconds = 60.0

        usage: deque[tuple[float, int]] = deque()
        batches: list[list[str]] = []
        current_batch: list[str] = []
        current_tokens = 0

        for text in texts:
            estimated_tokens = max(1, math.ceil(len(text) / 2))

            if estimated_tokens > max_batch_tokens:
                raise RuntimeError(
                    "A document chunk exceeds the safe embedding batch size."
                )

            if current_batch and (
                len(current_batch) >= max_batch_size
                or current_tokens + estimated_tokens > max_batch_tokens
            ):
                batches.append(current_batch)
                current_batch = []
                current_tokens = 0

            current_batch.append(text)
            current_tokens += estimated_tokens

        if current_batch:
            batches.append(current_batch)

        for batch in batches:
            batch_tokens = sum(
                max(1, math.ceil(len(text) / 2))
                for text in batch
            )

            while True:
                now = time.monotonic()

                while usage and now - usage[0][0] >= window_seconds:
                    usage.popleft()

                used_tokens = sum(tokens for _, tokens in usage)

                if used_tokens + batch_tokens <= token_budget:
                    break

                wait_time = max(
                    1.0,
                    window_seconds - (now - usage[0][0]) + 1.0,
                )

                logger.info(
                    "Embedding quota pacing: waiting %.1f seconds.",
                    wait_time,
                )
                await asyncio.sleep(wait_time)

            for attempt in range(3):
                try:
                    response = await litellm.aembedding(
                        model=model,
                        input=batch,
                        dimensions=expected_dimension,
                        timeout=30,
                    )
                    break

                except litellm.RateLimitError:
                    if attempt == 2:
                        raise

                    wait_time = 60 * (attempt + 1)

                    logger.warning(
                        "Embedding rate limit reached. Retrying in %s seconds.",
                        wait_time,
                    )
                    await asyncio.sleep(wait_time)

            batch_vectors = [
                list(item["embedding"])
                for item in response.data
            ]

            if len(batch_vectors) != len(batch):
                raise RuntimeError(
                    "Embedding provider returned an invalid vector count."
                )

            for vector in batch_vectors:
                if len(vector) != expected_dimension:
                    raise RuntimeError(
                        "Embedding provider returned an invalid vector dimension."
                    )

                if not all(
                    isinstance(value, (int, float)) and math.isfinite(value)
                    for value in vector
                ):
                    raise RuntimeError(
                        "Embedding provider returned invalid vector values."
                    )

            vectors.extend(batch_vectors)
            usage.append((time.monotonic(), batch_tokens))

        return vectors

    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
    ) -> str:
        target_model = model or self.settings.primary_llm_model
        self._require_key(target_model)

        kwargs = self._generation_kwargs(
            model=target_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=45,
        )

        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = await litellm.acompletion(**kwargs)
        content = response.choices[0].message.content or ""

        if isinstance(content, list):
            content = "".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict)
            )

        return str(content).strip()

    async def complete_json(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 3000,
    ) -> dict[str, Any]:
        raw = await self.complete(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
        )

        return self._parse_json_response(raw)

    async def stream_complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        target_model = model or self.settings.primary_llm_model
        self._require_key(target_model)

        kwargs = self._generation_kwargs(
            model=target_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=45,
        )
        kwargs["stream"] = True

        response = await litellm.acompletion(**kwargs)

        async for chunk in response:
            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta.content

            if isinstance(delta, str) and delta:
                yield delta
            elif isinstance(delta, list):
                for item in delta:
                    if isinstance(item, dict) and item.get("text"):
                        yield item["text"]

    @staticmethod
    def _parse_json_response(raw: str) -> dict[str, Any]:
        cleaned = raw.strip()
        fence_match = re.search(
            r"```(?:json)?\s*(.*?)\s*```",
            cleaned,
            re.DOTALL,
        )

        if fence_match:
            cleaned = fence_match.group(1)

        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {"data": parsed}
        except json.JSONDecodeError as exc:
            logger.warning("AI returned malformed JSON.")
            raise ValueError("AI model returned malformed JSON output.") from exc
