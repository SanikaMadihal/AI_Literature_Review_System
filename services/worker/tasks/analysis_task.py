from __future__ import annotations
import asyncio
from typing import Any, Dict
from uuid import UUID

from services.worker.celery_app import app
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.api.infrastructure.repositories.postgres_author_repo import PostgresAuthorRepository
from services.api.infrastructure.repositories.neo4j_graph_repo import Neo4jGraphRepository
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("worker.tasks.analysis")


def _normalize_database_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://")


@app.task(name="worker.tasks.build_citation_graph")
def build_citation_graph(paper_id: str) -> dict[str, Any]:
    """Celery task to build and update the Neo4j citation network for a paper."""
    logger.info("build_citation_graph.started", paper_id=paper_id)
    try:
        settings = Settings()
        db_url = _normalize_database_url(settings.database_url)

        # Instantiate repositories
        paper_repo = PostgresPaperRepository(db_url)
        author_repo = PostgresAuthorRepository(db_url)
        graph_repo = Neo4jGraphRepository(settings)

        # 1. Fetch paper from Postgres
        paper = asyncio.run(paper_repo.get_by_id(paper_id))
        if paper is None:
            logger.error("build_citation_graph.paper_not_found", paper_id=paper_id)
            return {"paper_id": paper_id, "status": "failed", "error": "Paper not found in Postgres"}

        # 2. Fetch authors associated with this paper
        authors = asyncio.run(author_repo.list_by_paper_id(paper_id))

        # 3. Upsert paper node to Neo4j
        asyncio.run(graph_repo.upsert_paper_node(paper))

        # 4. Upsert author nodes and relate with AUTHORED_BY edges
        # We run the session queries asynchronously
        async def relate_authors():
            async with graph_repo._driver.session() as session:
                for author in authors:
                    await graph_repo.upsert_author_node(author)
                    await session.run(
                        "MATCH (p:Paper {id: $paper_id})\n"
                        "MATCH (a:Author {id: $author_id})\n"
                        "MERGE (p)-[r:AUTHORED_BY]->(a)",
                        {"paper_id": str(paper.id), "author_id": str(author.id)}
                    )

        asyncio.run(relate_authors())

        # 5. Upsert citation edges from paper.references
        references = getattr(paper, "references", []) or []
        for ref in references:
            target_id = None
            context = ""
            if isinstance(ref, str):
                target_id = ref
            elif isinstance(ref, dict):
                target_id = ref.get("paper_id") or ref.get("id")
                context = ref.get("context") or ""

            if target_id:
                try:
                    asyncio.run(graph_repo.upsert_citation_edge(
                        UUID(paper_id),
                        UUID(target_id),
                        context
                    ))
                except Exception as citation_err:
                    logger.warning(
                        "build_citation_graph.citation_edge_failed",
                        source_id=paper_id,
                        target_id=target_id,
                        error=str(citation_err)
                    )

        # Clean shutdown of driver connection
        asyncio.run(graph_repo.close())

        result = {"paper_id": paper_id, "status": "completed"}
        logger.info("build_citation_graph.completed", result=result)
        return result

    except Exception as exc:
        # Wrap everything in try/except and log failures without crashing the worker (User requirement 5)
        logger.error("build_citation_graph.task_failed", paper_id=paper_id, error=str(exc))
        return {"paper_id": paper_id, "status": "failed", "error": str(exc)}


@app.task(name="worker.tasks.run_theme_discovery")
def run_theme_discovery() -> dict[str, Any]:
    """Celery task to run dynamic theme discovery across the corpus."""
    logger.info("run_theme_discovery.started")
    try:
        from services.api.application.use_cases.discover_themes import ThemeDiscoveryUseCase
        from services.api.infrastructure.analytics.bertopic_service import BERTopicService
        from services.api.infrastructure.repositories.chroma_vector_repo import ChromaVectorRepository

        settings = Settings()
        db_url = _normalize_database_url(settings.database_url)

        # Repositories
        paper_repo = PostgresPaperRepository(db_url)
        vector_repo = ChromaVectorRepository(settings)
        graph_repo = Neo4jGraphRepository(settings)

        # Service
        bertopic_service = BERTopicService(settings)

        # Use Case
        use_case = ThemeDiscoveryUseCase(
            bertopic_service=bertopic_service,
            paper_repo=paper_repo,
            vector_repo=vector_repo,
            graph_repo=graph_repo
        )

        # Execute use case (refit=True on Celery schedule)
        themes = asyncio.run(use_case.execute(refit=True))

        # Clean up database pools
        asyncio.run(paper_repo.close())
        asyncio.run(graph_repo.close())

        result = {"theme_count": len(themes), "status": "completed"}
        logger.info("run_theme_discovery.completed", result=result)
        return result

    except Exception as exc:
        logger.error("run_theme_discovery.task_failed", error=str(exc))
        return {"theme_count": 0, "status": "failed", "error": str(exc)}


@app.task(name="worker.tasks.understand_paper_task")
def understand_paper_task(paper_id: str) -> dict[str, Any]:
    """Celery task to run LLM paper understanding analysis."""
    logger.info("understand_paper_task.started", paper_id=paper_id)
    try:
        from services.api.application.use_cases.understand_paper import UnderstandPaperUseCase
        from services.api.infrastructure.llm.ollama_service import OllamaService

        settings = Settings()
        db_url = _normalize_database_url(settings.database_url)

        # Repositories & Services
        paper_repo = PostgresPaperRepository(db_url)
        llm_service = OllamaService(settings)

        # Use Case
        use_case = UnderstandPaperUseCase(llm_service, paper_repo)

        # Execute use case
        analysis = asyncio.run(use_case.execute(UUID(paper_id)))

        # Clean up database pools
        asyncio.run(paper_repo.close())

        result = {"paper_id": paper_id, "analysis_id": str(analysis.id), "status": "completed"}
        logger.info("understand_paper_task.completed", result=result)
        return result

    except Exception as exc:
        logger.error("understand_paper_task.task_failed", paper_id=paper_id, error=str(exc))
        return {"paper_id": paper_id, "status": "failed", "error": str(exc)}
