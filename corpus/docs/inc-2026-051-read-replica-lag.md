---
doc_id: inc-2026-051-read-replica-lag
doc_family: inc-2026-051-read-replica-lag
title: Postmortem INC-2026-051: Tracking Portal Read-Replica Lag
category: incident-postmortem
access_level: engineering
version: 1
updated_at: 2026-11-14
---

# Postmortem INC-2026-051: Tracking Portal Read-Replica Lag

## Incident Summary

On November 12, 2026, Severity 2 incident INC-2026-051 caused stale shipment tracking statuses on the customer portal for 19 minutes, with read-replica lag peaking at 142 seconds.

## Root Cause and Remediation

An unthrottled bulk invoice backfill job saturated PostgreSQL replication bandwidth on the billing-ledger read replica. Engineering throttled backfill batches to 500 rows per second and configured tracking reads to fall back to the primary database whenever replica lag exceeds 10 seconds.
