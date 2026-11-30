# ADR-0013: AWS EU region, ECS Fargate, managed data services

* **Status**: Proposed (Q-14)
* **Date**: 2026-11-30

## Context
EU-first customers (GDPR), small team, containers, long-running workers, managed Postgres/Redis/S3/KMS needed.

## Decision
AWS eu-central-1: ECS Fargate (web, api, worker pools, scheduler), RDS PostgreSQL Multi-AZ, ElastiCache (Redis/Valkey), S3, KMS, Secrets Manager, CloudFront + WAF; Terraform IaC; separate accounts per environment.

## Alternatives considered
* GCP (Cloud Run + worker pools, Cloud SQL, Memorystore, GCS, Vertex AI EU): equally viable; advantage for Gemini via Vertex in same cloud. Application is cloud-agnostic via ports (storage, KMS, secrets).
* Kubernetes (EKS/GKE): more flexible, more ops; rejected for MVP (ADR-0018).
* PaaS (Render, Fly.io, Railway): fastest start, weaker controls for egress, KMS, compliance.

## Consequences
* + Mature managed services, strong IAM/KMS.
* − Vendor-specific IaC; switching costs moderate.
