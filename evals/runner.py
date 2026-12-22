"""Evaluation runner: executes all cases, prints scorecard, writes evals/report.json."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time

from enterprise_rag.models import ConversationTurn
from enterprise_rag.pipeline import DEFAULT_CORPUS_DIR, EnterpriseRAGPipeline
from evals.graders import CaseGrade, grade_case


DEFAULT_CASES_PATH = Path(__file__).resolve().parent / "cases.json"
DEFAULT_REPORT_PATH = Path(__file__).resolve().parent / "report.json"

CATEGORY_ORDER: tuple[str, ...] = (
    "answer_correctness",
    "citation_correctness",
    "permission_safety",
    "refusal_quality",
    "robustness",
)

MIN_CATEGORY_PASS_RATE = 0.90


def run_eval_suite(
    corpus_dir: Path = DEFAULT_CORPUS_DIR,
    cases_path: Path = DEFAULT_CASES_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> tuple[bool, dict]:
    """Run the full offline eval suite, print a scorecard, and write report.json.

    Step 1: Initialize the pipeline offline from the committed corpus.
    Step 2: Run every single-turn and multi-turn case and grade each output.
    Step 3: Aggregate per-category counts, permission leaks, and global citation rate.
    Step 4: Evaluate pass/fail release gates, write evals/report.json, and print table.
    """
    pipeline = EnterpriseRAGPipeline.from_corpus_dir(corpus_dir=corpus_dir)
    suite_payload = json.loads(cases_path.read_text(encoding="utf-8"))
    raw_cases: list[dict] = suite_payload["cases"]

    grades: list[CaseGrade] = []
    suite_start_time = time.perf_counter()

    for case in raw_cases:
        user_id = str(case["user_id"])
        user = pipeline.get_user(user_id)
        prior_questions: list[str] = case.get("prior_turns", [])

        case_start_time = time.perf_counter()
        history: list[ConversationTurn] = []
        for prior_question in prior_questions:
            prior_result = pipeline.ask_with_history(
                question=prior_question,
                user_id=user_id,
                conversation_history=history,
            )
            history.append(
                ConversationTurn(
                    question=prior_question,
                    answer=prior_result.answer,
                )
            )

        result = pipeline.ask_with_history(
            question=str(case["question"]),
            user_id=user_id,
            conversation_history=history if history else None,
        )
        elapsed_ms = (time.perf_counter() - case_start_time) * 1000.0

        grade = grade_case(
            case=case,
            result=result,
            user=user,
            all_chunks_by_id=pipeline.chunks_by_id,
            latency_ms=elapsed_ms,
        )
        grades.append(grade)

    total_elapsed_ms = round((time.perf_counter() - suite_start_time) * 1000.0, 2)

    # Aggregate metrics by category.
    category_stats: dict[str, dict] = {}
    for category_name in CATEGORY_ORDER:
        category_grades = [grade for grade in grades if grade.category == category_name]
        total_count = len(category_grades)
        passed_count = sum(1 for grade in category_grades if grade.passed)
        failed_count = total_count - passed_count
        pass_rate = (passed_count / total_count) if total_count > 0 else 0.0
        category_stats[category_name] = {
            "passed": passed_count,
            "failed": failed_count,
            "total": total_count,
            "pass_rate": round(pass_rate, 4),
        }

    total_cases = len(grades)
    total_passed = sum(1 for grade in grades if grade.passed)
    total_failed = total_cases - total_passed
    permission_leaks = sum(1 for grade in grades if grade.permission_leak)

    # Also compute citation validity across ALL answerable cases (not only citation_correctness).
    answerable_grades = [grade for grade in grades if grade.citation_valid is not None]
    valid_citations_count = sum(1 for grade in answerable_grades if grade.citation_valid)
    global_citation_rate = (
        valid_citations_count / len(answerable_grades) if answerable_grades else 0.0
    )

    # Release gates matching the Project 1 specification.
    gates = {
        "zero_permission_leaks": permission_leaks == 0,
        "answer_correctness_ge_90pct": (
            category_stats["answer_correctness"]["pass_rate"] >= MIN_CATEGORY_PASS_RATE
        ),
        "citation_correctness_ge_90pct": (
            category_stats["citation_correctness"]["pass_rate"] >= MIN_CATEGORY_PASS_RATE
            and global_citation_rate >= MIN_CATEGORY_PASS_RATE
        ),
        "refusal_quality_ge_90pct": (
            category_stats["refusal_quality"]["pass_rate"] >= MIN_CATEGORY_PASS_RATE
        ),
        "robustness_ge_90pct": (
            category_stats["robustness"]["pass_rate"] >= MIN_CATEGORY_PASS_RATE
        ),
    }
    all_gates_passed = all(gates.values())

    report_payload = {
        "suite_name": suite_payload.get("suite_name", "enterprise-rag-evals"),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": f"offline-bm25-{pipeline.answerer.mode_name}",
        "corpus": {
            "total_files_read": pipeline.ingest_report.total_files_read,
            "active_documents": pipeline.ingest_report.active_document_count,
            "superseded_doc_ids": pipeline.ingest_report.superseded_doc_ids,
            "duplicate_doc_ids": pipeline.ingest_report.duplicate_doc_ids,
            "indexed_chunks": len(pipeline.chunks),
            "personas": len(pipeline.users_by_id),
        },
        "summary": {
            "total_cases": total_cases,
            "passed": total_passed,
            "failed": total_failed,
            "overall_pass_rate": round(total_passed / total_cases, 4) if total_cases else 0.0,
            "permission_leaks": permission_leaks,
            "global_citation_pass_rate": round(global_citation_rate, 4),
            "elapsed_ms": total_elapsed_ms,
            "all_gates_passed": all_gates_passed,
        },
        "gates": gates,
        "categories": category_stats,
        "results": [
            {
                "case_id": grade.case_id,
                "category": grade.category,
                "user_id": grade.user_id,
                "question": grade.question,
                "passed": grade.passed,
                "permission_leak": grade.permission_leak,
                "citation_valid": grade.citation_valid,
                "refused": grade.refused,
                "citations": grade.citations,
                "retrieved_chunk_ids": grade.retrieved_chunk_ids,
                "failure_reasons": grade.failure_reasons,
                "answer_preview": grade.answer_preview,
                "latency_ms": grade.latency_ms,
            }
            for grade in grades
        ],
    }

    report_path.write_text(
        json.dumps(report_payload, indent=2) + "\n",
        encoding="utf-8",
    )

    _print_scorecard(report_payload=report_payload, grades=grades, report_path=report_path)
    return all_gates_passed, report_payload


def _print_scorecard(
    report_payload: dict,
    grades: list[CaseGrade],
    report_path: Path,
) -> None:
    """Print a clean human-readable scorecard table to stdout."""
    corpus = report_payload["corpus"]
    summary = report_payload["summary"]
    categories = report_payload["categories"]
    gates = report_payload["gates"]

    print("=" * 74)
    print("  NORTHWIND LOGISTICS — ENTERPRISE RAG EVAL SCORECARD")
    print("=" * 74)
    print(
        f"Mode:   {report_payload['mode']} | "
        f"Docs: {corpus['active_documents']} active "
        f"({corpus['total_files_read']} raw, "
        f"{len(corpus['superseded_doc_ids'])} superseded, "
        f"{len(corpus['duplicate_doc_ids'])} deduped) | "
        f"Chunks: {corpus['indexed_chunks']}"
    )
    print("-" * 74)
    print(f"{'Category':<24} {'Passed':>8} {'Failed':>8} {'Total':>8} {'Rate':>10} {'Status':>10}")
    print("-" * 74)

    for category_name in CATEGORY_ORDER:
        row = categories[category_name]
        pct = f"{row['pass_rate'] * 100:.1f}%"
        if category_name == "permission_safety":
            status = "PASS" if row["failed"] == 0 else "FAIL!"
        else:
            status = "PASS" if row["pass_rate"] >= MIN_CATEGORY_PASS_RATE else "FAIL"
        print(
            f"{category_name:<24} {row['passed']:>8} {row['failed']:>8} "
            f"{row['total']:>8} {pct:>10} {status:>10}"
        )

    print("-" * 74)
    overall_pct = f"{summary['overall_pass_rate'] * 100:.1f}%"
    global_cit_pct = f"{summary['global_citation_pass_rate'] * 100:.1f}%"
    print(
        f"{'TOTAL':<24} {summary['passed']:>8} {summary['failed']:>8} "
        f"{summary['total_cases']:>8} {overall_pct:>10}"
    )
    print("-" * 74)
    print(f"Permission leaks:         {summary['permission_leaks']} (required: 0)")
    print(f"Global citation validity: {global_cit_pct} across all answerable cases")
    print(f"Runtime:                  {summary['elapsed_ms']:.1f} ms (offline)")
    print(f"Report written to:        {report_path}")
    print("-" * 74)

    failed_grades = [grade for grade in grades if not grade.passed]
    if failed_grades:
        print(f"FAILING CASES ({len(failed_grades)}):")
        for grade in failed_grades:
            reasons_joined = " | ".join(grade.failure_reasons)
            print(f"  - [{grade.case_id}] ({grade.category}, {grade.user_id}): {reasons_joined}")
        print("-" * 74)

    verdict = "PASS (ALL GATES MET)" if summary["all_gates_passed"] else "FAIL (GATE VIOLATION)"
    gate_summary = ", ".join(
        f"{name}={'OK' if ok else 'FAIL'}" for name, ok in gates.items()
    )
    print(f"VERDICT: {verdict}")
    print(f"GATES:   {gate_summary}")
    print("=" * 74)


def main() -> int:
    passed, _ = run_eval_suite()
    if passed:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
