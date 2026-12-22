"""Core data structures for the enterprise RAG pipeline.

All types are explicit dataclasses with descriptive field names so data flow
from ingestion -> chunking -> permission filtering -> retrieval -> answering
can be audited at every stage.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class UserPersona:
    """Represents an authenticated user and the access tiers they may read."""

    user_id: str
    name: str
    role: str
    allowed_access_levels: frozenset[str]


@dataclass(frozen=True)
class RawDocument:
    """A single document loaded from disk before chunking."""

    doc_id: str
    doc_family: str
    title: str
    category: str
    access_level: str
    version: int
    updated_at: str
    body: str
    source_path: str
    supersedes: str | None = None


@dataclass(frozen=True)
class IngestReport:
    """Audit record of corpus loading, version resolution, and deduplication."""

    total_files_read: int
    active_document_count: int
    superseded_doc_ids: list[str]
    duplicate_doc_ids: list[str]


@dataclass(frozen=True)
class DocumentChunk:
    """A section-level slice of a canonical document ready for indexing.

    Stores both the original text and a prompt-injection-sanitized version so
    untrusted directives inside documents cannot hijack retrieval or answers.
    """

    chunk_id: str
    doc_id: str
    doc_family: str
    title: str
    section: str
    access_level: str
    version: int
    updated_at: str
    raw_text: str
    sanitized_text: str
    source_path: str
    injection_warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class RetrievalHit:
    """A single authorized chunk scored by the BM25 retriever."""

    chunk: DocumentChunk
    bm25_score: float
    matched_terms: list[str]
    idf_weighted_coverage: float


@dataclass(frozen=True)
class Citation:
    """A verified pointer to an authorized chunk supporting an answer."""

    chunk_id: str
    doc_id: str
    title: str
    section: str
    access_level: str
    excerpt: str


@dataclass(frozen=True)
class ConversationTurn:
    """One previous Q&A exchange passed in for multi-turn follow-up queries."""

    question: str
    answer: str


@dataclass
class AnswerResult:
    """Complete pipeline output for one question asked by one user persona."""

    question: str
    user_id: str
    answer: str
    refused: bool
    refusal_reason: str | None
    citations: list[Citation] = field(default_factory=list)
    retrieved_hits: list[RetrievalHit] = field(default_factory=list)
    injection_warnings: list[str] = field(default_factory=list)
    answerer_mode: str = "extractive"
