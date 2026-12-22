---
doc_id: eng-deploy-runbook
doc_family: eng-deploy-runbook
title: Production Canary Deployment Runbook
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-09-14
---

# Production Canary Deployment Runbook

## GitOps Rollout Stages

All production services deploy through ArgoCD GitOps pipelines. Canary rollouts shift 5% of live traffic for 15 minutes, then advance to 25% traffic for 20 minutes, before promoting to 100%.

## Automated Rollback Thresholds

Argo Rollouts triggers an automatic rollback if the service 5xx error rate exceeds 0.5% or if P99 request latency exceeds 450 milliseconds during any canary stage.
