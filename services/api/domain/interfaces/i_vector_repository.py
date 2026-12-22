from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any


class IVectorRepository(ABC):
    @abstractmethod
    async def upsert(self, id: str, embedding: list[float], metadata: dict[str, Any]) -> None:
        ...

    @abstractmethod
    async def query(self, query_embedding: list[float], top_k: int = 10) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def delete(self, id: str) -> None:
        ...

    @abstractmethod
    async def upsert_chunks(self, paper_id: str, chunks: list[dict[str, Any]]) -> None:
        ...

    @abstractmethod
    async def query_similar(
        self,
        query_embedding: list[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def delete_by_paper_id(self, paper_id: str) -> None:
        ...
