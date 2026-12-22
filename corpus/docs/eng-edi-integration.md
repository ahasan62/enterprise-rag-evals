---
doc_id: eng-edi-integration
doc_family: eng-edi-integration
title: ANSI X12 EDI Partner Integration Guide
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-06-30
---

# ANSI X12 EDI Partner Integration Guide

## Supported EDI Transactions

Legacy freight shippers exchange ANSI X12 EDI 204 (motor carrier load tender) and EDI 214 (transportation carrier shipment status) files over SFTP, polled every 5 minutes.

## Error Handling

Malformed EDI segments fail schema validation and route automatically to the edi-dlq-prod dead-letter queue for operations replay.
