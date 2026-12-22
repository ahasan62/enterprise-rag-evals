"""Structure-aware Markdown chunker with deterministic chunk IDs.

Splits each document by Markdown '##' sections first, then wraps long sections
on sentence boundaries so facts are never sliced mid-sentence. Each chunk also
stores prompt-injection-sanitized text for safe BM25 indexing.
"""

from __future__ import annotations

from enterprise_rag.models import DocumentChunk, RawDocument
from enterprise_rag.prompt_safety import sanitize_document_text
from enterprise_rag.text_processing import split_sentences


def _parse_markdown_sections(document: RawDocument) -> list[tuple[str, str]]:
    """Split a document body into (section_heading, section_text) pairs."""
    sections: list[tuple[str, str]] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for raw_line in document.body.splitlines():
        stripped_line = raw_line.strip()

        # Skip the top-level document title because it is stored in document.title.
        if stripped_line.startswith("# ") and not stripped_line.startswith("## "):
            continue

        if stripped_line.startswith("## "):
            section_body = "\n".join(current_lines).strip()
            if section_body:
                sections.append((current_heading, section_body))
            current_heading = stripped_line[3:].strip()
            current_lines = []
            continue

        current_lines.append(raw_line)

    trailing_body = "\n".join(current_lines).strip()
    if trailing_body:
        sections.append((current_heading, trailing_body))

    return sections


def _split_long_section(
    section_text: str,
    max_words_per_chunk: int,
    overlap_sentences: int,
) -> list[str]:
    """Break a long section into word-bounded windows along sentence boundaries."""
    words = section_text.split()
    if len(words) <= max_words_per_chunk:
        return [section_text]

    sentences = split_sentences(section_text)
    windows: list[str] = []
    current_sentences: list[str] = []
    current_word_count = 0

    for sentence in sentences:
        sentence_word_count = len(sentence.split())
        if current_sentences and (current_word_count + sentence_word_count) > max_words_per_chunk:
            windows.append(" ".join(current_sentences))
            if overlap_sentences > 0:
                current_sentences = current_sentences[-overlap_sentences:]
                current_word_count = sum(len(item.split()) for item in current_sentences)
            else:
                current_sentences = []
                current_word_count = 0

        current_sentences.append(sentence)
        current_word_count = current_word_count + sentence_word_count

    if current_sentences:
        windows.append(" ".join(current_sentences))

    return windows


def chunk_document(
    document: RawDocument,
    max_words_per_chunk: int = 160,
    overlap_sentences: int = 1,
) -> list[DocumentChunk]:
    """Convert one canonical RawDocument into deterministic DocumentChunks.

    Step 1: Parse Markdown '##' sections so each chunk aligns to a logical topic.
    Step 2: Sub-divide any section longer than `max_words_per_chunk`.
    Step 3: Sanitize untrusted prompt-injection directives per chunk and assign
            stable IDs of the form '<doc_id>#c01', '<doc_id>#c02', ...
    """
    sections = _parse_markdown_sections(document)
    chunks: list[DocumentChunk] = []
    chunk_counter = 0

    for section_heading, section_body in sections:
        text_windows = _split_long_section(
            section_text=section_body,
            max_words_per_chunk=max_words_per_chunk,
            overlap_sentences=overlap_sentences,
        )
        for window_text in text_windows:
            chunk_counter = chunk_counter + 1
            chunk_id = f"{document.doc_id}#c{chunk_counter:02d}"
            sanitized_text, injection_warnings = sanitize_document_text(window_text)

            chunk = DocumentChunk(
                chunk_id=chunk_id,
                doc_id=document.doc_id,
                doc_family=document.doc_family,
                title=document.title,
                section=section_heading,
                access_level=document.access_level,
                version=document.version,
                updated_at=document.updated_at,
                raw_text=window_text,
                sanitized_text=sanitized_text,
                source_path=document.source_path,
                injection_warnings=tuple(injection_warnings),
            )
            chunks.append(chunk)

    return chunks


def chunk_documents(
    documents: list[RawDocument],
    max_words_per_chunk: int = 160,
    overlap_sentences: int = 1,
) -> list[DocumentChunk]:
    """Chunk an entire list of canonical documents deterministically."""
    all_chunks: list[DocumentChunk] = []
    for document in documents:
        document_chunks = chunk_document(
            document=document,
            max_words_per_chunk=max_words_per_chunk,
            overlap_sentences=overlap_sentences,
        )
        all_chunks.extend(document_chunks)
    return all_chunks
