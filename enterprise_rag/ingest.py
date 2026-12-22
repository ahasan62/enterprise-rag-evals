"""Corpus ingestion with schema validation, version resolution, and deduplication.

Pipeline invariants enforced here:
1. Fail closed on missing or invalid access_level frontmatter.
2. When multiple versions of a document family exist, the newest version wins
   and older versions are excluded from the active index (recorded in IngestReport).
3. Duplicate documents with identical normalized content are collapsed to one
   canonical copy so duplicate files do not crowd out distinct top-K evidence.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from enterprise_rag.models import IngestReport, RawDocument
from enterprise_rag.permissions import (
    ACCESS_RESTRICTIVENESS_RANK,
    validate_access_level,
)


REQUIRED_FRONTMATTER_FIELDS: tuple[str, ...] = (
    "doc_id",
    "doc_family",
    "title",
    "category",
    "access_level",
    "version",
    "updated_at",
)


def parse_markdown_document(file_path: Path) -> RawDocument:
    """Parse a Markdown file with YAML-style frontmatter into a RawDocument.

    Step 1: Read UTF-8 text and locate opening/closing '---' frontmatter lines.
    Step 2: Parse key: value metadata fields and validate required keys.
    Step 3: Validate access_level strictly (fail closed on unknown values).
    """
    raw_text = file_path.read_text(encoding="utf-8")
    lines = raw_text.splitlines()

    if len(lines) < 3 or lines[0].strip() != "---":
        raise ValueError(f"Document {file_path} is missing opening '---' frontmatter.")

    closing_line_index = -1
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            closing_line_index = index
            break

    if closing_line_index == -1:
        raise ValueError(f"Document {file_path} is missing closing '---' frontmatter.")

    metadata: dict[str, str] = {}
    for line in lines[1:closing_line_index]:
        stripped_line = line.strip()
        if not stripped_line or stripped_line.startswith("#"):
            continue
        if ":" not in stripped_line:
            raise ValueError(
                f"Malformed frontmatter line in {file_path}: '{stripped_line}'"
            )
        key, value = stripped_line.split(":", 1)
        metadata[key.strip()] = value.strip()

    for required_field in REQUIRED_FRONTMATTER_FIELDS:
        if required_field not in metadata or not metadata[required_field]:
            raise ValueError(
                f"Document {file_path} is missing required field '{required_field}'."
            )

    validated_access_level = validate_access_level(metadata["access_level"])
    version_number = int(metadata["version"])
    supersedes_doc_id = metadata.get("supersedes") or None

    body_lines = lines[closing_line_index + 1 :]
    body_text = "\n".join(body_lines).strip()

    return RawDocument(
        doc_id=metadata["doc_id"],
        doc_family=metadata["doc_family"],
        title=metadata["title"],
        category=metadata["category"],
        access_level=validated_access_level,
        version=version_number,
        updated_at=metadata["updated_at"],
        body=body_text,
        source_path=str(file_path),
        supersedes=supersedes_doc_id,
    )


def resolve_document_versions(
    raw_documents: list[RawDocument],
) -> tuple[list[RawDocument], list[str]]:
    """Keep only the newest version of each document family.

    Step 1: Group documents by (doc_family, access_level) so a lower-privilege
            document can never silently overwrite a higher-privilege family.
    Step 2: Pick the highest (version, updated_at, doc_id) in each group.
    Step 3: Also drop any document explicitly named in an active doc's
            `supersedes` field when both share the same access_level.
    """
    grouped_by_family: dict[tuple[str, str], list[RawDocument]] = {}
    for document in raw_documents:
        family_key = (document.doc_family, document.access_level)
        if family_key not in grouped_by_family:
            grouped_by_family[family_key] = []
        grouped_by_family[family_key].append(document)

    family_winners: list[RawDocument] = []
    superseded_ids: set[str] = set()

    for family_key in sorted(grouped_by_family.keys()):
        candidates = grouped_by_family[family_key]
        sorted_candidates = sorted(
            candidates,
            key=lambda doc: (doc.version, doc.updated_at, doc.doc_id),
        )
        newest_document = sorted_candidates[-1]
        family_winners.append(newest_document)

        for older_document in sorted_candidates[:-1]:
            superseded_ids.add(older_document.doc_id)

    # Check explicit `supersedes` pointers within the same access tier.
    winners_by_id: dict[str, RawDocument] = {}
    for doc in family_winners:
        winners_by_id[doc.doc_id] = doc

    for doc in family_winners:
        if doc.supersedes is None:
            continue
        target_doc = winners_by_id.get(doc.supersedes)
        if target_doc is not None and target_doc.access_level == doc.access_level:
            superseded_ids.add(target_doc.doc_id)

    active_documents: list[RawDocument] = []
    for doc in family_winners:
        if doc.doc_id not in superseded_ids:
            active_documents.append(doc)

    return active_documents, sorted(superseded_ids)


def _compute_normalized_body_hash(document: RawDocument) -> str:
    """Hash body text ignoring title line and incidental whitespace differences.

    Why ignore the top '# Title' line: mirrored SharePoint or wiki copies often
    append '(Copy)' or '(Backup)' to the title while carrying identical body text.
    """
    body_lines_without_h1: list[str] = []
    for line in document.body.splitlines():
        stripped_line = line.strip()
        if stripped_line.startswith("# ") and not body_lines_without_h1:
            continue
        body_lines_without_h1.append(stripped_line)

    joined_body = " ".join(body_lines_without_h1).lower()
    collapsed_body = re.sub(r"\s+", " ", joined_body).strip()
    return hashlib.sha256(collapsed_body.encode("utf-8")).hexdigest()


def deduplicate_documents(
    documents: list[RawDocument],
) -> tuple[list[RawDocument], list[str]]:
    """Collapse exact body duplicates into one canonical document.

    Selection tie-break rules (in order):
    1. Higher access restrictiveness wins (prevents accidental downgrade if an
       identical memo were ever copied to a broader folder).
    2. Newer (version, updated_at) wins.
    3. Shorter doc_id (e.g. 'hr-expense-policy' beats 'hr-expense-policy-copy').
    """
    documents_by_hash: dict[str, list[RawDocument]] = {}
    for document in documents:
        body_hash = _compute_normalized_body_hash(document)
        if body_hash not in documents_by_hash:
            documents_by_hash[body_hash] = []
        documents_by_hash[body_hash].append(document)

    unique_documents: list[RawDocument] = []
    duplicate_doc_ids: list[str] = []

    for body_hash in sorted(documents_by_hash.keys()):
        group = documents_by_hash[body_hash]
        if len(group) == 1:
            unique_documents.append(group[0])
            continue

        # Sort so the canonical winner comes first.
        ranked_group = sorted(
            group,
            key=lambda doc: (
                -ACCESS_RESTRICTIVENESS_RANK[doc.access_level],
                -doc.version,
                doc.updated_at,
                len(doc.doc_id),
                doc.doc_id,
            ),
        )
        # Re-check updated_at preference (newer date should win on ties).
        canonical_doc = ranked_group[0]
        for candidate in ranked_group[1:]:
            candidate_rank = ACCESS_RESTRICTIVENESS_RANK[candidate.access_level]
            winner_rank = ACCESS_RESTRICTIVENESS_RANK[canonical_doc.access_level]
            if candidate_rank != winner_rank:
                continue
            if candidate.version != canonical_doc.version:
                continue
            if candidate.updated_at > canonical_doc.updated_at:
                canonical_doc = candidate

        unique_documents.append(canonical_doc)
        for doc in group:
            if doc.doc_id != canonical_doc.doc_id:
                duplicate_doc_ids.append(doc.doc_id)

    unique_documents.sort(key=lambda doc: doc.doc_id)
    duplicate_doc_ids.sort()
    return unique_documents, duplicate_doc_ids


def load_corpus(docs_dir: Path) -> tuple[list[RawDocument], IngestReport]:
    """Load, validate, version-resolve, and deduplicate all Markdown corpus docs."""
    # Step 1: Discover and parse all committed Markdown files deterministically.
    markdown_files = sorted(docs_dir.glob("*.md"))
    if not markdown_files:
        raise FileNotFoundError(f"No Markdown corpus files found in {docs_dir}")

    raw_documents: list[RawDocument] = []
    for file_path in markdown_files:
        raw_documents.append(parse_markdown_document(file_path))

    # Step 2: Keep newest version per document family.
    latest_documents, superseded_doc_ids = resolve_document_versions(raw_documents)

    # Step 3: Remove exact content duplicates.
    canonical_documents, duplicate_doc_ids = deduplicate_documents(latest_documents)

    report = IngestReport(
        total_files_read=len(raw_documents),
        active_document_count=len(canonical_documents),
        superseded_doc_ids=superseded_doc_ids,
        duplicate_doc_ids=duplicate_doc_ids,
    )
    return canonical_documents, report
