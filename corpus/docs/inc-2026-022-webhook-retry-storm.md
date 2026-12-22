---
doc_id: inc-2026-022-webhook-retry-storm
doc_family: inc-2026-022-webhook-retry-storm
title: Postmortem INC-2026-022: Webhook Retry Storm
category: incident-postmortem
access_level: engineering
version: 1
updated_at: 2026-05-04
---

# Postmortem INC-2026-022: Webhook Retry Storm

## Incident Summary

On May 1, 2026, Severity 2 incident INC-2026-022 produced a webhook delivery backlog of 180,000 queued events lasting 95 minutes.

## Root Cause and Remediation

A fixed 5-second retry loop without jitter amplified a single customer endpoint returning HTTP 503 into global worker starvation. Engineering replaced fixed retries with exponential backoff plus full jitter capped at 60 minutes and added per-tenant circuit breakers.
