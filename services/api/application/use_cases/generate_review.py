from __future__ import annotations
import uuid
import json
from datetime import datetime
from typing import Optional, List, Dict
from uuid import UUID

from services.api.domain.entities.literature_review import LiteratureReview
from services.api.domain.entities.theme import Theme
from services.api.domain.entities.research_gap import ResearchGap
from services.api.domain.interfaces.i_vector_repository import IVectorRepository
from services.api.domain.interfaces.i_graph_repository import IGraphRepository
from services.api.domain.interfaces.i_llm_service import ILLMService
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.api.infrastructure.analytics.bertopic_service import BERTopicService
from services.api.application.dto.review_dto import ReviewRequest
from services.api.infrastructure.embeddings.bge_m3_service import BGEM3Service
from shared.logging import get_logger

logger = get_logger("application.use_cases.generate_review")

class GenerateLiteratureReviewUseCase:
    def __init__(
        self,
        vector_repo: IVectorRepository,
        graph_repo: IGraphRepository,
        llm_service: ILLMService,
        postgres_repo: PostgresPaperRepository,
        bertopic_service: BERTopicService,
    ) -> None:
        self.vector_repo = vector_repo
        self.graph_repo = graph_repo
        self.llm_service = llm_service
        self.postgres_repo = postgres_repo
        self.bertopic_service = bertopic_service

    async def execute(self, request: ReviewRequest) -> LiteratureReview:
        logger.info("literature_review.generation.started", query=request.query)

        # Step 1 — Retrieval
        # 1.1 Embed the query
        try:
            query_embedding = BGEM3Service().embed_query(request.query)
        except Exception as e:
            logger.warning("bge_m3.embed_query.failed_falling_back_to_llm", error=str(e))
            query_embedding = await self.llm_service.embed(request.query)

        # 1.2 Query ChromaDB for top-k relevant chunks (k=20)
        filters = None
        if request.paper_ids:
            if len(request.paper_ids) == 1:
                filters = {"paper_id": str(request.paper_ids[0])}
            else:
                filters = {"paper_id": {"$in": [str(pid) for pid in request.paper_ids]}}

        chunks = []
        try:
            chunks = await self.vector_repo.query_similar(query_embedding, top_k=20, filters=filters)
        except Exception as e:
            logger.error("chromadb.query.failed", error=str(e))

        # 1.3 Fetch citation subgraph from Neo4j for context
        retrieved_paper_ids = list(dict.fromkeys([chunk["paper_id"] for chunk in chunks if chunk.get("paper_id")]))
        target_paper_ids = request.paper_ids if request.paper_ids else [UUID(pid) for pid in retrieved_paper_ids[:5]]
        
        citation_subgraphs = []
        for pid in target_paper_ids:
            try:
                subg = await self.graph_repo.get_citation_subgraph(pid, depth=2)
                if subg:
                    citation_subgraphs.append(subg)
            except Exception as e:
                logger.warning("neo4j.get_citation_subgraph.failed", paper_id=str(pid), error=str(e))

        # 1.4 Fetch paper analyses from postgres for structured data
        paper_analyses = []
        analysis_paper_ids = request.paper_ids if request.paper_ids else [UUID(pid) for pid in retrieved_paper_ids]
        for pid in analysis_paper_ids:
            try:
                analysis = await self.postgres_repo.get_analysis(pid)
                if analysis:
                    paper_analyses.append(analysis)
            except Exception as e:
                logger.warning("postgres.get_analysis.failed", paper_id=str(pid), error=str(e))

        # Step 2 — Context assembly
        # 2.1 Get PageRank context
        citation_context = []
        try:
            pagerank_results = await self.graph_repo.run_pagerank()
            citation_context = pagerank_results[:10]
        except Exception as e:
            logger.warning("neo4j.run_pagerank.failed", error=str(e))

        # 2.2 Get research gaps
        research_gaps = []
        try:
            research_gaps = await self.postgres_repo.get_research_gaps(limit=50)
        except Exception as e:
            logger.warning("postgres.get_research_gaps.failed", error=str(e))

        # 2.3 Get themes from BERTopic / SQL
        themes = []
        try:
            await self.postgres_repo.connect()
            assert self.postgres_repo.pool is not None
            async with self.postgres_repo.pool.acquire() as conn:
                tbl_exists = await conn.fetchval(
                    "SELECT EXISTS (SELECT FROM pg_tables WHERE tablename = 'themes');"
                )
                if tbl_exists:
                    rows = await conn.fetch("SELECT * FROM themes LIMIT 20;")
                    for row in rows:
                        themes.append(
                            Theme(
                                id=str(row["id"]),
                                label=row["label"],
                                keywords=list(row["keywords"]) if row["keywords"] else [],
                                description=row["description"],
                                paper_count=row["paper_count"]
                            )
                        )
        except Exception as e:
            logger.warning("fetch_themes_sql.failed", error=str(e))

        if not themes:
            try:
                info = self.bertopic_service.get_topic_info()
                for item in info:
                    topic_id = int(item["Topic"])
                    if topic_id == -1:
                        continue
                    label = item.get("Name") or item.get("label") or f"Theme {topic_id}"
                    kws = item.get("Keywords") or item.get("keywords") or []
                    themes.append(
                        Theme(
                            id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"topic_{topic_id}_{label}")),
                            label=label,
                            keywords=kws,
                            description=f"Auto-generated theme from topic {topic_id}",
                            paper_count=item.get("Count") or item.get("size") or 0
                        )
                    )
            except Exception as e:
                logger.warning("fetch_themes_bertopic.failed", error=str(e))

        context = {
            "query": request.query,
            "relevant_chunks": chunks,
            "paper_analyses": paper_analyses,
            "themes": themes,
            "citation_context": citation_context,
            "research_gaps": research_gaps,
        }

        # Step 3 — Section generation
        sections = {}
        for section in request.sections:
            logger.info("literature_review.generate_section", section=section)
            prompt = self._build_section_prompt(section, context)
            sections[section] = await self.llm_service.generate(prompt)

        # Step 4 — Quality check
        quality_prompt = (
            "You are a peer reviewer verifying a newly generated literature review.\n"
            "Review the following draft for:\n"
            "1. Contradictions between sections.\n"
            "2. Citation consistency.\n\n"
            "Respond with 'PASS' if the review is of high quality and free of issues.\n"
            "Otherwise, respond with a list of issues, explicitly mentioning the affected section names in brackets (e.g. [introduction] or [research_gaps]) so we can regenerate them.\n\n"
            f"Draft:\n{json.dumps(sections, indent=2)}"
        )
        try:
            quality_result = await self.llm_service.generate(quality_prompt)
            if "PASS" not in quality_result.upper():
                logger.info("literature_review.quality_check.failed", issues=quality_result)
                affected_sections = []
                for sec_key in sections.keys():
                    if sec_key in quality_result.lower() or sec_key.replace("_", " ") in quality_result.lower():
                        affected_sections.append(sec_key)
                
                if not affected_sections:
                    affected_sections = list(sections.keys())

                for sec_key in affected_sections:
                    logger.info("literature_review.regenerate_section", section=sec_key)
                    prompt = self._build_section_prompt(sec_key, context)
                    refinement_prompt = (
                        f"{prompt}\n\n"
                        "IMPORTANT: In the previous draft, the peer reviewer noted the following issue:\n"
                        f"{quality_result}\n"
                        "Please regenerate this section addressing this feedback."
                    )
                    sections[sec_key] = await self.llm_service.generate(refinement_prompt)
            else:
                logger.info("literature_review.quality_check.passed")
        except Exception as e:
            logger.warning("literature_review.quality_check.error", error=str(e))

        # Step 5 — Persist and return
        review_id = str(request.review_id) if request.review_id else str(uuid.uuid4())
        title = request.title or f"Literature Review: {request.query}"
        pids = [str(pid) for pid in analysis_paper_ids]

        review = LiteratureReview(
            id=review_id,
            title=title,
            query=request.query,
            sections=sections,
            paper_ids=pids,
            docx_path=None,
            pdf_path=None,
            status="completed",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        try:
            saved_review = await self.postgres_repo.save_review(review)
            return saved_review
        except Exception as e:
            logger.error("postgres.save_review.failed", error=str(e))
            return review

    def _format_relevant_chunks(self, context: dict) -> str:
        chunks = context.get("relevant_chunks", [])
        formatted = []
        for idx, chunk in enumerate(chunks):
            paper_id = chunk.get("paper_id", "Unknown Paper")
            text = chunk.get("text", "")
            formatted.append(f"[{idx+1}] (Paper ID: {paper_id}): {text}")
        return "\n\n".join(formatted) if formatted else "No relevant text chunks found."

    def _format_paper_analyses(self, context: dict) -> str:
        analyses = context.get("paper_analyses", [])
        formatted = []
        for idx, analysis in enumerate(analyses):
            formatted.append(
                f"Paper ID: {analysis.paper_id}\n"
                f"Summary: {analysis.summary}\n"
                f"Methodology: {', '.join(analysis.methodology)}\n"
                f"Datasets: {', '.join(analysis.datasets_used)}\n"
                f"Key Findings: {', '.join(analysis.key_findings)}\n"
                f"Limitations: {', '.join(analysis.limitations)}"
            )
        return "\n\n".join(formatted) if formatted else "No detailed paper analyses found."

    def _format_themes(self, context: dict) -> str:
        themes = context.get("themes", [])
        formatted = []
        for theme in themes:
            formatted.append(f"- {theme.label} (Keywords: {', '.join(theme.keywords)})")
        return "\n".join(formatted) if formatted else "No thematic clusters found."

    def _format_citation_context(self, context: dict) -> str:
        citation_context = context.get("citation_context", [])
        formatted = []
        for item in citation_context:
            formatted.append(f"Paper: {item.get('id')} (PageRank Score: {item.get('score', 0.0):.4f})")
        return "\n".join(formatted) if formatted else "No citation context/PageRank information found."

    def _format_research_gaps(self, context: dict) -> str:
        gaps = context.get("research_gaps", [])
        formatted = []
        for gap in gaps:
            formatted.append(
                f"- Severity: {gap.severity}\n"
                f"  Description: {gap.description}\n"
                f"  Evidence: {', '.join(gap.evidence)}"
            )
        return "\n\n".join(formatted) if formatted else "No research gaps found."

    def _build_section_prompt(self, section: str, context: dict) -> str:
        if section == "introduction":
            return self._build_introduction_prompt(context)
        elif section == "methodology_comparison":
            return self._build_methodology_prompt(context)
        elif section == "key_findings":
            return self._build_findings_prompt(context)
        elif section == "thematic_analysis":
            return self._build_thematic_prompt(context)
        elif section == "trend_analysis":
            return self._build_trends_prompt(context)
        elif section == "research_gaps":
            return self._build_gaps_prompt(context)
        elif section == "conclusion":
            return self._build_conclusion_prompt(context)
        else:
            return f"Write a section about '{section}' for a literature review on '{context['query']}'."

    def _build_introduction_prompt(self, context: dict) -> str:
        return (
            f"Write a comprehensive introduction section for a literature review on the query: '{context['query']}'.\n"
            "Describe the background, scientific significance, and scope of this review. Use the relevant text chunks to support your claims.\n\n"
            f"Relevant Text Chunks:\n{self._format_relevant_chunks(context)}\n\n"
            "Write in a formal academic tone. Do not use stubs or placeholders. Use citation markers corresponding to Paper IDs."
        )

    def _build_methodology_prompt(self, context: dict) -> str:
        return (
            f"Write a detailed methodology comparison section for a literature review on the query: '{context['query']}'.\n"
            "Synthesize, compare, and contrast the methodologies, frameworks, datasets, and systems proposed in the following literature.\n\n"
            f"Paper Analyses:\n{self._format_paper_analyses(context)}\n\n"
            "Highlight strengths, trade-offs, and dataset choices. Write in a formal academic tone."
        )

    def _build_findings_prompt(self, context: dict) -> str:
        return (
            f"Write a key findings section summarizing the core results, discoveries, and major breakthroughs in the literature on '{context['query']}'.\n\n"
            f"Paper Analyses:\n{self._format_paper_analyses(context)}\n\n"
            f"Relevant Text Chunks:\n{self._format_relevant_chunks(context)}\n\n"
            "Organize findings logically and write in a formal academic tone."
        )

    def _build_thematic_prompt(self, context: dict) -> str:
        return (
            f"Write a thematic analysis section for a literature review on the query: '{context['query']}'.\n"
            "Analyze the literature under the lens of the discovered thematic clusters and topics below.\n\n"
            f"Discovered Themes:\n{self._format_themes(context)}\n\n"
            "Discuss how different papers contribute to or diverge within these thematic groups. Write in a formal academic tone."
        )

    def _build_trends_prompt(self, context: dict) -> str:
        return (
            f"Write a trend analysis section for a literature review on the query: '{context['query']}'.\n"
            "Detail the temporal evolution, citation dynamics, and shifts in research focus. Use the citation context / PageRank scores to highlight key seminal works.\n\n"
            f"Citation Context / PageRank:\n{self._format_citation_context(context)}\n\n"
            "Outline key paradigms, emerging areas, and declining trends in the literature. Write in a formal academic tone."
        )

    def _build_gaps_prompt(self, context: dict) -> str:
        return (
            f"Write a research gaps section highlighting key limitations, contradictions, and open questions in the literature on '{context['query']}'.\n"
            "Synthesize and elaborate on the following identified research gaps and the evidence supporting them.\n\n"
            f"Identified Research Gaps:\n{self._format_research_gaps(context)}\n\n"
            "Discuss the potential research opportunities and direct recommendations for future work. Write in a formal academic tone."
        )

    def _build_conclusion_prompt(self, context: dict) -> str:
        return (
            f"Write a robust conclusion section for a literature review on the query: '{context['query']}'.\n"
            "Summarize the overall state of the art, methodology findings, thematic distribution, and research gaps.\n"
            "Provide a final synthesized perspective on the field and its future outlook. Write in a formal academic tone."
        )
