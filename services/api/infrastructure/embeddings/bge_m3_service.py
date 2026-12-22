from __future__ import annotations
from typing import List


class BGEM3Service:
    _instance: "BGEM3Service" | None = None
    _model: object | None = None
    _device: str = "cpu"

    def __new__(cls) -> "BGEM3Service":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return

        self._device = self._detect_device()
        self._model = None
        self._initialized = True

    def _detect_device(self) -> str:
        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def _get_model(self) -> object:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer("BAAI/bge-m3", device=self._device)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        model = self._get_model()
        embeddings = model.encode(texts, convert_to_numpy=True, show_progress_bar=False, device=self._device)
        return [list(map(float, embedding)) for embedding in embeddings]

    def embed_query(self, query: str) -> list[float]:
        if not query:
            return []

        model = self._get_model()
        embedding = model.encode(query, convert_to_numpy=True, show_progress_bar=False, device=self._device)
        return list(map(float, embedding))
