---
doc_id: inc-2026-031-customs-tariff-sync
doc_family: inc-2026-031-customs-tariff-sync
title: Postmortem INC-2026-031: Customs Tariff Sync Regression
category: incident-postmortem
access_level: engineering
version: 1
updated_at: 2026-07-11
---

# Postmortem INC-2026-031: Customs Tariff Sync Regression

## Incident Summary

On July 9, 2026, Severity 2 incident INC-2026-031 delayed customs clearance for 312 cross-border US-Canada shipments.

## Root Cause and Remediation

The upstream tariff CSV importer cast Harmonized System (HS) tariff codes to integers, silently stripping leading zeros. Engineering updated the parser to preserve HS codes strictly as fixed-width strings and added golden-file regression tests.
