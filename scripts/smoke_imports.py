from importlib import import_module
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

MODULES = (
    "services.api.infrastructure.parsers.grobid_parser",
    "services.api.infrastructure.parsers.pymupdf_parser",
    "services.api.infrastructure.datasets.openalex_client",
    "services.api.infrastructure.datasets.arxiv_client",
    "services.api.infrastructure.repositories.postgres_paper_repo",
    "services.api.infrastructure.embeddings.bge_m3_service",
    "services.api.infrastructure.repositories.chroma_vector_repo",
    "services.api.application.use_cases.semantic_search",
    "services.worker.tasks.ingest_task",
    "services.worker.tasks.embed_task",
    "services.api.infrastructure.repositories.neo4j_graph_repo",
    "services.api.infrastructure.analytics.networkx_service",
    "services.api.application.use_cases.analyze_citations",
    "services.worker.tasks.analysis_task",
    "services.api.infrastructure.analytics.bertopic_service",
    "services.api.application.use_cases.discover_themes",
    "services.api.application.use_cases.analyze_trends",
    "services.api.infrastructure.llm.ollama_service",
    "services.api.application.use_cases.understand_paper",
    "services.api.domain.entities.paper_analysis",
    "services.api.application.use_cases.generate_review",
    "services.api.application.dto.review_dto",
    "services.api.presentation.routers.reviews",
    "services.worker.tasks.review_task",
    "services.api.infrastructure.exporters.docx_exporter",
    "services.api.infrastructure.exporters.pdf_exporter",
)

for module in MODULES:
    import_module(module)

print(f"Imported {len(MODULES)} application modules successfully.")
