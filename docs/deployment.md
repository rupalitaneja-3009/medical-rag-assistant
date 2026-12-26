# Deployment topology, delivery pipeline and production roadmap

[Return to README](../README.md) · Baseline: commit 58bb7c8

## Deployment Architecture

### Local topology — implemented

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart TB
    U["Host browser / API client"]
    subgraph HOST["Docker Compose host — default network"]
      FE["frontend :5173"]
      BE["backend :3000"]
      RR["reranker-service :5001"]
      AW["airflow-webserver :8080"]
      AS["airflow-scheduler"]
      AI["airflow-init"]
      M[("mongodb :27017")]
      PG[("postgres :5432 internal")]
      EV["evaluation-dashboard :8501"]
      SH[("bind mount ./shared")]
      MV[("mongo_data volume")]
      PV[("postgres_data volume")]
      BE --> RR
      BE --> AW
      BE --> M
      AW --> PG
      AS --> PG
      AI --> PG
      AS --> M
      BE --> SH
      AW --> SH
      AS --> SH
      M --> MV
      PG --> PV
    end
    U --> FE
    U --> BE
    U --> EV
    FE -.->|"Browser calls localhost:3000"| BE
    BE --> BR["AWS Bedrock"]
    AS --> BR
    BE --> PC["Pinecone"]
    AS --> PC
```

| Host port | Service |
|---|---|
| 5173 | React/Vite |
| 3000 | NestJS / API and Swagger |
| 5001 | FastAPI reranker |
| 8080 | Airflow webserver |
| 8501 | Streamlit evaluation dashboard |
| 27017 | MongoDB (development exposure) |

Airflow uses LocalExecutor with PostgreSQL metadata. The init container runs DB migration and creates a default admin; its command ends with an error-suppressing fallback. Compose depends_on expresses startup order, not readiness. Backend and Airflow share ./shared; evaluation-dashboard mounts ./evaluation.

### Quick start

Prerequisites: Docker with Compose, authorized Bedrock model access, a compatible Pinecone index and synthetic fixture data. Before upload/query verification, resolve the embedding model and namespace mismatch in Section 14; this documentation-only change intentionally does not fix it.

```bash
cp .env.example .env
# Set authorized provider credentials and compatible index configuration locally.
docker compose config --quiet
docker compose up --build
curl http://localhost:3000/api/health
```

Open the frontend on localhost:5173, API docs on localhost:3000/docs, Airflow on localhost:8080 (unpause the DAG if necessary), and evaluation dashboard on localhost:8501. Observe logs with docker compose logs -f backend airflow-scheduler. Do not expose this configuration publicly or commit .env or medical artifacts. No runtime execution is claimed. [Deployment runbook](deployment.md).

---

## CI/CD Pipeline

**Proposed — not active.** No GitHub Actions workflow is present in the reviewed tree. A CI/CD design is documented without adding workflow or deployment code.

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart LR
    PR["Pull request"] --> CI["Build + static validation"]
    CI --> CFG["Compose and DAG validation"]
    CFG --> REV["Review / protected merge"]
    REV --> REL["Versioned container images"]
    REL --> STG["Staging deployment"]
    STG --> G{"Health and synthetic evaluation gate"}
    G -->|Pass + approval| PROD["Production deployment"]
    G -->|Fail| HOLD["Hold release"]
    PROD --> OBS["Monitor and rollback if needed"]
```

CI proposal: install backend dependencies from its lockfile, compile NestJS; establish a frontend lockfile and compile Vite; perform Python syntax and dependency checks, import DAG in a representative Airflow environment, validate Compose using dummy credentials, check Markdown links and diagrams. Future quality gates should include synthetic RAG regression once the evaluation contract is aligned.

CD proposal: pin image digests, scan images, publish to approved registry, deploy to a specified staging target, approve promotion and retain a rollback reference. Environment secrets must be supplied at runtime. Production infrastructure and release automation have not been provisioned.

---

## Scalability and Production Readiness

### Proposed target architecture — not deployed

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart TB
    C["Authenticated clients"] --> G["TLS gateway / authorization"]
    G --> A["Replicated stateless API"]
    A --> R["Scaled reranker pool"]
    A --> B["Bedrock"]
    A --> P[("Tenant-scoped vector index")]
    A --> M[("Managed MongoDB")]
    A --> O[("Object storage")]
    A --> Q["Durable ingestion queue / scheduler"]
    Q --> W["Isolated ingestion workers"]
    W --> O
    W --> B
    W --> P
    W --> M
    A -.-> T["Sanitized metrics / traces / alerts"]
    W -.-> T
```

| Bottleneck | Scaling response | Readiness dependency |
|---|---|---|
| Request latency from sequential provider calls | Stage timing, timeout budget, independently scale API and reranker | Measure per-stage latency and concurrency |
| CPU cross-encoder | Warm worker replicas, bounded queue and candidate limit | Load-test model memory and throughput |
| Shared local artifacts | Durable object storage with versioned keys | Access controls, retention and migration |
| DAG throughput | Concurrency controls and isolated workers | Durable state, quota-aware batching and backpressure |
| MongoDB history grows in embedded arrays | Bound messages or use paginated message collection | Migration and compound identity index |
| Pinecone/provider quotas | Batch ingestion; rate limits; versioned index strategy | Quotas and tenant isolation |
| Single-host failure | Managed persistence, backups, readiness probes and release rollback | Recovery drills and agreed RPO/RTO |

Production readiness requires consistent model configuration, validated API/evaluation contracts, authorization, secure storage, failure recovery, observability and measured SLOs. Avoid claiming horizontally scalable production operation simply because containers exist.

---

## Limitations and Future Roadmap

| Priority | Work item | Exit criterion |
|---|---|---|
| P0 | Align ingestion and query embedding model, dimensions, namespace and index | Synthetic upload returns intended nearest chunks |
| P0 | Implement authentication, patient authorization and safe file paths | Unauthorized access denied across upload, lookup, search and history |
| P0 | Align evaluator imports, endpoint and returned evidence contract | Reproducible evaluation report with valid expected IDs |
| P1 | Harden ingestion and replacement consistency | Re-run and partial-failure reconciliation demonstrated |
| P1 | Strengthen citation verification and abstention reasons | Non-empty evidence excerpts and claim-support checks with regression corpus |
| P1 | Add readiness, timeouts, structured sanitized observability and CI | Verified release checks and dependency failure handling |
| P2 | Object storage, managed services and independently scaled workers | Measured load and recovery with documented operational limits |
| P2 | Evaluate hybrid search, contextual history and caching | Demonstrated quality/latency/cost improvements against baseline |

OCR is a future integration task despite the helper's presence. Conversation persistence does not implement contextual multi-turn reasoning. There is no verified deployment, accuracy benchmark, production compliance status or formal license file in the reviewed tree. This project is intended for learning and portfolio demonstration.

**Documentation map:** [Architecture and decisions](architecture.md) · [Workflows and sequence diagrams](workflows.md) · [Data and API contracts](api-and-data.md) · [Security and reliability](security-and-reliability.md) · [RAG evaluation](rag-evaluation.md) · [Deployment and roadmap](deployment.md).

### Local operational checks

After configuring .env locally, inspect docker compose config --quiet and docker compose ps. Check backend /api/health, then Airflow DAG visibility, reranker availability and provider connectivity independently; the current health endpoint alone does not verify readiness. Use a synthetic document to observe status progression, then query its content only after the model and namespace incompatibilities are addressed. Inspect the evaluator after matching its imports and API contract.

Stopping containers with docker compose down does not normally remove named volumes; avoid -v unless deliberate data removal is intended. Host-mounted artifacts persist separately. Development credentials and exposed ports must never be carried into a public deployment.

Proposed release gates: synthetic smoke evaluation, authorization tests, dependency readiness, digest-pinned images, secrets injection and reviewed rollback criteria. These are not active CI/CD checks.
