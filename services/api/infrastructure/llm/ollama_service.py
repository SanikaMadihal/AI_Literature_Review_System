from __future__ import annotations
import asyncio
import json
from typing import Any, List
import httpx

from services.api.domain.interfaces.i_llm_service import ILLMService
from shared.config import Settings
from shared.exceptions import LLMParseError, ExternalServiceError, LLMUnavailableError
from shared.logging import get_logger

logger = get_logger("infrastructure.llm.ollama_service")


class OllamaService(ILLMService):
    _failure_count = 0
    _last_failure_time = 0.0

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self.base_url = str(self.settings.ollama_url).rstrip("/")
        self.model_name = self.settings.ollama_model

    @classmethod
    def _check_circuit(cls) -> None:
        import time
        if cls._failure_count >= 3:
            time_since_failure = time.time() - cls._last_failure_time
            if time_since_failure < 30.0:
                logger.warning(
                    "ollama.circuit_breaker.open",
                    failure_count=cls._failure_count,
                    time_remaining=30.0 - time_since_failure
                )
                raise LLMUnavailableError("Ollama service is temporarily unavailable due to open circuit breaker.")

    async def _request_with_retry(self, method: str, path: str, **kwargs) -> httpx.Response:
        self._check_circuit()
        url = f"{self.base_url}{path}"
        attempts = 3
        delay = 1.0
        for attempt in range(attempts):
            try:
                # 120 seconds timeout per request (LLM can be slow)
                async with httpx.AsyncClient(timeout=120.0) as client:
                    response = await client.request(method, url, **kwargs)
                    response.raise_for_status()
                    # Reset failure count on success
                    OllamaService._failure_count = 0
                    return response
            except httpx.HTTPError as exc:
                if attempt == attempts - 1:
                    import time
                    OllamaService._failure_count += 1
                    OllamaService._last_failure_time = time.time()
                    logger.error(
                        "ollama.request.failed_all_attempts",
                        url=url,
                        error=str(exc),
                        failure_count=OllamaService._failure_count
                    )
                    raise ExternalServiceError(
                        f"Ollama request failed after {attempts} attempts: {str(exc)}"
                    ) from exc
                logger.warning(
                    "ollama.request.failed_attempt",
                    url=url,
                    attempt=attempt + 1,
                    error=str(exc)
                )
                await asyncio.sleep(delay)
                delay *= 2.0
        raise ExternalServiceError("Ollama request failed: unexpected exit of retry loop")


    async def generate(self, prompt: str, system: str | None = None) -> str:
        """POST /api/generate with stream=False. Returns response text string."""
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False
        }
        if system:
            payload["system"] = system

        logger.info("ollama.generate.started", model=self.model_name)
        response = await self._request_with_retry("POST", "/api/generate", json=payload)
        data = response.json()
        result = data.get("response", "")
        logger.info("ollama.generate.completed", length=len(result))
        return result

    async def generate_structured(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """POST /api/generate with format="json". Parses and returns JSON response."""
        # Ollama accepts a format schema or just "json" format constraint.
        # Format="json" tells Ollama to output valid JSON.
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "format": "json",
            "stream": False
        }

        logger.info("ollama.generate_structured.started", model=self.model_name)
        response = await self._request_with_retry("POST", "/api/generate", json=payload)
        data = response.json()
        response_text = data.get("response", "").strip()

        try:
            parsed = json.loads(response_text)
            if not isinstance(parsed, dict):
                # If it's a list or other types, wrap it or raise
                if isinstance(parsed, list):
                    parsed = {"items": parsed}
                else:
                    raise ValueError("Structured response is not a JSON object")
            logger.info("ollama.generate_structured.completed")
            return parsed
        except (json.JSONDecodeError, ValueError) as exc:
            logger.error("ollama.generate_structured.parse_failed", text=response_text)
            raise LLMParseError(
                f"Ollama structured response was not valid JSON: {response_text}"
            ) from exc

    async def embed(self, text: str) -> list[float]:
        """POST /api/embeddings. Returns embedding vector."""
        payload = {
            "model": self.model_name,
            "prompt": text
        }
        logger.info("ollama.embed.started", model=self.model_name)
        response = await self._request_with_retry("POST", "/api/embeddings", json=payload)
        data = response.json()
        vector = data.get("embedding", [])
        logger.info("ollama.embed.completed", dimension=len(vector))
        return vector

    async def health_check(self) -> bool:
        """GET /api/tags. Returns True if Ollama is reachable."""
        try:
            # Short timeout for simple health check
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.get(f"{self.base_url}/api/tags")
                return res.status_code == 200
        except Exception as e:
            logger.warning("ollama.health_check.failed", error=str(e))
            return False
