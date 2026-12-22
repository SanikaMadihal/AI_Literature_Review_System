from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any
from services.api.domain.entities.paper import Paper


class IPaperRepository(ABC):
    @abstractmethod
    async def save(self, paper: Paper) -> Paper:
        ...

    @abstractmethod
    async def get_by_id(self, paper_id: str) -> Paper | None:
        ...

    @abstractmethod
    async def get_by_doi(self, doi: str) -> Paper | None:
        ...

    @abstractmethod
    async def list_all(self, filters: dict[str, Any] | None = None) -> list[Paper]:
        ...

    @abstractmethod
    async def delete(self, paper_id: str) -> None:
        ...
