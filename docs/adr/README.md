# Architecture Decision Records (ADRs)

This directory records key architectural decisions, technical trade-offs, concrete system boundaries, and empirical benchmark spikes for the **Family Tree AI Application**.

> **Single-Source-of-Truth Boundary ([`AGENTS.md`](../../AGENTS.md) §4):** ADRs capture architectural decisions, technical trade-offs, hardware/model configs, and empirical spike benchmarks. Product scope lives in [`docs/PRD.md`](../PRD.md); per-change schemas, endpoint request/response examples, and test matrices live in `openspec/`.

## Lifecycle

| Status | Meaning |
|---|---|
| **Proposed** | Drafted for owner review and architectural sign-off; not yet frozen for implementation. |
| **Accepted** | Approved by the project owner; serves as the binding contract for OpenSpec specs and code. |
| **Superseded** | Replaced by a newer accepted ADR (linked explicitly). |

## Index

| ADR | Title | Milestone | Status |
|---|---|---|---|
| [`ADR-001`](ADR-001-domain-invariants-storage-and-api.md) | Universal DAG Schema, Graph Invariants, Local SQLite Snapshot Storage & API Security Boundary | M1 | Accepted |
| [`ADR-002`](ADR-002-deterministic-layout-engine.md) | Deterministic Layout Engine Selection *(spike verified across 8 topologies + 180-person benchmark)* | M1 | Accepted |
| [`ADR-003`](ADR-003-kinship-ollama-ingestion-and-evals.md) | Kinship Path Engine, Local Ollama Adapter, Two-Stage Ingestion & Deterministic Evals | M2 | Accepted |
