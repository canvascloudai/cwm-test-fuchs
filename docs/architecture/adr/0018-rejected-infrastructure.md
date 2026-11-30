# ADR-0018: Rejected/deferred infrastructure — Kubernetes, Kafka/Redpanda, Neo4j, dedicated vector DB

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
The brief warns against unjustified infrastructure. Each candidate was evaluated against a concrete MVP need.

## Decision
| Technology | Decision | Rationale | Revisit trigger |
|---|---|---|---|
| Kubernetes | Not used | ECS Fargate covers web/api/workers/autoscaling without cluster ops | > 15 services or need for custom operators/GPU scheduling |
| Kafka / Redpanda | Not used | Domain events delivered via transactional job queue; no high-volume streaming consumers | Event volume > ~1k/s or many independent consumers/analytics streaming |
| Neo4j / graph DB | Not used | Relationships (org→client→campaign) are hierarchical; SQL handles them | Graph analytics on audiences/brand knowledge become a product feature |
| Dedicated vector DB | Not used | Retrieval needs (brand/knowledge snippets) are small per tenant; `pgvector` with RLS if needed | > 10M embeddings or latency needs beyond pgvector |
| Temporal | Deferred | See ADR-0005 | Workflow complexity |
| Service mesh | Not used | No microservices | Microservice extraction |
| Self-hosted Keycloak (prod) | Deferred | Ops burden; Q-01 | Customer requirement for self-hosted IdP |

## Consequences
* + Smaller ops surface, faster delivery.
* − Some future migrations if triggers are hit; ports/adapters limit the cost.
