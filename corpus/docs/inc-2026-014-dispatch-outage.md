---
doc_id: inc-2026-014-dispatch-outage
doc_family: inc-2026-014-dispatch-outage
title: Postmortem INC-2026-014: Dispatch Core Outage
category: incident-postmortem
access_level: engineering
version: 1
updated_at: 2026-03-19
---

# Postmortem INC-2026-014: Dispatch Core Outage

## Incident Summary

On March 17, 2026, Severity 1 incident INC-2026-014 caused a 47-minute dispatch outage across all five hubs during morning route generation.

## Root Cause and Remediation

The root cause was PostgreSQL connection pool exhaustion in dispatch-core triggered by an unindexed query against manifest_stops that locked table pages. Engineering added a composite index on (hub_id, scheduled_at) and capped connection pool wait timeout at 2 seconds.
