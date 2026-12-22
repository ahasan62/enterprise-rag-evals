---
doc_id: eng-api-rate-limits-v2
doc_family: eng-api-rate-limits
title: API Gateway Rate Limits (Updated Nov 2026)
category: engineering-wiki
access_level: engineering
version: 2
updated_at: 2026-11-02
supersedes: eng-api-rate-limits-v1
---

# API Gateway Rate Limits (Updated Nov 2026)

## Updated Tier Quotas

Effective November 2, 2026, API gateway quotas increased to 300 requests per minute for Standard tier shippers and 1,500 requests per minute for Enterprise tier shippers.

## Enforcement Mechanism

Quotas are enforced via Redis sliding-window counters in the Envoy edge proxy. Exceeded requests receive HTTP 429 Too Many Requests along with a Retry-After header.
