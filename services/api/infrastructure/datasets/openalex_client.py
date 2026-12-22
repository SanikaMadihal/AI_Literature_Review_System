from __future__ import annotations
from typing import Any, Iterable, List, Optional

import httpx

from services.api.domain.entities.paper import Paper


class OpenAlexClient:
    BASE_URL = "https://api.openalex.org"

    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=30.0)

    async def search_works(self, query: str, per_page: int = 10, page: int = 1) -> List[Paper]:
        params = {"search": query, "per_page": per_page, "page": page}
        response = await self.client.get(f"{self.BASE_URL}/works", params=params)
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results", [])
        return [self._map_work_to_paper(work) for work in results]

    async def fetch_by_doi(self, doi: str) -> Optional[Paper]:
        normalized = doi.strip().lower().replace("https://doi.org/", "").replace("doi:", "")
        response = await self.client.get(f"{self.BASE_URL}/works/doi:{normalized}")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        work = response.json()
        return self._map_work_to_paper(work)

    def _map_work_to_paper(self, work: dict[str, Any]) -> Paper:
        doi = work.get("doi")
        abstract = self._extract_abstract(work)
        venue = work.get("host_venue", {}).get("display_name")
        return Paper(
            source="openalex",
            external_id=work.get("id"),
            title=work.get("display_name", "Untitled"),
            abstract=abstract,
            year=work.get("publication_year"),
            venue=venue,
            doi=doi,
            url=work.get("ids", {}).get("openalex") or work.get("openalex_url"),
            full_text=None,
            language="en",
        )

    def _extract_abstract(self, work: dict[str, Any]) -> Optional[str]:
        abstract = work.get("abstract")
        if abstract:
            return abstract.strip()

        inverted_index = work.get("abstract_inverted_index")
        if isinstance(inverted_index, dict):
            words = []
            for term, positions in inverted_index.items():
                for pos in positions:
                    words.append((pos, term))
            return " ".join(term for _, term in sorted(words))

        return None

    async def close(self) -> None:
        await self.client.aclose()
