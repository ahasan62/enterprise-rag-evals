---
doc_id: pub-shipper-api-quickstart
doc_family: pub-shipper-api-quickstart
title: Shipper REST API Quickstart
category: public
access_level: public
version: 1
updated_at: 2026-09-01
---

# Shipper REST API Quickstart

## Base URL and Authentication

The Northwind Shipper API v2 is served at https://api.northwind-logistics.example/v2. Authenticate every request using an HTTP Bearer token in the Authorization header: Authorization: Bearer <token>.

## Webhook Events

Shippers can subscribe to four real-time webhook event types: shipment.created, shipment.in_transit, shipment.delivered, and coldchain.alert.
