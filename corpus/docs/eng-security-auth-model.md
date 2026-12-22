---
doc_id: eng-security-auth-model
doc_family: eng-security-auth-model
title: Internal Service Authentication and API Key Security
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-10-01
---

# Internal Service Authentication and API Key Security

## Service-to-Service mTLS

Internal microservice calls require mutual TLS (mTLS) certificates issued by SPIFFE/SPIRE with a strict 12-hour certificate TTL.

## Customer API Key Storage

Shipper API keys use the prefix nw_live_, are stored exclusively as SHA-256 hashes at rest, and require mandatory 90-day key rotation for Enterprise accounts.
