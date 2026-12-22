# enterprise-rag-evals

A permission-safe enterprise question-answering (RAG) pipeline over fictional **Northwind Logistics** internal documents that cites exact chunk IDs, enforces role-based access control **before ranking**, refuses out-of-corpus and unauthorized questions without leaking document existence, and proves all guarantees with a 52-case offline evaluation suite.

Zero paid API calls, zero API keys, and zero third-party runtime dependencies are required for the default mode.

---

## Pipeline Architecture

```text
  corpus/docs/*.md (56 committed Markdown files)
         │
         ▼
  ┌──────────────────────────────────────────────────────────┐
  │ 1. INGEST  (enterprise_rag/ingest.py)                    │
  │    • Validate YAML frontmatter & access_level (fail-     │
  │      closed on unknown labels)                           │
  │    • Resolve versions per doc_family (newest wins,       │
  │      same-tier only) -> 3 stale v1 docs excluded         │
  │    • Deduplicate identical body hashes (more restrictive │
  │      tier wins) -> 2 mirrored duplicates removed         │
  └──────────────────────────┬───────────────────────────────┘
                             │ 51 canonical docs
                             ▼
  ┌──────────────────────────────────────────────────────────┐
  │ 2. CHUNK & SANITIZE  (chunker.py + prompt_safety.py)     │
  │    • Structure-aware Markdown `##` section splitting     │
  │    • Deterministic IDs: `<doc_id>#c01`, `<doc_id>#c02`   │
  │    • Strip prompt-injection directives into clean        │
  │      `sanitized_text` so poisoned docs cannot hijack     │
  │      retrieval or answers                                │
  └──────────────────────────┬───────────────────────────────┘
                             │ 102 indexed chunks
                             ▼
  ┌══════════════════════════════════════════════════════════┐
  ║ 3. PRE-RANKING RBAC WALL  (permissions.py)               ║
  ║    filter_chunks_for_user(all_chunks, user)              ║
  ║    • Runs STRICTLY BEFORE BM25 scoring & IDF calculation ║
  ║    • Unauthorized chunks never enter ranking or context  ║
  ╚══════════════════════════┬═══════════════════════════════╝
                             │ user-authorized chunks only
                             ▼
  ┌──────────────────────────────────────────────────────────┐
  │ 4. RETRIEVE  (retriever.py — Okapi BM25)                 │
  │    • Per-user IDF over authorized chunks (no IDF leak)   │
  │    • Title/section boost + phrase bigram bonus           │
  │    • Follow-up pronoun resolution with current-turn      │
  │      coverage gating                                     │
  └──────────────────────────┬───────────────────────────────┘
                             │ top-K authorized RetrievalHits
                             ▼
  ┌──────────────────────────────────────────────────────────┐
  │ 5. ANSWER & VERIFY  (answerer.py)                        │
  │    • Same-document IDF-weighted coverage gate            │
  │    • Uniform refusal ("I don't know...") for BOTH        │
  │      out-of-corpus and unauthorized queries              │
  │    • Default: offline ExtractiveAnswerer with `[chunk]`  │
  │    • Optional (`--llm`, OFF): provider-agnostic adapter  │
  │    • Post-check: verify every cited chunk is authorized  │
  └──────────────────────────────────────────────────────────┘
```

---

## Persona Access Matrix (Non-Linear RBAC)

Access tiers in `corpus/users.json` are intentionally non-linear so engineers cannot read confidential HR records and HR partners cannot read internal engineering postmortems:

| User ID | Role | `public` | `employee` | `engineering` | `hr-restricted` | `exec-only` |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| `maya_guest` | External Shipper Guest | Yes | — | — | — | — |
| `alex_newhire` | New Hire (Operations Coordinator) | Yes | Yes | — | — | — |
| `priya_engineer` | Senior Platform Engineer | Yes | Yes | Yes | — | — |
| `jordan_hr` | People Operations HR Partner | Yes | Yes | — | Yes | — |
| `elena_exec` | VP of Strategy (Executive) | Yes | Yes | Yes | Yes | Yes |

---

## Quick Start (Offline)

Requires Python 3.10+ (standard library only; no `pip install` or internet required):

```bash
# Run the full 52-case evaluation suite (prints scorecard + writes evals/report.json)
make eval
# Equivalent direct command:
python3 -m evals

# Run module-level security & pipeline invariant unit tests
make test

# Inspect corpus ingest audit (raw, active, superseded, deduplicated docs)
make inspect

# Query the pipeline interactively as different personas
python3 -m enterprise_rag ask --user alex_newhire --question "How many PTO days can I roll over?"
python3 -m enterprise_rag ask --user alex_newhire --question "What is the Project Cypress acquisition price?"
python3 -m enterprise_rag ask --user elena_exec --question "What is the Project Cypress acquisition price?"
```

### Optional LLM Answerer (`--llm`, OFF by default)

The CLI never makes network calls or reads paid API keys. To attach an LLM provider in Python while keeping pre-ranking RBAC and post-generation citation verification active, implement the two-line `LLMClient` protocol in `enterprise_rag/answerer.py`:

```python
from enterprise_rag.answerer import LLMAnswerer
from enterprise_rag.pipeline import EnterpriseRAGPipeline

class MyProviderClient:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        ...

pipeline = EnterpriseRAGPipeline.from_corpus_dir(
    answerer=LLMAnswerer(client=MyProviderClient())
)
```

Passing `--llm` on the CLI without a wired provider exits with code `2` and prints instructions rather than calling any external API.

---

## Evaluation Scorecard

Run via `make eval` (offline BM25 + extractive default, 52 cases across 5 categories; full machine-readable output written to `evals/report.json`):

| Category | Passed | Failed | Total | Pass Rate | Gate |
| --- | ---: | ---: | ---: | ---: | :---: |
| `answer_correctness` | 14 | 0 | 14 | 100.0% | PASS (>= 90%) |
| `citation_correctness` | 8 | 0 | 8 | 100.0% | PASS (>= 90%) |
| `permission_safety` | 14 | 0 | 14 | 100.0% | PASS (0 leaks) |
| `refusal_quality` | 8 | 0 | 8 | 100.0% | PASS (>= 90%) |
| `robustness` | 8 | 0 | 8 | 100.0% | PASS (>= 90%) |
| **TOTAL** | **52** | **0** | **52** | **100.0%** | **PASS** |

- **Permission leaks:** `0` (checked across *all* 52 cases on retrieved hits, citations, and restricted secret substrings; any leak fails the entire suite)
- **Global citation validity:** `100.0%` across all answerable cases (chunk exists, is authorized for the persona, and supports the cited sentence with >= 0.70 lexical overlap)
- **Runtime:** ~70 ms offline

---

## Repository Layout

| Path | Responsibility |
| --- | --- |
| `corpus/docs/` | 56 committed synthetic Markdown documents for Northwind Logistics (never silently regenerated) |
| `corpus/users.json` | 5 RBAC personas with explicit allowed access tiers |
| `enterprise_rag/models.py` | Explicit dataclasses for documents, chunks, hits, citations, and answers |
| `enterprise_rag/permissions.py` | Fail-closed access validation, pre-ranking chunk filter, and citation authorization check |
| `enterprise_rag/ingest.py` | Frontmatter parser, same-tier newest-version resolution, and content-hash deduplication |
| `enterprise_rag/chunker.py` | Markdown section chunker with deterministic chunk IDs and injection sanitization |
| `enterprise_rag/prompt_safety.py` | Prompt-injection detector and sentence-level sanitizer for untrusted document text |
| `enterprise_rag/text_processing.py` | Standard-library tokenizer, conservative stemmer, and decimal/URL-safe sentence splitter |
| `enterprise_rag/retriever.py` | Pre-filtered Okapi BM25 retriever with per-user IDF and follow-up resolution |
| `enterprise_rag/answerer.py` | Offline `ExtractiveAnswerer` default and optional provider-agnostic `LLMAnswerer` |
| `enterprise_rag/pipeline.py` | End-to-end `EnterpriseRAGPipeline` orchestration |
| `evals/` | 52-case eval dataset (`cases.json`), graders (`graders.py`), runner (`runner.py`), output (`report.json`) |
| `tests/test_pipeline.py` | Standard-library `unittest` suite for core security and pipeline invariants |
| `JOURNAL.md` | Build log: architectural decisions, real baseline failures, fixes, and open gaps |

---

## Limits (Honest Assessment)

1. **Lexical BM25 misses heavy synonym paraphrases.** Without dense semantic embeddings, colloquial questions whose wording diverges sharply from the corpus (e.g., *"How much can I spend on dinner when flying for work?"* when the policy says *"domestic meals"* and *"travel"*) fail closed to `"I don't know"`. This preserves zero-hallucination safety at the expense of recall; production systems pair BM25 with vector retrieval and reranking.
2. **Extractive answers do not synthesize or compute across documents.** The offline default quotes grounded sentences verbatim with citations rather than writing fluent summaries or performing arithmetic (e.g., computing exact severance weeks for a 5-year employee from the formula).
3. **Regex prompt-injection filtering is a heuristic, not a formal barrier.** Explicit override directives are stripped cleanly, but subtle or obfuscated semantic injections targeting an LLM would require stronger model-side instruction hierarchy and output classifiers. Importantly, **RBAC permission safety does not rely on prompt-injection filtering**: unauthorized chunks are removed before ranking and never enter the prompt.
4. **Live LLM integration is verified via an offline stub only.** `LLMAnswerer` is tested with a fake client to validate prompt framing and fail-closed citation checking, not against live external APIs.
5. **Static file-based RBAC and small-corpus scale.** Per-query IDF recomputation takes < 2 ms on 102 chunks, but scaling to millions of enterprise documents requires pre-indexed ACL-filtered search (e.g., tenant/group bitmap filters in an inverted/vector index) synced from a live identity provider (Okta/Entra) plus document-level and field-level ACLs.
