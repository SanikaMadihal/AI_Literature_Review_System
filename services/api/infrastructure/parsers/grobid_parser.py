from __future__ import annotations
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import httpx

from services.api.domain.entities.paper import Paper


class GROBIDParser:
    def __init__(self, grobid_url: str) -> None:
        self.grobid_url = str(grobid_url).rstrip("/")
        self.endpoint = f"{self.grobid_url}/api/processFulltextDocument"
        self.namespaces = {"tei": "http://www.tei-c.org/ns/1.0"}

    async def parse_pdf(self, pdf_path: str) -> Paper:
        path = Path(pdf_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        async with httpx.AsyncClient(timeout=120.0) as client:
            with path.open("rb") as file_obj:
                response = await client.post(
                    self.endpoint,
                    files={"input": (path.name, file_obj, "application/pdf")},
                )

        response.raise_for_status()
        tei_xml = response.text
        return self._parse_tei(tei_xml, pdf_path)

    def _text(self, element: Optional[ET.Element]) -> Optional[str]:
        if element is None:
            return None
        return " ".join(element.itertext()).strip() or None

    def _parse_tei(self, tei_xml: str, pdf_path: str) -> Paper:
        root = ET.fromstring(tei_xml)
        title = self._text(root.find(".//tei:titleStmt/tei:title", self.namespaces))
        if title is None:
            title = self._text(root.find(".//tei:title", self.namespaces)) or "Untitled"

        abstract = self._text(root.find(".//tei:abstract", self.namespaces))
        doi = self._text(root.find(".//tei:idno[@type='DOI']", self.namespaces))
        url = self._text(root.find(".//tei:idno[@type='URI']", self.namespaces))
        year = None
        date_node = root.find(".//tei:publicationStmt/tei:date", self.namespaces)
        if date_node is not None and date_node.text:
            try:
                year = int(date_node.text.strip().split("-")[0])
            except ValueError:
                year = None

        venue = self._text(root.find(".//tei:sourceDesc//tei:title", self.namespaces))
        body_paragraphs = root.findall(".//tei:text//tei:body//tei:p", self.namespaces)
        full_text = "\n\n".join(filter(None, (self._text(p) for p in body_paragraphs)))
        if not full_text:
            body_text = root.find(".//tei:text//tei:body", self.namespaces)
            full_text = self._text(body_text) or ""

        return Paper(
            source="pdf_upload",
            external_id=doi,
            title=title,
            abstract=abstract,
            year=year,
            venue=venue,
            doi=doi,
            url=url,
            pdf_path=str(pdf_path),
            full_text=full_text,
            language="en",
        )
