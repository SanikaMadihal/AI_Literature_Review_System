from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List, Optional

from services.api.domain.entities.author import Author


class IAuthorRepository(ABC):
    @abstractmethod
    async def save(self, author: Author) -> Author:
        ...

    @abstractmethod
    async def get_by_id(self, author_id: str) -> Optional[Author]:
        ...

    @abstractmethod
    async def get_by_name(self, name: str) -> Optional[Author]:
        ...

    @abstractmethod
    async def list_by_paper_id(self, paper_id: str) -> List[Author]:
        ...

    @abstractmethod
    async def delete(self, author_id: str) -> None:
        ...
