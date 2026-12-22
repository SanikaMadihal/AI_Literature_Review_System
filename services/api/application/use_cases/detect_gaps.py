"""Use case: Detect research gaps across a corpus of papers using an LLM.

Aggregates content from selected papers, constructs a gap-detection prompt,
calls the LLM, and parses the response into ResearchGap entities.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from services.api.domain.entities.research_gap import ResearchGap
from services.api.domain.interfaces.i_llm_service import ILLMService
from services.api.domain.interfaces.i_paper_repository import IPaperRepository
from shared.events import GapsDetected, event_bus
from shared.logging import get_logger

logger = get_logger("use_cases.detect_gaps")

# Maximum characters of corpus text sent to the LLM in a single prompt
_MAX_CORPUS_CHARS = 12_000

# Prompt template for gap detection
_GAP_DETECTION_PROMPT = """\
You are a research methodology expert. Analyse the following collection of \
paper abstracts and excerpts, then identify research gaps — areas that are \
under-explored, contradictions between studies, and opportunities for future \
work.

--- CORPUS START ---
{corpus}
--- CORPUS END ---

Return your answer as a JSON array. Each element must have the keys:
  "description" (string): a concise description of the gap,
  "severity" (string): one of "high", "medium", or "low",
  "evidence" (list of strings): short excerpts or paper titles that support this gap.

Return ONLY valid JSON with no extra commentary.
"""


class DetectGapsUseCase:
    """Orchestrates LLM-based research gap detection across a paper corpus."""

    def __init__(
        self,
        paper_repo: IPaperRepository,
        llm_service: ILLMService,
    ) -> None:
        self.paper_repo = paper_repo
        self.llm_service = llm_service

    async def execute(
        self,
        paper_ids: Optional[List[str]] = None,
    ) -> List[ResearchGap]:
        """Detect research gaps.

        Parameters
        ----------
        paper_ids:
            Specific paper UUIDs to analyse. If ``None`` or empty, all papers
            in the repository are used (up to a reasonable limit).

        Returns
        -------
        List[ResearchGap]
            Identified research gaps with severity and supporting evidence.
        """

        logger.info("detect_gaps.started", paper_ids=paper_ids)

        # 1. Gather papers
        if paper_ids:
            papers = []
            for pid in paper_ids:
                paper = await self.paper_repo.get_by_id(pid)
                if paper is not None:
                    papers.append(paper)
        else:
            papers = await self.paper_repo.list_all({"limit": 50, "offset": 0})

        if not papers:
            logger.warning("detect_gaps.no_papers")
            return []

        resolved_ids = [p.id for p in papers if p.id]

        # 2. Build corpus text (abstracts preferred; fall back to truncated full_text)
        segments: List[str] = []
        char_budget = _MAX_CORPUS_CHARS
        for paper in papers:
            text = paper.abstract or (paper.full_text or "")[:2000]
            if not text:
                continue
            header = f"[{paper.title}]"
            segment = f"{header}\n{text}\n"
            if char_budget - len(segment) < 0:
                break
            segments.append(segment)
            char_budget -= len(segment)

        if not segments:
            logger.warning("detect_gaps.empty_corpus")
            return []

        corpus = "\n".join(segments)

        # 3. Call LLM
        prompt = _GAP_DETECTION_PROMPT.format(corpus=corpus)
        raw_response = await self.llm_service.generate(prompt, max_tokens=2048)

        # 4. Parse LLM response into ResearchGap entities
        gaps = self._parse_gaps(raw_response)

        # 5. Publish domain event
        event_bus.publish(
            GapsDetected(
                gap_count=len(gaps),
                paper_ids=resolved_ids,
            )
        )

        logger.info("detect_gaps.completed", gap_count=len(gaps))
        return gaps

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_gaps(raw: str) -> List[ResearchGap]:
        """Best-effort parse of LLM JSON output into ResearchGap entities."""
        import json

        # Strip markdown code fences if present
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)

        try:
            items: List[Dict[str, Any]] = json.loads(text)
        except json.JSONDecodeError:
            # Attempt to extract a JSON array from the response
            start = text.find("[")
            end = text.rfind("]")
            if start != -1 and end != -1:
                try:
                    items = json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    return []
            else:
                return []

        gaps: List[ResearchGap] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            description = item.get("description", "")
            severity = item.get("severity", "medium")
            evidence = item.get("evidence", [])
            if description:
                gaps.append(
                    ResearchGap(
                        description=description,
                        severity=severity,
                        evidence=evidence if isinstance(evidence, list) else [str(evidence)],
                    )
                )

        return gaps
