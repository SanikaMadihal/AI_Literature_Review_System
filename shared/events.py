"""Domain event infrastructure for in-process pub/sub decoupling.

Provides a lightweight event bus that allows domain components to publish
events and subscribe handlers without direct coupling. This does NOT replace
Celery/Redis for cross-service messaging — it handles intra-process events only.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Type

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Base event
# ---------------------------------------------------------------------------

class DomainEvent(BaseModel):
    """Base class for all domain events."""

    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    event_type: str = Field(..., description="Canonical event name")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp of event creation",
    )
    payload: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Concrete domain events
# ---------------------------------------------------------------------------

class PaperIngested(DomainEvent):
    """Raised after a paper has been successfully ingested and persisted."""

    event_type: str = "paper.ingested"
    paper_id: str = Field(..., description="UUID of the ingested paper")
    source: str = Field(..., description="Ingest source: pdf_upload, openalex, arxiv")


class PaperEmbedded(DomainEvent):
    """Raised after a paper's text has been chunked and embedded into the vector store."""

    event_type: str = "paper.embedded"
    paper_id: str = Field(..., description="UUID of the embedded paper")
    chunk_count: int = Field(..., description="Number of chunks produced")


class MetadataExtracted(DomainEvent):
    """Raised after structured metadata has been extracted from a paper via LLM."""

    event_type: str = "metadata.extracted"
    paper_id: str = Field(..., description="UUID of the paper")
    fields_extracted: List[str] = Field(
        default_factory=list,
        description="List of metadata field names that were extracted",
    )


class GapsDetected(DomainEvent):
    """Raised after research gaps have been identified across a corpus."""

    event_type: str = "gaps.detected"
    gap_count: int = Field(..., description="Number of gaps detected")
    paper_ids: List[str] = Field(
        default_factory=list,
        description="Paper IDs analysed for gap detection",
    )


# ---------------------------------------------------------------------------
# Event bus
# ---------------------------------------------------------------------------

# Type alias for event handler callbacks
EventHandler = Callable[[DomainEvent], None]


class EventBus:
    """Simple synchronous in-process event bus.

    Usage::

        from shared.events import event_bus, PaperIngested

        # Subscribe
        def on_paper_ingested(event: PaperIngested) -> None:
            print(f"Paper {event.paper_id} ingested from {event.source}")

        event_bus.subscribe(PaperIngested, on_paper_ingested)

        # Publish
        event_bus.publish(PaperIngested(paper_id="abc-123", source="arxiv"))
    """

    def __init__(self) -> None:
        self._handlers: Dict[str, List[EventHandler]] = defaultdict(list)

    def subscribe(self, event_class: Type[DomainEvent], handler: EventHandler) -> None:
        """Register *handler* to be called whenever an event of *event_class* is published."""
        key = event_class.__fields__["event_type"].default
        self._handlers[key].append(handler)

    def unsubscribe(self, event_class: Type[DomainEvent], handler: EventHandler) -> None:
        """Remove a previously registered handler."""
        key = event_class.__fields__["event_type"].default
        handlers = self._handlers.get(key, [])
        if handler in handlers:
            handlers.remove(handler)

    def publish(self, event: DomainEvent) -> None:
        """Dispatch *event* to all registered handlers for its event_type."""
        for handler in self._handlers.get(event.event_type, []):
            handler(event)

    def clear(self) -> None:
        """Remove all subscriptions (mainly useful in tests)."""
        self._handlers.clear()


# Module-level convenience instance
event_bus = EventBus()
