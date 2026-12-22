from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any


class ILLMService(ABC):
    @abstractmethod
    async def generate(self, prompt: str, system: str | None = None) -> str:
        """Call LLM generate endpoint and return response text."""
        ...

    @abstractmethod
    async def generate_structured(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Call LLM generate endpoint with JSON schema format constraint and return parsed JSON."""
        ...

    @abstractmethod
    async def embed(self, text: str) -> list[float]:
        """Call LLM embeddings endpoint and return embedding vector."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Check the health status of the LLM service."""
        ...
