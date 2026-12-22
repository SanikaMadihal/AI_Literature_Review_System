"""Use case: Extract structured metadata from a paper using an LLM.

Fetches a paper's full text, calls the LLM service to extract structured
metadata (keywords, methodology, findings, authors), persists updates back
to the paper record, and links any detected authors.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from services.api.domain.entities.author import Author
from services.api.domain.entities.paper import Paper
from services.api.domain.interfaces.i_llm_service import ILLMService
from services.api.domain.interfaces.i_paper_repository import IPaperRepository
from services.api.domain.interfaces.i_author_repository import IAuthorRepository
from shared.events import MetadataExtracted, event_bus
from shared.logging import get_logger

logger = get_logger("use_cases.extract_metadata")


# ---------------------------------------------------------------------------
# Response DTO
# ---------------------------------------------------------------------------

class ExtractedMetadataDTO(BaseModel):
    paper_id: str = Field(...)
    keywords: List[str] = Field(default_factory=list)
    methodology: Optional[str] = None
    findings: Optional[str] = None
    authors_detected: List[str] = Field(default_factory=list)
    fields_extracted: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Use case
# ---------------------------------------------------------------------------

class ExtractMetadataUseCase:
    """Orchestrates LLM-based metadata extraction for a single paper."""

    def __init__(
        self,
        paper_repo: IPaperRepository,
        llm_service: ILLMService,
        author_repo: Optional[IAuthorRepository] = None,
    ) -> None:
        self.paper_repo = paper_repo
        self.llm_service = llm_service
        self.author_repo = author_repo

    async def execute(self, paper_id: str) -> ExtractedMetadataDTO:
        """Run metadata extraction for *paper_id* and return a summary DTO."""

        logger.info("extract_metadata.started", paper_id=paper_id)

        # 1. Fetch paper
        paper = await self.paper_repo.get_by_id(paper_id)
        if paper is None:
            raise ValueError(f"Paper not found: {paper_id}")

        text = paper.full_text or paper.abstract or ""
        if not text:
            raise ValueError(f"Paper {paper_id} has no text content to analyse")

        # 2. Call LLM for structured extraction
        structured: Dict[str, Any] = await self.llm_service.extract_structured_summary(text)

        # 3. Determine which fields were actually extracted
        fields_extracted: List[str] = []
        keywords: List[str] = structured.get("keywords", [])
        methodology: Optional[str] = structured.get("methodology")
        findings: Optional[str] = structured.get("findings")
        author_names: List[str] = structured.get("authors", [])

        if keywords:
            fields_extracted.append("keywords")
        if methodology:
            fields_extracted.append("methodology")
        if findings:
            fields_extracted.append("findings")
        if author_names:
            fields_extracted.append("authors")

        # 4. Persist enriched metadata back to paper (using venue as a
        #    lightweight storage for extracted keywords until a dedicated
        #    column is available)
        updated_abstract = paper.abstract or ""
        if findings and findings not in updated_abstract:
            # Append findings summary to abstract if it adds new information
            updated_abstract = f"{updated_abstract}\n\n[Extracted Findings] {findings}".strip()

        updated_paper = paper.copy(update={"abstract": updated_abstract})
        await self.paper_repo.save(updated_paper)

        # 5. Create / link authors if an author repository is available
        if self.author_repo and author_names:
            for name in author_names:
                existing = await self.author_repo.get_by_name(name)
                if existing is None:
                    author = Author(name=name, paper_ids=[paper_id])
                    await self.author_repo.save(author)
                else:
                    if paper_id not in existing.paper_ids:
                        existing.paper_ids.append(paper_id)
                        await self.author_repo.save(existing)

        # 6. Publish domain event
        event_bus.publish(
            MetadataExtracted(
                paper_id=paper_id,
                fields_extracted=fields_extracted,
            )
        )

        logger.info(
            "extract_metadata.completed",
            paper_id=paper_id,
            fields=fields_extracted,
        )

        return ExtractedMetadataDTO(
            paper_id=paper_id,
            keywords=keywords,
            methodology=methodology,
            findings=findings,
            authors_detected=author_names,
            fields_extracted=fields_extracted,
        )
