from __future__ import annotations
import os
import tempfile
import importlib
import pytest
import httpx
from unittest.mock import AsyncMock, MagicMock
from shared.config import Settings

# Keep integration-test writes out of the project directory and any local DB.
_test_database_directory = tempfile.TemporaryDirectory(
    prefix="literature-intelligence-tests-"
)
db_file_path = os.path.join(_test_database_directory.name, "test_literature.db")
test_db_url = f"sqlite:///{db_file_path}"

original_init = Settings.__init__


def patched_init(self, *args, **kwargs):
    original_init(self, *args, **kwargs)
    self.database_url = test_db_url
    self.test_database_url = test_db_url


Settings.__init__ = patched_init


# Patch external classes before loading the FastAPI application to prevent model
# downloads and connections to external databases during integration tests.
class MockBGEM3Service:
    def __init__(self, *args, **kwargs):
        pass

    def embed_texts(self, texts):
        return [[0.1] * 384 for _ in texts]

    def embed_query(self, query):
        return [0.1] * 384


class MockChromaVectorRepository:
    def __init__(self, *args, **kwargs):
        pass

    async def upsert_chunks(self, *args, **kwargs):
        pass

    async def query_similar(self, *args, **kwargs):
        return []


class MockNeo4jGraphRepository:
    def __init__(self, *args, **kwargs):
        pass

    async def connect(self, *args, **kwargs):
        pass

    async def close(self, *args, **kwargs):
        pass

    async def upsert_paper_node(self, *args, **kwargs):
        pass

    async def upsert_author_node(self, *args, **kwargs):
        pass

    async def upsert_citation_edge(self, *args, **kwargs):
        pass

    async def get_citation_subgraph(self, *args, **kwargs):
        return {"nodes": [], "edges": []}

    async def run_pagerank(self, *args, **kwargs):
        return []


class MockOllamaService:
    def __init__(self, *args, **kwargs):
        pass

    async def generate(self, prompt, system=None):
        return "Mocked LLM text response"

    async def generate_structured(self, prompt, schema):
        return {"is_valid": True, "comment": "Good quality"}

    async def embed(self, text):
        return [0.1] * 384

    async def health_check(self):
        return True


bge = importlib.import_module("services.api.infrastructure.embeddings.bge_m3_service")
bge.BGEM3Service = MockBGEM3Service

chroma = importlib.import_module(
    "services.api.infrastructure.repositories.chroma_vector_repo"
)
chroma.ChromaVectorRepository = MockChromaVectorRepository

neo4j = importlib.import_module(
    "services.api.infrastructure.repositories.neo4j_graph_repo"
)
neo4j.Neo4jGraphRepository = MockNeo4jGraphRepository

ollama = importlib.import_module("services.api.infrastructure.llm.ollama_service")
ollama.OllamaService = MockOllamaService

api = importlib.import_module("services.api.main")
app = api.app
get_settings = api.get_settings
PostgresPaperRepository = importlib.import_module(
    "services.api.infrastructure.repositories.postgres_paper_repo"
).PostgresPaperRepository


@pytest.fixture
async def integration_client() -> httpx.AsyncClient:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


@pytest.fixture(autouse=True)
def use_test_db(monkeypatch):
    settings = Settings()
    # Force use of SQLite test database (redundant but safe)
    settings.database_url = settings.test_database_url
    app.dependency_overrides[get_settings] = lambda: settings
    yield
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def eager_celery():
    from services.worker.celery_app import app as celery_app

    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield
    celery_app.conf.task_always_eager = False
    celery_app.conf.task_eager_propagates = False


@pytest.fixture(autouse=True)
def mock_external_services(monkeypatch):
    # Mock BGEM3Service
    mock_bgem3 = MagicMock()
    mock_bgem3.embed_texts.return_value = [[0.1] * 384]
    mock_bgem3.embed_query.return_value = [0.1] * 384
    monkeypatch.setattr(
        "services.api.infrastructure.embeddings.bge_m3_service.BGEM3Service",
        lambda *args, **kwargs: mock_bgem3,
    )

    # Mock ChromaVectorRepository
    mock_chroma = MagicMock()
    mock_chroma.upsert_chunks = AsyncMock()
    mock_chroma.query_similar = AsyncMock(return_value=[])
    monkeypatch.setattr(
        "services.api.infrastructure.repositories.chroma_vector_repo.ChromaVectorRepository",
        lambda *args, **kwargs: mock_chroma,
    )

    # Mock Neo4jGraphRepository
    mock_neo4j = MagicMock()
    mock_neo4j.connect = AsyncMock()
    mock_neo4j.close = AsyncMock()
    mock_neo4j.add_citation = AsyncMock()
    mock_neo4j.get_citation_subgraph = AsyncMock(
        return_value={"nodes": [], "edges": []}
    )
    mock_neo4j.run_pagerank = AsyncMock(return_value=[])
    monkeypatch.setattr(
        "services.api.infrastructure.repositories.neo4j_graph_repo.Neo4jGraphRepository",
        lambda *args, **kwargs: mock_neo4j,
    )

    # Mock OllamaService
    mock_ollama = MagicMock()
    mock_ollama.generate = AsyncMock(return_value="Mocked LLM text response")
    mock_ollama.generate_structured = AsyncMock(
        return_value={"is_valid": True, "comment": "Good quality"}
    )
    monkeypatch.setattr(
        "services.api.infrastructure.llm.ollama_service.OllamaService",
        lambda *args, **kwargs: mock_ollama,
    )


@pytest.fixture(autouse=True)
async def clean_db():
    settings = Settings()
    db_url = str(settings.test_database_url).replace(
        "postgresql+psycopg://", "postgresql://"
    )
    repo = PostgresPaperRepository(db_url)
    await repo.connect()

    if repo.is_sqlite:
        cursor = repo.sqlite_conn.cursor()
        cursor.execute("DELETE FROM papers")
        cursor.execute("DELETE FROM paper_analysis")
        cursor.execute("DELETE FROM reviews")
        cursor.execute("DELETE FROM research_gaps")
        repo.sqlite_conn.commit()
    else:
        async with repo.pool.acquire() as conn:
            await conn.execute("TRUNCATE TABLE papers CASCADE")
            await conn.execute("TRUNCATE TABLE paper_analysis CASCADE")
            await conn.execute("TRUNCATE TABLE reviews CASCADE")
            await conn.execute("TRUNCATE TABLE research_gaps CASCADE")

    await repo.close()
    yield
