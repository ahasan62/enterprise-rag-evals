---
doc_id: sup-ticket-4910-portal-sso
doc_family: sup-ticket-4910-portal-sso
title: Escalation Ticket TKT-4910: Enterprise SAML SSO Failures
category: support-ticket
access_level: engineering
version: 1
updated_at: 2026-10-12
---

# Escalation Ticket TKT-4910: Enterprise SAML SSO Failures

## Diagnosis

Enterprise customer SAML 2.0 single sign-on login failures in Ticket TKT-4910 occur when the customer identity provider (IdP) clock skew exceeds 180 seconds or when the SAML NameID format is not configured as emailAddress.

## Resolution

Instruct customer IT admins to sync NTP clocks within 30 seconds and map the NameID attribute explicitly to urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress.
