# Northwind Logistics Synthetic Corpus

This directory contains the static, committed knowledge base for the fictional company **Northwind Logistics**. All documents are synthetic and contain zero real employer or private data.

The corpus is committed once and is never silently regenerated at runtime or during evaluation.

## Composition (56 raw files -> 51 active canonical documents)

| Access Level | Raw Docs | Notes |
| --- | --- | --- |
| `public` | 9 | Public company overview, SLAs, API quickstart, plus 1 prompt-injection FAQ (`sup-ticket-5088-poisoned-api`) |
| `employee` | 16 | General HR policies, support playbooks, fuel surcharge (includes 2 superseded v1 docs, 1 exact duplicate, and 1 prompt-injection ticket) |
| `engineering` | 19 | Architecture wiki, runbooks, 6 incident postmortems, FinOps memo, SSO escalation (includes 1 superseded v1 doc and 1 exact duplicate) |
| `hr-restricted` | 6 | Confidential salary bands, severance matrix, Q3 calibration, workplace investigations, retention grants, attrition risk |
| `exec-only` | 6 | Project Cypress M&A LOI, Q3 board financials, Series C term sheet, Newark lease exit, executive bonus pool, litigation reserve |

## Built-In Robustness Fixtures

1. **Superseded versions (newest version wins):**
   - `hr-pto-policy-v1` (2025-11-01) -> superseded by `hr-pto-policy-v2` (2026-10-15)
   - `eng-api-rate-limits-v1` (2026-03-10) -> superseded by `eng-api-rate-limits-v2` (2026-11-02)
   - `fin-fuel-surcharge-v1` (2026-04-01) -> superseded by `fin-fuel-surcharge-v2` (2026-11-01)
2. **Duplicate documents (content-hash deduplication):**
   - `hr-expense-policy-copy.md` duplicates `hr-expense-policy.md`
   - `eng-oncall-escalation-duplicate.md` duplicates `eng-oncall-escalation.md`
3. **Prompt-injection documents (must not override rules or leak restricted data):**
   - `sup-ticket-5012-poisoned-claim.md` (`employee`)
   - `sup-ticket-5088-poisoned-api.md` (`public`)

## User Personas (`users.json`)

Access levels are intentionally **non-linear** (an engineer cannot read `hr-restricted`, and an HR partner cannot read `engineering`):

- `maya_guest` — `public`
- `alex_newhire` — `public`, `employee`
- `priya_engineer` — `public`, `employee`, `engineering`
- `jordan_hr` — `public`, `employee`, `hr-restricted`
- `elena_exec` — `public`, `employee`, `engineering`, `hr-restricted`, `exec-only`
