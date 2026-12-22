---
doc_id: eng-architecture-overview
doc_family: eng-architecture-overview
title: Northwind Platform Architecture Overview
category: engineering-wiki
access_level: engineering
version: 1
updated_at: 2026-07-20
---

# Northwind Platform Architecture Overview

## Core Microservices

The Northwind logistics platform comprises four core backend services: dispatch-core written in Go using gRPC, route-optimizer written in Python, coldchain-ingest written in Rust as an MQTT broker for trailer IoT sensors, and billing-ledger backed by PostgreSQL 16 with read replicas.

## Cloud Topology

Production workloads run on AWS EKS in region us-east-2 with a warm disaster recovery cluster maintained in us-west-2.
