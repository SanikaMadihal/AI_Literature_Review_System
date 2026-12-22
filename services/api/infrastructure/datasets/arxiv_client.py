from __future__ import annotations
import xml.etree.ElementTree as ET
from typing import Any, Iterable, List, Optional

import httpx

from services.api.domain.entities.paper import Paper


class ArXivClient:
    BASE_URL = "http://export.arxiv.org/api/query"

    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=30.0)
        self.namespaces = {
            "atom": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom",
        }

    async def search(self, query: str, max_results: int = 10) -> List[Paper]:
        params = {"search_query": f"all:{query}", "start": 0, "max_results": max_results}
        response = await self.client.get(self.BASE_URL, params=params)
        response.raise_for_status()
        return self._parse_feed(response.text)

    async def fetch_by_id(self, arxiv_id: str) -> Optional[Paper]:
        params = {"id_list": arxiv_id}
        response = await self.client.get(self.BASE_URL, params=params)
        response.raise_for_status()
        papers = self._parse_feed(response.text)
        return papers[0] if papers else None

    def _parse_feed(self, xml_text: str) -> List[Paper]:
        root = ET.fromstring(xml_text)
        entries = root.findall("atom:entry", self.namespaces)
        return [self._map_entry(entry) for entry in entries]

    def _map_entry(self, entry: ET.Element) -> Paper:
        title = self._text(entry.find("atom:title", self.namespaces)) or "Untitled"
        abstract = self._text(entry.find("atom:summary", self.namespaces))
        arxiv_id = self._extract_arxiv_id(entry)
        doi = self._text(entry.find("arxiv:doi", self.namespaces))
        published = self._text(entry.find("atom:published", self.namespaces))
        year = None
        if published:
            year = int(published.split("-")[0])

        link = None
        for link_elem in entry.findall("atom:link", self.namespaces):
            if link_elem.get("rel") == "alternate":
                link = link_elem.get("href")
                break

        return Paper(
            source="arxiv",
            external_id=arxiv_id,
            title=title,
            abstract=abstract,
            year=year,
            venue="arXiv",
            doi=doi,
            url=link,
            full_text=None,
            language="en",
        )

    def _extract_arxiv_id(self, entry: ET.Element) -> Optional[str]:
        id_text = self._text(entry.find("atom:id", self.namespaces))
        if not id_text:
            return None
        return id_text.split("/")[-1]

    def _text(self, element: Optional[ET.Element]) -> Optional[str]:
        if element is None or element.text is None:
            return None
        return element.text.strip()

    async def close(self) -> None:
        await self.client.aclose()
