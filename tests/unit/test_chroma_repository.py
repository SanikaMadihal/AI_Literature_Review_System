import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from services.api.infrastructure.repositories import chroma_vector_repo


def _settings(chroma_host: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        chroma_db_dir=Path("data/chromadb"),
        chroma_host=chroma_host,
        chroma_port=8000,
        chroma_collection_name="papers",
    )


def test_uses_http_client_when_chroma_host_is_configured(monkeypatch):
    http_client = MagicMock()
    http_client_factory = MagicMock(return_value=http_client)
    persistent_client_factory = MagicMock()
    chromadb = SimpleNamespace(
        HttpClient=http_client_factory,
        PersistentClient=persistent_client_factory,
    )
    monkeypatch.setitem(sys.modules, "chromadb", chromadb)

    client = chroma_vector_repo._create_chroma_client(_settings("chromadb"))

    http_client_factory.assert_called_once_with(host="chromadb", port=8000)
    persistent_client_factory.assert_not_called()
    assert client is http_client


def test_uses_persistent_client_without_chroma_host(monkeypatch):
    persistent_client = MagicMock()
    persistent_client_factory = MagicMock(return_value=persistent_client)
    http_client_factory = MagicMock()
    chromadb = SimpleNamespace(
        PersistentClient=persistent_client_factory,
        HttpClient=http_client_factory,
    )
    monkeypatch.setitem(sys.modules, "chromadb", chromadb)

    client = chroma_vector_repo._create_chroma_client(_settings(None))

    persistent_client_factory.assert_called_once_with(path=str(Path("data/chromadb")))
    http_client_factory.assert_not_called()
    assert client is persistent_client
