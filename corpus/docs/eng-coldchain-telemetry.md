---
doc_id: eng-coldchain-telemetry
doc_family: eng-coldchain-telemetry
title: Cold-Chain Telemetry Ingestion Architecture
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-09-25
---

# Cold-Chain Telemetry Ingestion Architecture

## Sensor Polling and Breach Rules

Refrigerated trailers publish temperature telemetry every 60 seconds over cellular MQTT to coldchain-ingest. A temperature excursion alert fires after 3 consecutive readings above 8.0 degrees Celsius or below 2.0 degrees Celsius.

## Disconnected Buffering

When cellular coverage drops in rural corridors, onboard trailer gateways buffer up to 72 hours of sensor readings locally in SQLite and replay chronologically upon reconnect.
