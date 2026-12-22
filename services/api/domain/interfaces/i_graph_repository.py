from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

from services.api.domain.entities.paper import Paper
from services.api.domain.entities.author import Author


class IGraphRepository(ABC):
    @abstractmethod
    async def upsert_paper_node(self, paper: Paper) -> None:
        """Upsert a Paper node in the graph database."""
        ...

    @abstractmethod
    async def upsert_author_node(self, author: Author) -> None:
        """Upsert an Author node in the graph database."""
        ...

    @abstractmethod
    async def upsert_citation_edge(self, source_id: UUID, target_id: UUID, context: str) -> None:
        """Create a CITES directed relationship from source paper to target paper."""
        ...

    @abstractmethod
    async def get_citation_subgraph(self, paper_id: UUID, depth: int) -> dict[str, Any]:
        """Retrieve the citation subgraph centered around paper_id up to depth."""
        ...

    @abstractmethod
    async def get_co_author_network(self, author_id: UUID) -> dict[str, Any]:
        """Retrieve the co-author collaboration network for author_id."""
        ...

    @abstractmethod
    async def run_pagerank(self) -> list[dict[str, Any]]:
        """Run PageRank algorithm over the paper citation graph and return ranked papers."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the graph database driver session/connections."""
        ...
