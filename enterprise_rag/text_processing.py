"""Deterministic tokenization, light stemming, and sentence splitting.

Kept strictly in the Python standard library so retrieval and evaluation run
identically offline with zero model downloads or external tokenizers.
"""

from __future__ import annotations

import re


# High-frequency English function words that add noise to lexical BM25 scores.
STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "above",
        "after",
        "again",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "during",
        "each",
        "for",
        "from",
        "get",
        "give",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "many",
        "may",
        "me",
        "more",
        "most",
        "much",
        "must",
        "my",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "please",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "tell",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "us",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
    }
)

# Short technical terms and identifiers that should never be suffix-stripped.
PROTECTED_TERMS: frozenset[str] = frozenset(
    {
        "aws",
        "bol",
        "edi",
        "eks",
        "eld",
        "hr",
        "hs",
        "idp",
        "iot",
        "jwks",
        "loi",
        "mfa",
        "mtls",
        "ntp",
        "oom",
        "p99",
        "pip",
        "pto",
        "rpo",
        "rto",
        "saml",
        "sftp",
        "sla",
        "sso",
        "usmca",
        "wal",
    }
)

# Matches alphanumeric tokens, hyphenated words/IDs, and underscored identifiers.
TOKEN_REGEX = re.compile(r"[a-zA-Z0-9]+(?:[-_][a-zA-Z0-9]+)*")
SENTENCE_SPLIT_REGEX = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"\(])')


def normalize_token(raw_token: str) -> str:
    """Apply conservative, predictable English suffix normalization.

    Why conservative: heavy stemmers collapse unrelated domain terms, while
    basic plural and verb-tense normalization lets 'policies'/'policy',
    'limits'/'limit', and 'outages'/'outage' match cleanly.
    """
    token = raw_token.lower()
    if token in PROTECTED_TERMS:
        return token

    # Do not stem identifiers containing digits or separators (e.g. inc-2026-014, l6).
    for character in token:
        if character.isdigit() or character in ("-", "_"):
            return token

    if len(token) <= 3:
        return token

    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("sses") and len(token) > 5:
        return token[:-2]
    if token.endswith("ches") or token.endswith("shes") or token.endswith("xes"):
        if len(token) > 5:
            return token[:-2]
    if token.endswith("ing") and len(token) > 5:
        stem = token[:-3]
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            stem = stem[:-1]
        return stem
    if token.endswith("ed") and len(token) > 4:
        stem = token[:-2]
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            stem = stem[:-1]
        return stem
    if token.endswith("s") and not (
        token.endswith("ss")
        or token.endswith("us")
        or token.endswith("as")
        or token.endswith("is")
    ):
        token = token[:-1]

    # Strip trailing silent 'e' on longer words so verb forms like 'caused'
    # and 'required' normalize to the same stem as 'cause' and 'require'.
    if token.endswith("e") and len(token) > 4 and not token.endswith("ee"):
        return token[:-1]

    return token


def tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    """Convert text into normalized lexical tokens for BM25 indexing and matching.

    Step 1: Find raw words and hyphenated/underscored identifiers.
    Step 2: Keep digit-bearing codes intact (e.g. inc-2026-014, tkt-4821).
    Step 3: Expand alphabetic hyphenated compounds (e.g. cold-chain -> cold, chain)
            so spaced and hyphenated spellings match identically.
    Step 4: Normalize suffixes and optionally drop stopwords.
    """
    raw_matches = TOKEN_REGEX.findall(text.lower())
    tokens: list[str] = []

    for match in raw_matches:
        has_digit = False
        for character in match:
            if character.isdigit():
                has_digit = True
                break

        if "-" in match and not has_digit:
            # Alphabetic compound word: index both the parts so "cold chain"
            # and "cold-chain" produce matching tokens.
            sub_parts = match.split("-")
            for part in sub_parts:
                if not part:
                    continue
                if remove_stopwords and part in STOPWORDS:
                    continue
                tokens.append(normalize_token(part))
            continue

        if remove_stopwords and match in STOPWORDS:
            continue

        normalized = normalize_token(match)
        if remove_stopwords and normalized in STOPWORDS:
            continue
        tokens.append(normalized)

    return tokens


def split_sentences(text: str) -> list[str]:
    """Split prose into clean sentences without breaking decimals or URLs."""
    sentences: list[str] = []
    for raw_line in text.splitlines():
        stripped_line = raw_line.strip()
        if not stripped_line:
            continue
        for candidate in SENTENCE_SPLIT_REGEX.split(stripped_line):
            cleaned_sentence = candidate.strip()
            if cleaned_sentence:
                sentences.append(cleaned_sentence)
    return sentences
