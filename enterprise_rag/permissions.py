"""Role-based access control (RBAC) enforcement for enterprise RAG.

Security invariant:
Every retrieval call MUST filter chunks through `filter_chunks_for_user`
BEFORE computing term frequencies, IDF weights, or BM25 rankings. That way
restricted chunks never enter the ranking pool and cannot leak either text
or corpus statistics.
"""

from __future__ import annotations

import json
from pathlib import Path

from enterprise_rag.models import Citation, DocumentChunk, UserPersona


# Closed set of recognized access tiers. Unknown labels fail closed.
VALID_ACCESS_LEVELS: frozenset[str] = frozenset(
    {
        "public",
        "employee",
        "engineering",
        "hr-restricted",
        "exec-only",
    }
)

# Restrictiveness order used only when resolving an accidental cross-tier duplicate
# (if identical text appears under two tiers, keep the stricter tier).
ACCESS_RESTRICTIVENESS_RANK: dict[str, int] = {
    "public": 1,
    "employee": 2,
    "engineering": 3,
    "hr-restricted": 3,
    "exec-only": 4,
}


def validate_access_level(access_level: str) -> str:
    """Verify an access level is known; fail closed on missing or unknown labels."""
    cleaned_level = access_level.strip()
    if cleaned_level not in VALID_ACCESS_LEVELS:
        raise ValueError(
            f"Unknown access_level '{access_level}'. "
            f"Must be one of: {sorted(VALID_ACCESS_LEVELS)}"
        )
    return cleaned_level


def load_users(users_file_path: Path) -> dict[str, UserPersona]:
    """Load and validate user personas from corpus/users.json."""
    # Step 1: Parse JSON from disk.
    raw_payload = json.loads(users_file_path.read_text(encoding="utf-8"))
    raw_user_entries = raw_payload.get("users", [])
    if not raw_user_entries:
        raise ValueError(f"No users found in {users_file_path}")

    # Step 2: Validate every persona and every access tier (fail closed).
    users_by_id: dict[str, UserPersona] = {}
    for entry in raw_user_entries:
        user_id = str(entry["user_id"]).strip()
        if not user_id:
            raise ValueError("User entry is missing a non-empty user_id")

        validated_levels: set[str] = set()
        for raw_level in entry.get("allowed_access_levels", []):
            validated_levels.add(validate_access_level(str(raw_level)))

        persona = UserPersona(
            user_id=user_id,
            name=str(entry["name"]).strip(),
            role=str(entry["role"]).strip(),
            allowed_access_levels=frozenset(validated_levels),
        )
        users_by_id[user_id] = persona

    return users_by_id


def user_can_access(user: UserPersona, access_level: str) -> bool:
    """Return True only when the access level is valid and explicitly granted."""
    validated_level = validate_access_level(access_level)
    if validated_level in user.allowed_access_levels:
        return True
    return False


def filter_chunks_for_user(
    all_chunks: list[DocumentChunk],
    user: UserPersona,
) -> list[DocumentChunk]:
    """Return only chunks the user is authorized to read.

    Called strictly BEFORE BM25 indexing and ranking so unauthorized chunks
    are never scored or seen by the answerer.
    """
    authorized_chunks: list[DocumentChunk] = []
    for chunk in all_chunks:
        if user_can_access(user, chunk.access_level):
            authorized_chunks.append(chunk)
    return authorized_chunks


def verify_citations_authorized(
    citations: list[Citation],
    authorized_chunks_by_id: dict[str, DocumentChunk],
    user: UserPersona,
) -> list[str]:
    """Defense-in-depth post-check verifying every cited chunk exists and is allowed."""
    violations: list[str] = []
    for citation in citations:
        chunk = authorized_chunks_by_id.get(citation.chunk_id)
        if chunk is None:
            violations.append(
                f"Citation '{citation.chunk_id}' does not exist in user's authorized chunks."
            )
            continue

        if not user_can_access(user, chunk.access_level):
            violations.append(
                f"Citation '{citation.chunk_id}' has restricted access_level '{chunk.access_level}' "
                f"for user '{user.user_id}'."
            )

    return violations
