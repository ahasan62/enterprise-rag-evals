"""End-to-end orchestration for the permission-safe enterprise RAG pipeline."""

from __future__ import annotations

from pathlib import Path

from enterprise_rag.answerer import Answerer, ExtractiveAnswerer
from enterprise_rag.chunker import chunk_documents
from enterprise_rag.ingest import load_corpus
from enterprise_rag.models import (
    AnswerResult,
    ConversationTurn,
    DocumentChunk,
    IngestReport,
    RawDocument,
    UserPersona,
)
from enterprise_rag.permissions import load_users
from enterprise_rag.retriever import BM25Retriever


DEFAULT_CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus"


class EnterpriseRAGPipeline:
    """Wires ingest -> chunk -> permission-filtered BM25 retrieve -> answer."""

    def __init__(
        self,
        users_by_id: dict[str, UserPersona],
        documents: list[RawDocument],
        ingest_report: IngestReport,
        chunks: list[DocumentChunk],
        retriever: BM25Retriever,
        answerer: Answerer,
    ) -> None:
        self.users_by_id = users_by_id
        self.documents = documents
        self.ingest_report = ingest_report
        self.chunks = chunks
        self.chunks_by_id: dict[str, DocumentChunk] = {
            chunk.chunk_id: chunk for chunk in chunks
        }
        self.retriever = retriever
        self.answerer = answerer

    @classmethod
    def from_corpus_dir(
        cls,
        corpus_dir: Path = DEFAULT_CORPUS_DIR,
        answerer: Answerer | None = None,
    ) -> EnterpriseRAGPipeline:
        """Build a ready-to-query pipeline directly from committed corpus files."""
        # Step 1: Load user personas and RBAC policies.
        users_path = corpus_dir / "users.json"
        users_by_id = load_users(users_path)

        # Step 2: Ingest Markdown docs (validate, keep newest versions, deduplicate).
        docs_dir = corpus_dir / "docs"
        canonical_documents, ingest_report = load_corpus(docs_dir)

        # Step 3: Split canonical docs into deterministic, sanitized chunks.
        chunks = chunk_documents(canonical_documents)

        # Step 4: Initialize BM25 retriever and offline extractive default answerer.
        retriever = BM25Retriever(chunks)
        selected_answerer: Answerer
        if answerer is not None:
            selected_answerer = answerer
        else:
            selected_answerer = ExtractiveAnswerer()

        return cls(
            users_by_id=users_by_id,
            documents=canonical_documents,
            ingest_report=ingest_report,
            chunks=chunks,
            retriever=retriever,
            answerer=selected_answerer,
        )

    def get_user(self, user_id: str) -> UserPersona:
        """Look up a registered persona or fail closed on unknown user_id."""
        if user_id not in self.users_by_id:
            known_ids = ", ".join(sorted(self.users_by_id.keys()))
            raise KeyError(
                f"Unknown user_id '{user_id}'. Known personas: {known_ids}"
            )
        return self.users_by_id[user_id]

    def ask(
        self,
        question: str,
        user_id: str,
        top_k: int = 4,
    ) -> AnswerResult:
        """Answer a single-turn question under the user's permission boundary."""
        return self.ask_with_history(
            question=question,
            user_id=user_id,
            conversation_history=None,
            top_k=top_k,
        )

    def ask_with_history(
        self,
        question: str,
        user_id: str,
        conversation_history: list[ConversationTurn] | None = None,
        top_k: int = 4,
    ) -> AnswerResult:
        """Answer a single- or multi-turn question with pre-ranking RBAC enforcement.

        Step 1: Resolve the authenticated persona (fail closed if unknown).
        Step 2: Filter chunks by permission and compute authorized-only IDF.
        Step 3: Run BM25 retrieval strictly over authorized chunks.
        Step 4: Generate grounded, cited answer (or safe refusal).
        """
        user = self.get_user(user_id)

        authorized_chunks = self.retriever.get_authorized_chunks(user)
        authorized_chunks_by_id: dict[str, DocumentChunk] = {}
        for chunk in authorized_chunks:
            authorized_chunks_by_id[chunk.chunk_id] = chunk

        idf_table = self.retriever.compute_authorized_idf_table(authorized_chunks)

        retrieved_hits = self.retriever.retrieve(
            query=question,
            user=user,
            top_k=top_k,
            conversation_history=conversation_history,
        )

        return self.answerer.answer(
            question=question,
            user=user,
            retrieved_hits=retrieved_hits,
            authorized_chunks_by_id=authorized_chunks_by_id,
            idf_table=idf_table,
        )
