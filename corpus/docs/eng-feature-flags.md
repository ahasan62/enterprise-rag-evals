---
doc_id: eng-feature-flags
doc_family: eng-feature-flags
title: Feature Flag Lifecycle Standards
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-07-08
---

# Feature Flag Lifecycle Standards

## Flag Governance

Feature flags are configured in LaunchDarkly under project northwind-prod. Every temporary rollout flag must declare an owner and an expiration date within 60 days of creation.

## Cleanup Policy

Engineers must remove flag branching code within 14 days after a feature reaches 100% general availability.
