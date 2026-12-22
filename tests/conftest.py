import pytest
from fastapi.testclient import TestClient

# Mock external classes prior to importing FastAPI router to prevent SentenceTransformers download and real database connections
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

import services.api.infrastructure.embeddings.bge_m3_service as bge
bge.BGEM3Service = MockBGEM3Service

import services.api.infrastructure.repositories.chroma_vector_repo as chroma
chroma.ChromaVectorRepository = MockChromaVectorRepository

import services.api.infrastructure.repositories.neo4j_graph_repo as neo4j
neo4j.Neo4jGraphRepository = MockNeo4jGraphRepository

import services.api.infrastructure.llm.ollama_service as ollama
ollama.OllamaService = MockOllamaService


from services.api.main import app


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)
