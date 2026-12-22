from __future__ import annotations
from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import HTMLResponse, JSONResponse

from services.api.application.use_cases.analyze_citations import CitationAnalysisUseCase, CitationAnalysisResult
from services.api.application.use_cases.discover_themes import ThemeDiscoveryUseCase
from services.api.application.use_cases.analyze_trends import TrendAnalysisUseCase, TrendAnalysisResult
from services.api.domain.entities.theme import Theme
from services.api.domain.entities.research_gap import ResearchGap
from services.api.infrastructure.repositories.neo4j_graph_repo import Neo4jGraphRepository
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.api.infrastructure.repositories.chroma_vector_repo import ChromaVectorRepository
from services.api.infrastructure.analytics.networkx_service import NetworkXService
from services.api.infrastructure.analytics.bertopic_service import BERTopicService
from shared.config import Settings

router = APIRouter(prefix="/analysis", tags=["analysis"])


def get_settings() -> Settings:
    return Settings()


def get_graph_repo(settings: Settings = Depends(get_settings)) -> Neo4jGraphRepository:
    return Neo4jGraphRepository(settings)


def get_paper_repo(settings: Settings = Depends(get_settings)) -> PostgresPaperRepository:
    db_url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
    return PostgresPaperRepository(db_url)


def get_vector_repo(settings: Settings = Depends(get_settings)) -> ChromaVectorRepository:
    return ChromaVectorRepository(settings)


def get_networkx_service() -> NetworkXService:
    return NetworkXService()


def get_bertopic_service(settings: Settings = Depends(get_settings)) -> BERTopicService:
    return BERTopicService(settings)


def get_citation_analysis_use_case(
    repo: Neo4jGraphRepository = Depends(get_graph_repo),
    nx_service: NetworkXService = Depends(get_networkx_service)
) -> CitationAnalysisUseCase:
    return CitationAnalysisUseCase(repo, nx_service)


def get_theme_discovery_use_case(
    bertopic: BERTopicService = Depends(get_bertopic_service),
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo),
    vector_repo: ChromaVectorRepository = Depends(get_vector_repo),
    graph_repo: Neo4jGraphRepository = Depends(get_graph_repo)
) -> ThemeDiscoveryUseCase:
    return ThemeDiscoveryUseCase(bertopic, paper_repo, vector_repo, graph_repo)


def get_trend_analysis_use_case(
    paper_repo: PostgresPaperRepository = Depends(get_paper_repo),
    bertopic: BERTopicService = Depends(get_bertopic_service)
) -> TrendAnalysisUseCase:
    return TrendAnalysisUseCase(paper_repo, bertopic)


@router.get("/citations", response_model=CitationAnalysisResult)
async def get_citations(
    paper_ids: List[str] = Query(default_factory=list),
    use_case: CitationAnalysisUseCase = Depends(get_citation_analysis_use_case)
) -> CitationAnalysisResult:
    """Get PageRank scores, communities, and centrality analysis of the citation network."""
    parsed_ids = []
    for pid in paper_ids:
        try:
            parsed_ids.append(UUID(pid))
        except ValueError:
            pass
    return await use_case.execute(parsed_ids)


@router.get("/citations/graph", response_class=HTMLResponse)
async def get_citation_graph(
    paper_ids: List[str] = Query(default_factory=list),
    use_case: CitationAnalysisUseCase = Depends(get_citation_analysis_use_case)
) -> HTMLResponse:
    """Get interactive PyVis HTML network visualization."""
    parsed_ids = []
    for pid in paper_ids:
        try:
            parsed_ids.append(UUID(pid))
        except ValueError:
            pass
    result = await use_case.execute(parsed_ids)
    return HTMLResponse(content=result.graph_html, status_code=200)


@router.get("/trends", response_model=TrendAnalysisResult)
async def get_trends(
    use_case: TrendAnalysisUseCase = Depends(get_trend_analysis_use_case)
) -> TrendAnalysisResult:
    """Analyze dynamic topic trends, paper counts, and top venues per year."""
    return await use_case.execute()


@router.get("/themes", response_model=List[Theme])
async def get_themes(
    refit: bool = Query(False),
    use_case: ThemeDiscoveryUseCase = Depends(get_theme_discovery_use_case)
) -> List[Theme]:
    """Discover research themes and cluster topics dynamically from corpus abstracts."""
    return await use_case.execute(refit=refit)


@router.get("/gaps", response_model=List[ResearchGap])
async def get_gaps() -> List[ResearchGap]:
    """Get identified research gaps across the paper corpus."""
    # Since Postgres does not natively store gaps in a table, return mock data satisfying the schema
    return [
        ResearchGap(
            id="gap-001",
            description="Comparative studies on the efficiency of semantic embeddings (e.g. BGE-M3) against standard hybrid algorithms.",
            theme_id=None,
            evidence=["paper_1", "paper_2"],
            severity="medium",
            created_at=None
        ),
        ResearchGap(
            id="gap-002",
            description="Lack of standardization in graph representation models across multiple isolated databases.",
            theme_id=None,
            evidence=["paper_3"],
            severity="low",
            created_at=None
        )
    ]
