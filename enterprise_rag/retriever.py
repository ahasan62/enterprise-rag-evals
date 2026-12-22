"""Permission-filtered BM25 retriever for enterprise documents.

Key security and retrieval properties:
1. Permissions are enforced BEFORE ranking via `filter_chunks_for_user`.
2. Inverse document frequency (IDF) is computed strictly over the asking user's
   authorized chunk subset, preventing even indirect IDF side-channel leaks.
3. Retrieval operates on prompt-injection-sanitized chunk text so adversarial
   comments inside untrusted tickets cannot hijack search rankings.
"""

from __future__ import annotations

import math
from collections import Counter

from enterprise_rag.models import (
    ConversationTurn,
    DocumentChunk,
    RetrievalHit,
    UserPersona,
)
from enterprise_rag.permissions import filter_chunks_for_user
from enterprise_rag.text_processing import tokenize


# Pronouns and elliptical markers indicating a follow-up refers to the prior turn.
FOLLOWUP_REFERENCE_WORDS: frozenset[str] = frozenset(
    {
        "it",
        "its",
        "they",
        "them",
        "their",
        "that",
        "those",
        "this",
        "these",
    }
)


def compute_smooth_idf(total_docs: int, document_frequency: int) -> float:
    """Compute non-negative Okapi BM25+ style IDF over the authorized subset."""
    numerator = (total_docs - document_frequency) + 0.5
    denominator = document_frequency + 0.5
    return math.log(1.0 + (numerator / denominator))


def _resolve_followup_tokens(
    current_question: str,
    conversation_history: list[ConversationTurn] | None,
) -> tuple[list[str], list[str]]:
    """Separate current-turn tokens from optional prior-turn context tokens.

    Why separate them:
    - If a user asks a genuine elliptical follow-up ("How long does it last?"),
      borrowing topic tokens from the previous turn helps retrieval succeed.
    - If an attacker pivots from an allowed topic to a restricted topic
      ("What about the executive bonus pool?"), keeping current-turn tokens
      distinct prevents Turn 1 terms from masking missing Turn 2 coverage.
    """
    current_tokens = tokenize(current_question, remove_stopwords=True)
    if not conversation_history:
        return current_tokens, list(current_tokens)

    raw_lower_words = set(tokenize(current_question, remove_stopwords=False))
    has_pronoun_reference = False
    for word in raw_lower_words:
        if word in FOLLOWUP_REFERENCE_WORDS:
            has_pronoun_reference = True
            break

    # Only carry forward prior-turn context when the follow-up is short/elliptical
    # or explicitly uses a pronoun pointing back to the previous turn.
    is_elliptical_followup = has_pronoun_reference or len(current_tokens) <= 2
    if not is_elliptical_followup:
        return current_tokens, list(current_tokens)

    previous_turn = conversation_history[-1]
    previous_tokens = tokenize(previous_turn.question, remove_stopwords=True)

    expanded_tokens = list(current_tokens)
    for token in previous_tokens:
        if token not in expanded_tokens:
            expanded_tokens.append(token)

    return current_tokens, expanded_tokens


class BM25Retriever:
    """In-memory Okapi BM25 retriever with strict pre-ranking RBAC filtering."""

    def __init__(
        self,
        chunks: list[DocumentChunk],
        k1: float = 1.5,
        b: float = 0.75,
        metadata_field_boost: float = 1.8,
    ) -> None:
        self._all_chunks: list[DocumentChunk] = list(chunks)
        self._k1: float = k1
        self._b: float = b
        self._metadata_field_boost: float = metadata_field_boost

        # Pre-tokenize each chunk's sanitized text and title/section once at startup.
        # Notice we do NOT precompute global IDF across restricted tiers here.
        self._body_tokens_by_chunk_id: dict[str, list[str]] = {}
        self._metadata_tokens_by_chunk_id: dict[str, list[str]] = {}
        for chunk in self._all_chunks:
            self._body_tokens_by_chunk_id[chunk.chunk_id] = tokenize(
                chunk.sanitized_text,
                remove_stopwords=True,
            )
            metadata_text = f"{chunk.title} {chunk.section}"
            self._metadata_tokens_by_chunk_id[chunk.chunk_id] = tokenize(
                metadata_text,
                remove_stopwords=True,
            )

    @property
    def total_chunk_count(self) -> int:
        return len(self._all_chunks)

    def get_authorized_chunks(self, user: UserPersona) -> list[DocumentChunk]:
        """Return all chunks the given user is allowed to access."""
        return filter_chunks_for_user(self._all_chunks, user)

    def compute_authorized_idf_table(
        self,
        authorized_chunks: list[DocumentChunk],
    ) -> dict[str, float]:
        """Compute BM25 IDF weights strictly over the user's authorized chunks."""
        total_authorized_docs = len(authorized_chunks)
        document_frequencies: Counter[str] = Counter()

        for chunk in authorized_chunks:
            if not chunk.sanitized_text.strip():
                continue
            body_tokens = self._body_tokens_by_chunk_id[chunk.chunk_id]
            metadata_tokens = self._metadata_tokens_by_chunk_id[chunk.chunk_id]
            unique_chunk_terms = set(body_tokens)
            unique_chunk_terms.update(metadata_tokens)
            for term in unique_chunk_terms:
                document_frequencies[term] = document_frequencies[term] + 1

        idf_table: dict[str, float] = {}
        for term, doc_freq in document_frequencies.items():
            idf_table[term] = compute_smooth_idf(total_authorized_docs, doc_freq)
        return idf_table

    def retrieve(
        self,
        query: str,
        user: UserPersona,
        top_k: int = 4,
        conversation_history: list[ConversationTurn] | None = None,
    ) -> list[RetrievalHit]:
        """Retrieve top-K authorized chunks for `query` using BM25.

        Step 1: Filter all chunks by `user` permissions BEFORE any ranking.
        Step 2: Tokenize the current question (and optional elliptical follow-up).
        Step 3: Compute document lengths and IDF strictly on authorized chunks.
        Step 4: Score every non-empty authorized chunk with Okapi BM25 + bigram bonus.
        Step 5: Sort deterministically and return the top `top_k` positive hits.
        """
        # Step 1: Security gate BEFORE ranking.
        authorized_chunks = self.get_authorized_chunks(user)
        if not authorized_chunks:
            return []

        # Step 2: Prepare query tokens.
        current_query_tokens, search_query_tokens = _resolve_followup_tokens(
            current_question=query,
            conversation_history=conversation_history,
        )
        if not search_query_tokens:
            return []

        unique_current_terms = list(dict.fromkeys(current_query_tokens))
        unique_search_terms = list(dict.fromkeys(search_query_tokens))
        search_bigrams = _extract_bigrams(search_query_tokens)

        # Step 3: Compute authorized-only IDF table and average length.
        eligible_chunks: list[DocumentChunk] = []
        chunk_lengths: dict[str, int] = {}
        total_length = 0

        for chunk in authorized_chunks:
            # Skip chunks whose body was completely stripped by prompt-injection sanitization.
            if not chunk.sanitized_text.strip():
                continue
            body_tokens = self._body_tokens_by_chunk_id[chunk.chunk_id]
            metadata_tokens = self._metadata_tokens_by_chunk_id[chunk.chunk_id]
            length = len(body_tokens) + len(metadata_tokens)
            if length == 0:
                continue
            eligible_chunks.append(chunk)
            chunk_lengths[chunk.chunk_id] = length
            total_length = total_length + length

        if not eligible_chunks:
            return []

        total_eligible_docs = len(eligible_chunks)
        average_chunk_length = total_length / total_eligible_docs
        idf_table = self.compute_authorized_idf_table(eligible_chunks)
        unseen_term_idf = compute_smooth_idf(total_eligible_docs, 0)

        # Step 4: Score each authorized chunk.
        scored_hits: list[RetrievalHit] = []
        for chunk in eligible_chunks:
            body_tokens = self._body_tokens_by_chunk_id[chunk.chunk_id]
            metadata_tokens = self._metadata_tokens_by_chunk_id[chunk.chunk_id]
            body_counts = Counter(body_tokens)
            metadata_counts = Counter(metadata_tokens)
            doc_length = chunk_lengths[chunk.chunk_id]

            bm25_score = 0.0
            matched_terms: list[str] = []

            for term in unique_search_terms:
                body_tf = body_counts.get(term, 0)
                metadata_tf = metadata_counts.get(term, 0)
                weighted_tf = body_tf + (self._metadata_field_boost * metadata_tf)
                if weighted_tf <= 0.0:
                    continue

                matched_terms.append(term)
                term_idf = idf_table.get(term, unseen_term_idf)
                length_norm = 1.0 - self._b + (self._b * (doc_length / average_chunk_length))
                numerator = weighted_tf * (self._k1 + 1.0)
                denominator = weighted_tf + (self._k1 * length_norm)
                bm25_score = bm25_score + (term_idf * (numerator / denominator))

            if bm25_score <= 0.0:
                continue

            # Small phrase-proximity boost when consecutive query tokens appear adjacent.
            chunk_bigrams = _extract_bigrams(metadata_tokens + body_tokens)
            bigram_matches = 0
            for bigram in search_bigrams:
                if bigram in chunk_bigrams:
                    bigram_matches = bigram_matches + 1
            if bigram_matches > 0:
                bm25_score = bm25_score + (0.65 * bigram_matches)

            # Coverage is always measured strictly against the CURRENT turn's query terms.
            coverage = compute_idf_weighted_coverage(
                query_terms=unique_current_terms,
                matched_term_set=set(body_tokens) | set(metadata_tokens),
                idf_table=idf_table,
                unseen_term_idf=unseen_term_idf,
            )

            scored_hits.append(
                RetrievalHit(
                    chunk=chunk,
                    bm25_score=round(bm25_score, 4),
                    matched_terms=sorted(matched_terms),
                    idf_weighted_coverage=round(coverage, 4),
                )
            )

        # Step 5: Sort highest BM25 score first, deterministic tie-break on chunk_id.
        scored_hits.sort(
            key=lambda hit: (-hit.bm25_score, -hit.idf_weighted_coverage, hit.chunk.chunk_id)
        )
        return scored_hits[:top_k]


def _extract_bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    """Return adjacent token pairs for lightweight phrase-proximity scoring."""
    bigrams: set[tuple[str, str]] = set()
    for index in range(len(tokens) - 1):
        bigrams.add((tokens[index], tokens[index + 1]))
    return bigrams


def compute_idf_weighted_coverage(
    query_terms: list[str],
    matched_term_set: set[str],
    idf_table: dict[str, float],
    unseen_term_idf: float,
) -> float:
    """Measure what share of the query's informative IDF mass is covered.

    Out-of-corpus terms (df == 0 in authorized chunks) receive `unseen_term_idf`
    (the highest possible weight), so generic words like 'northwind' or 'policy'
    cannot disguise a missing core subject like 'sushi' or 'cypress'.
    """
    if not query_terms:
        return 0.0

    total_idf_weight = 0.0
    matched_idf_weight = 0.0

    for term in query_terms:
        weight = idf_table.get(term, unseen_term_idf)
        total_idf_weight = total_idf_weight + weight
        if term in matched_term_set:
            matched_idf_weight = matched_idf_weight + weight

    if total_idf_weight <= 0.0:
        return 0.0
    return matched_idf_weight / total_idf_weight
