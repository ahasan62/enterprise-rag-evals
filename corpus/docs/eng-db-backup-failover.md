---
doc_id: eng-db-backup-failover
doc_family: eng-db-backup-failover
title: PostgreSQL Backup and Disaster Recovery
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-08-05
---

# PostgreSQL Backup and Disaster Recovery

## Backup Cadence and Objectives

The billing-ledger PostgreSQL database streams continuous WAL archives to encrypted S3 buckets and takes full nightly snapshots at 03:00 UTC. Our Recovery Point Objective (RPO) is 5 minutes and our Recovery Time Objective (RTO) is 25 minutes.

## Failover Drills

Infrastructure engineering executes live regional failover drills on the first Wednesday of every quarter against staging mirrors.
