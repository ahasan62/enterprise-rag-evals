---
doc_id: inc-2026-044-scanner-oauth-expiry
doc_family: inc-2026-044-scanner-oauth-expiry
title: Postmortem INC-2026-044: Warehouse Scanner OAuth Lockout
category: incident-postmortem
access_level: engineering
version: 1
updated_at: 2026-10-08
---

# Postmortem INC-2026-044: Warehouse Scanner OAuth Lockout

## Incident Summary

On October 6, 2026, Severity 2 incident INC-2026-044 locked out handheld warehouse barcode scanners at the Dallas hub for 62 minutes.

## Root Cause and Remediation

An OAuth signing key rotation omitted the previous JWKS key ID during the token grace period, rejecting active scanner sessions. Engineering enforced a mandatory 48-hour dual-key JWKS overlap window and added a synthetic scanner login canary every 5 minutes.
