---
doc_id: inc-2026-039-coldchain-alert-delay
doc_family: inc-2026-039-coldchain-alert-delay
title: Postmortem INC-2026-039: Cold-Chain Alert Delay
category: incident-postmortem
access_level: engineering
version: 1
updated_at: 2026-08-29
---

# Postmortem INC-2026-039: Cold-Chain Alert Delay

## Incident Summary

On August 27, 2026, Severity 1 incident INC-2026-039 delayed cold-chain temperature excursion alerting by 28 minutes on a Newark pharmaceutical route.

## Root Cause and Remediation

Continuous Kafka consumer group rebalance loops in coldchain-ingest were triggered by repeated OOM kills on 2 GiB pods. Engineering raised the pod memory limit from 2 GiB to 4 GiB and isolated high-priority alarm events onto a dedicated Kafka topic separate from telemetry archiving.
