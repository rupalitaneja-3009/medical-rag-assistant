# Security, failure handling and non-functional requirements

[Return to README](../README.md) · Baseline: commit 58bb7c8

## Security and Failure Handling

| Existing control | Limitation / proposed control |
|---|---|
| DTO validation and extension/size checks | Add non-empty and bounded fields, MIME/content inspection, streaming upload limits and malware scanning |
| Patient metadata filter | Enforce authenticated identity and patient-level authorization server-side; do not trust patientId supplied by client |
| SHA-256 duplicate detection | Scope duplicate checks to authorized tenants; enforce race-safe uniqueness or idempotency records |
| Context-only prompt and citation checks | Reject empty excerpts, validate claim support and treat source content as untrusted |
| Environment configuration | Use secret manager, IAM roles, scoped API keys, TLS and credential rotation |
| Shared artifacts and history | Encrypt, redact logs, define retention/deletion policies and audit access |

Current gaps include no application authentication/RBAC, unsanitized documentId in filesystem path construction, session-only conversation read, local default Airflow credentials, wildcard CORS fallback, exposed MongoDB/dev services and logging that may include query/document identifiers or error details. Do not ingest real patient information.

| Failure | Current behavior | Recommended behavior |
|---|---|---|
| Airflow trigger fails after upload | File and UPLOADED record can remain | Reconciliation and idempotent retries |
| Embedding call fails in DAG | Three total attempts per chunk; handled failure marks document FAILED | Bounded backoff with jitter; distinguish transient errors |
| Pinecone upsert or replacement deletion fails | Failed indexing / best-effort delete; possible partial vectors | Versioned namespace, manifest and repair job |
| Reranker unavailable | Log warning; use retrieval scores | Separate calibrated fallback threshold; record degradation |
| Bedrock/Pinecone query fails | Exception propagates | Timeout budgets, retry policy and typed upstream errors |
| Invalid JSON or citations | Return NO_ANSWER | Track reason code; validate structured schema |
| History persistence fails | Query may fail; one message may already be written | Atomic paired write or explicit best-effort policy |
| Report creation fails after indexing | DAG can fail while record remains INDEXED | Distinguish index availability from report completion |

No production security audit or compliance claim is made.

---

## Non-Functional Requirements

The following is a design specification, not measured service levels. Numerical targets are intentionally deferred until a baseline is collected.

| Quality attribute | Current mechanism | Proposed acceptance criterion |
|---|---|---|
| Performance | 20 initial candidates, topK limit, CPU reranker, response latency field | Record p50/p95 per stage under representative concurrency; set percentile budgets from baseline |
| Reliability | DAG status transitions, embedding retry, reranker fallback | Exercise provider failure and recovery; no silent data inconsistency |
| Availability | Single Compose host, shallow health endpoint | Dependency-aware readiness and documented recovery objective |
| Data integrity | SHA-256, deterministic vector IDs, schema indexes | Verify re-index consistency; duplicate and partial-write reconciliation |
| Security | DTO validation, metadata filter | Deny unauthorized document, vector and conversation access |
| Maintainability | Modular NestJS and separate Python services | Document stable contracts and enforce reproducible builds |
| Cost | LLM token usage and offline estimate | Track embedding, generation, vector storage and inference cost per workload |
| Observability | Logs, response latency and offline metrics | Correlation IDs, stage metrics, sanitized traces and actionable alerts |

Capacity, throughput, availability percentages and latency SLOs require measurement; they are not invented for portfolio presentation.

### Recovery and threat model

| Boundary | Threat / failure | Proposed mitigation |
|---|---|---|
| Upload | Traversal, malformed file, resource exhaustion | Validate canonical storage key, MIME/content and enforced streaming limits |
| Query | Cross-patient access or prompt injection | Derive patient access from authenticated principal; filter with server-side policy |
| External provider | Quota or timeout | Budgeted retries, bounded concurrency and dependency metrics |
| History | Session collision and partial write | Compound uniqueness, scoped retrieval and atomic append |
| Artifacts | Sensitive document or embedding leakage | Encrypted storage, least privilege, retention and deletion verification |

Recovery runbook proposal: identify document ID and DAG run; inspect sanitized logs and status; compare manifest/vector counts; repair partial artifacts in a versioned index; publish new version only after verification. Never use this local topology with real patient records.
