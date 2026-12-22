from __future__ import annotations
import asyncio
from typing import Any

from services.api.domain.interfaces.i_vector_repository import IVectorRepository
from shared.config import Settings


def _create_chroma_client(settings: Settings):
    import chromadb

    if settings.chroma_host:
        return chromadb.HttpClient(
            host=settings.chroma_host,
            port=settings.chroma_port,
        )
    return chromadb.PersistentClient(path=str(settings.chroma_db_dir))


class ChromaVectorRepository(IVectorRepository):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = _create_chroma_client(settings)
        self.collection = self.client.get_or_create_collection(
            name=settings.chroma_collection_name
        )

    async def upsert(
        self, id: str, embedding: list[float], metadata: dict[str, Any]
    ) -> None:
        await asyncio.to_thread(
            self.collection.add,
            ids=[id],
            embeddings=[embedding],
            metadatas=[metadata],
            documents=[metadata.get("text", "")],
        )

    async def query(
        self, query_embedding: list[float], top_k: int = 10
    ) -> list[dict[str, Any]]:
        return await self.query_similar(query_embedding, top_k=top_k)

    async def delete(self, id: str) -> None:
        await asyncio.to_thread(self.collection.delete, ids=[id])

    async def upsert_chunks(self, paper_id: str, chunks: list[dict[str, Any]]) -> None:
        ids = [f"{paper_id}_{chunk['chunk_index']}" for chunk in chunks]
        embeddings = [chunk["embedding"] for chunk in chunks]
        metadatas = [
            {
                "paper_id": paper_id,
                "chunk_index": chunk["chunk_index"],
                "text": chunk["text"],
            }
            for chunk in chunks
        ]
        documents = [chunk["text"] for chunk in chunks]

        await asyncio.to_thread(
            self.collection.add,
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )

    async def query_similar(
        self,
        query_embedding: list[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        where = filters if filters else None
        result = await asyncio.to_thread(
            self.collection.query,
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            include=["metadatas", "documents", "distances"],
        )
        return self._parse_query_result(result)

    async def delete_by_paper_id(self, paper_id: str) -> None:
        await asyncio.to_thread(self.collection.delete, where={"paper_id": paper_id})

    def _parse_query_result(self, result: dict[str, Any]) -> list[dict[str, Any]]:
        ids = result.get("ids", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        documents = result.get("documents", [[]])[0]
        distances = result.get("distances", [[]])[0]

        parsed: list[dict[str, Any]] = []
        for index, item_id in enumerate(ids):
            metadata = metadatas[index] if index < len(metadatas) else {}
            parsed.append(
                {
                    "paper_id": metadata.get("paper_id"),
                    "chunk_index": int(metadata.get("chunk_index", index)),
                    "text": (
                        documents[index]
                        if index < len(documents)
                        else metadata.get("text", "")
                    ),
                    "score": float(distances[index]) if index < len(distances) else 0.0,
                    "metadata": metadata,
                    "id": item_id,
                }
            )

        return parsed
