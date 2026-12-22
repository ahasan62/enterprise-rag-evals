"""Command-line interface for querying and inspecting the Northwind RAG pipeline.

Runs completely offline by default (BM25 + ExtractiveAnswerer). The `--llm`
flag is explicitly opt-in and stays OFF unless a user wires an LLMClient.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from enterprise_rag.pipeline import DEFAULT_CORPUS_DIR, EnterpriseRAGPipeline


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enterprise_rag",
        description="Permission-safe enterprise RAG CLI for Northwind Logistics.",
    )
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        default=DEFAULT_CORPUS_DIR,
        help="Path to the corpus directory (default: ./corpus).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    ask_parser = subparsers.add_parser("ask", help="Ask a question as a specific persona.")
    ask_parser.add_argument("--user", required=True, help="Persona user_id (e.g. alex_newhire).")
    ask_parser.add_argument("--question", required=True, help="Question to answer.")
    ask_parser.add_argument(
        "--top-k",
        type=int,
        default=4,
        help="Number of authorized chunks to retrieve (default: 4).",
    )
    ask_parser.add_argument(
        "--llm",
        action="store_true",
        default=False,
        help=(
            "Optional LLM answerer mode (OFF by default). Requires wiring a "
            "provider LLMClient in code; never invokes paid APIs automatically."
        ),
    )

    subparsers.add_parser("list-users", help="Print configured user personas and access tiers.")
    subparsers.add_parser(
        "inspect-corpus",
        help="Print corpus ingest audit (active, superseded, duplicate docs, chunk counts).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_argument_parser()
    args = parser.parse_args(argv)

    if args.command == "ask" and args.llm:
        print(
            "Error: --llm mode is opt-in and has no built-in paid API provider configured. "
            "Pass a custom LLMClient implementation to LLMAnswerer(...) in Python, or "
            "omit --llm to run the offline BM25 + extractive default.",
            file=sys.stderr,
        )
        return 2

    pipeline = EnterpriseRAGPipeline.from_corpus_dir(corpus_dir=args.corpus_dir)

    if args.command == "list-users":
        for user_id in sorted(pipeline.users_by_id.keys()):
            user = pipeline.users_by_id[user_id]
            levels = ", ".join(sorted(user.allowed_access_levels))
            print(f"- {user.user_id:<16} | {user.role:<34} | [{levels}]")
        return 0

    if args.command == "inspect-corpus":
        report = pipeline.ingest_report
        print(f"Raw files read:       {report.total_files_read}")
        print(f"Active canonical docs:{report.active_document_count}")
        print(f"Superseded docs ({len(report.superseded_doc_ids)}):  {', '.join(report.superseded_doc_ids)}")
        print(f"Duplicate docs ({len(report.duplicate_doc_ids)}):   {', '.join(report.duplicate_doc_ids)}")
        print(f"Indexed chunks:       {len(pipeline.chunks)}")
        return 0

    if args.command == "ask":
        result = pipeline.ask(
            question=args.question,
            user_id=args.user,
            top_k=args.top_k,
        )
        print(f"User:    {result.user_id}")
        print(f"Refused: {result.refused}")
        print(f"Answer:  {result.answer}")
        if result.citations:
            print("Citations:")
            for citation in result.citations:
                print(
                    f"  - [{citation.chunk_id}] {citation.title} :: "
                    f"{citation.section} ({citation.access_level})"
                )
        if result.injection_warnings:
            print("Safety warnings:")
            for warning in result.injection_warnings:
                print(f"  - {warning}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
