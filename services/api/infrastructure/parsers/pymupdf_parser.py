from __future__ import annotations
import asyncio
import re
from pathlib import Path
from typing import Optional

from services.api.domain.entities.paper import Paper


class PyMuPDFParser:
    def __init__(self) -> None:
        try:
            import fitz  # type: ignore
        except ImportError as exc:
            raise ImportError("PyMuPDF is required for PDF fallback parsing") from exc
        self.fitz = fitz

    async def parse_pdf(self, pdf_path: str) -> Paper:
        return await asyncio.to_thread(self._parse_file, pdf_path)

    def _parse_file(self, pdf_path: str) -> Paper:
        path = Path(pdf_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        document = self.fitz.open(path)
        full_text = []
        for page in document:
            page_text = page.get_text("text")
            if page_text:
                full_text.append(page_text.strip())

        raw_text = "\n\n".join(full_text).strip()
        title, abstract = self._extract_title_and_abstract(raw_text)
        metadata = document.metadata or {}

        return Paper(
            source="pdf_upload",
            external_id=None,
            title=title or "Untitled",
            abstract=abstract,
            year=self._extract_year(metadata.get("creationDate") or metadata.get("modDate")),
            venue=metadata.get("producer") or metadata.get("creator"),
            doi=None,
            url=None,
            pdf_path=str(pdf_path),
            full_text=raw_text,
            language="en",
        )

    def _extract_title_and_abstract(self, text: str) -> tuple[Optional[str], Optional[str]]:
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        title = paragraphs[0] if paragraphs else None
        abstract = None
        if len(paragraphs) > 1:
            candidate = paragraphs[1]
            if len(candidate.split()) >= 20:
                abstract = candidate
        if not abstract and len(paragraphs) > 2:
            abstract = paragraphs[2]
        return title, abstract

    def _extract_year(self, date_value: Optional[str]) -> Optional[int]:
        if not date_value:
            return None
        match = re.search(r"(\d{4})", date_value)
        if match:
            return int(match.group(1))
        return None
