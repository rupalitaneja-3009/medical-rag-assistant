# Architecture, HLD, LLD and design decisions

[Return to README](../README.md) · Baseline: commit 58bb7c8

## System Context

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart LR
    Reviewer["Document reviewer"] -->|"Question + patient identifier"| UI["React web client"]
    Operator["Ingestion operator"] -->|"Multipart upload / status"| API["NestJS API"]
    subgraph Platform["Medical RAG Assistant — application boundary"]
        UI -->|"HTTP / JSON"| API
        API -->|"DAG trigger"| AF["Airflow"]
        API -->|"Rerank request"| RR["FastAPI reranker"]
        EV["Offline evaluator"] -->|"Question set"| API
        EV --> DASH["Streamlit dashboard"]
        API --> DB[("MongoDB")]
        AF --> DB
        AF --> FS[("Shared filesystem")]
        API --> FS
        AF --> PG[("Airflow PostgreSQL")]
    end
    API -->|"Embedding + generation"| BR["AWS Bedrock"]
    AF -->|"Embedding"| BR
    API -->|"Filtered retrieval"| PC[("Pinecone")]
    AF -->|"Vector upsert"| PC
```

Reviewers and operators are conceptual roles, not authenticated application roles. Bedrock and Pinecone are external managed-service dependencies; MongoDB and PostgreSQL run in the Compose environment. Document content leaves the application boundary when sent to the embedding or generation provider and vector store. Review provider data-handling terms before using anything sensitive.

[Detailed architecture](architecture.md)

---

## High-Level Design (HLD)

The architecture uses a modular NestJS application as its request boundary, a separately executed Airflow data plane and an independently deployed inference service. It is a modular application with supporting services, not a claim of a fully distributed microservices architecture.

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart TB
    subgraph Presentation["Presentation and clients"]
      WEB["React / Vite"] 
      CLIENT["API client"]
    end
    subgraph App["Application boundary — NestJS"]
      R["RAG controller and orchestration"]
      D["Documents controller and service"]
      C["Conversations service"]
      H["Health endpoint"]
    end
    WEB -->|"POST /api/rag/query"| R
    CLIENT -->|"POST upload / GET status"| D
    CLIENT -->|"GET history"| C
    CLIENT -->|"GET health"| H
    subgraph Online["Synchronous inference path"]
      EMB["Query embedding"]
      RET["Filtered vector retrieval"]
      RER["Cross-encoder reranking"]
      GEN["Grounded generation"]
      VAL["Citation validation / abstention"]
      EMB --> RET --> RER --> GEN --> VAL
    end
    R --> EMB
    VAL --> C
    subgraph Offline["Asynchronous ingestion — Airflow"]
      V["Validate"] --> E["Extract"] --> CH["Chunk"] --> EN["Embed"] --> IX["Index"] --> RP["Report"]
    end
    D -->|"DAG run REST API"| V
    D --> FS[("Shared artifacts")]
    E --> FS
    CH --> FS
    EN --> FS
    RP --> FS
    D --> M[("MongoDB")]
    C --> M
    V --> M
    RP --> M
    EMB --> B["AWS Bedrock"]
    GEN --> B
    EN --> B
    RET --> P[("Pinecone")]
    IX --> P
    RER --> F["FastAPI inference"]
```

| Boundary | Responsibility | Failure/consistency characteristic |
|---|---|---|
| HTTP API | Validate DTOs; coordinate use cases | Request completes after query inference or DAG submission |
| Ingestion | Prepare and index documents | Asynchronous, intermediate state persisted in MongoDB |
| Retrieval and generation | Select evidence and compose structured answers | Sequential dependency calls dominate latency |
| Storage | Metadata/history, vectors and artifacts | Cross-store updates are not transactional |
| Evaluation | Batch assessment separate from user request path | Results are offline artifacts, not live telemetry |

The ingestion/query integration must align model, dimensions, index and namespace before an end-to-end retrieval demo can be considered reliable. See Section 14 for the actual mismatch.

---

## Low-Level Design (LLD)

The class diagram describes actual constructor dependencies and public operations. Helpers remain functions; there is no invented repository interface or domain event bus.

```mermaid
%%{init: {"theme":"neutral"}}%%
classDiagram
    class RagController
    class RagService {
      +query(dto)
      -finish(dto, answer, citations, retrievedChunks, rerankedChunks, started, usage)
    }
    class BedrockService {
      +embed(text)
      +generate(prompt)
    }
    class PineconeService {
      +search(vector, patientId, documentType, specialty, topK)
    }
    class RerankerClient {
      +rerank(query, chunks)
    }
    class ConversationsService {
      +add(sessionId, userId, patientId, role, content, citations)
      +get(sessionId)
    }
    class DocumentsController
    class DocumentsService {
      +upload(file, dto)
      +findOne(documentId)
    }
    class AirflowService {
      +trigger(conf)
    }
    RagController --> RagService
    RagService --> BedrockService
    RagService --> PineconeService
    RagService --> RerankerClient
    RagService --> ConversationsService
    DocumentsController --> DocumentsService
    DocumentsService --> AirflowService
    DocumentsService --> MedicalDocumentModel
    DocumentsService --> ConfigService
    ConversationsService --> ConversationModel
    ConversationsController --> ConversationsService
```

| Operation | Responsibility | Returned result / boundary |
|---|---|---|
| RagService.query | Embed, retrieve, rerank, select, generate, validate | Answer, citations, heuristic confidence, counts, latency, usage |
| RagService.finish | Optionally persist two messages and format response | History write is synchronous; two writes are not atomic |
| DocumentsService.upload | Check file, hash, persist artifact and metadata, trigger DAG | Document identifier, UPLOADED status and DAG run identifier |
| PineconeService.search | Apply mandatory patient filter, optional type/specialty filters | Matching vector metadata and scores |
| RerankerClient.rerank | Adapt Pinecone matches to FastAPI documents and map results back | Candidates with rerankScore |
| BedrockService.embed / generate | Encapsulate provider invocation | Vector or structured text plus token usage |

Source: [RAG service](../backend/src/rag/rag.service.ts), [document service](../backend/src/documents/documents.service.ts), [Bedrock adapter](../backend/src/bedrock/bedrock.service.ts).

---

## Component Architecture

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart LR
    subgraph Frontend["React — App.tsx"]
      FORM["Patient ID + question"]
      STATE["Local component state"]
      RESULT["Answer + file/page/excerpt"]
      FORM --> STATE --> RESULT
    end
    subgraph Nest["NestJS — AppModule"]
      RAG["RagModule"]
      DOC["DocumentsModule"]
      CON["ConversationsModule"]
      HE["HealthModule"]
      BED["BedrockModule"]
      VS["VectorStoreModule"]
      RE["RerankerModule"]
      AF["AirflowModule"]
      RAG --> BED
      RAG --> VS
      RAG --> RE
      RAG --> CON
      DOC --> AF
    end
    STATE -->|"Fetch JSON"| RAG
    BED --> AWS["Bedrock runtime"]
    VS --> PC["Pinecone"]
    RE --> PY["FastAPI cross-encoder"]
    AF --> DAG["Airflow ingestion DAG"]
    CON --> M[("MongoDB")]
    DOC --> M
```

| Component | Ownership |
|---|---|
| Frontend | React useState for question, patient ID, answer and citations; fetch-based API integration with demo session/user IDs |
| NestJS | Global configuration, validation, HTTP routing and use-case orchestration |
| Airflow DAG | Validation, extraction, chunking, embedding, indexing and report creation |
| Reranker | Python FastAPI endpoint, in-process CPU cross-encoder loaded at startup |
| Evaluation | Dataset runner, metric implementations and independent Streamlit dashboard |

Repository layout: [frontend](../frontend), [backend](../backend), [ingestion-pipeline](../ingestion-pipeline), [reranker-service](../reranker-service), [evaluation](../evaluation), [shared](../shared). Modules establish code boundaries; only Compose services establish process boundaries.

---

## Architectural Design Decisions

These decisions are retrospective interpretations of the implementation, not claims of historical design records.

| Decision | Rationale | Trade-off / alternative |
|---|---|---|
| Separate ingestion from request path | Expensive extraction and embedding do not occupy the query lifecycle | More operational infrastructure; simpler inline processing may suffice for tiny workloads |
| Modular NestJS with constructor injection | Isolate orchestration from vendor integrations | Concrete adapters remain coupled to vendor contracts; ports/interfaces would further improve replaceability |
| MongoDB for document and conversation metadata | Flexible document records and embedded messages | Unbounded message arrays and missing compound uniqueness require mitigation |
| Dedicated vector store | Metadata-filtered similarity retrieval | Additional network dependency and cross-store consistency challenges; evaluate a unified database when workload justifies it |
| Cross-encoder after dense retrieval | More expensive pair scoring applied only to candidate set | CPU inference latency; measure quality gains against dense-only baseline |
| Explicit abstention | Prefer an unavailable answer over unsupported output | Thresholds may reject valid evidence and require offline calibration |
| Local shared volume | Simple cross-process artifact exchange in development | Single-host coupling; object storage would decouple workers |

Proposed ADRs should capture context, alternatives, decision, consequences and reversal criteria. See [decision records and architecture](architecture.md).

---

## Dependency Injection

NestJS composes providers at module initialization. RagModule imports BedrockModule, VectorStoreModule, RerankerModule and ConversationsModule; those modules export the concrete providers consumed by RagService. DocumentsModule imports AirflowModule and a Mongoose model definition.

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart TB
    A["AppModule"] --> R["RagModule"]
    A --> D["DocumentsModule"]
    A --> C["ConversationsModule"]
    A --> H["HealthModule"]
    A --> CF["Global ConfigModule"]
    A --> MG["MongooseModule.forRoot"]
    R --> RC["RagController"]
    RC --> RS["RagService"]
    RS --> BS["BedrockService"]
    RS --> PS["PineconeService"]
    RS --> RR["RerankerClient"]
    RS --> CS["ConversationsService"]
    D --> DC["DocumentsController"]
    DC --> DS["DocumentsService"]
    DS --> AS["AirflowService"]
    DS --> CFG["ConfigService"]
    DS --> DM["MedicalDocument model token"]
    CS --> CM["Conversation model token"]
```

| Injection point | Resolution |
|---|---|
| RagService | Four constructor-injected service classes |
| DocumentsService | MedicalDocument via InjectModel, ConfigService and AirflowService |
| ConversationsService | Conversation model via InjectModel |
| Controllers | Corresponding service class |
| Provider scope | Default singleton; no explicit request/transient scopes |

Injection makes dependencies explicit and replacement easier in isolated tests, but interfaces, custom tokens and repository abstractions are not implemented. Source: [AppModule](../backend/src/app.module.ts), [RagModule](../backend/src/rag/rag.module.ts), [DocumentsModule](../backend/src/documents/documents.module.ts).

### Design constraints and decision records

| ADR | Decision | Reconsider when |
|---|---|---|
| ADR-01 | Separate online inference from ingestion | Workflow infrastructure becomes disproportionate to document volume |
| ADR-02 | Concrete provider adapters behind NestJS module boundaries | A second provider or testability requirement makes interface tokens valuable |
| ADR-03 | Use vector store plus application metadata database | Data governance or consistency requirements favor unified storage |
| ADR-04 | Cross-encoder reranking and abstention | An evaluation shows quality gain is insufficient relative to overhead |

Request boundaries are synchronous; ingestion is a separately scheduled DAG. Failure in MongoDB, Bedrock or Pinecone can prevent a request from completing. The evaluation service does not participate in the interactive path. Shared storage creates single-host affinity. These are design implications inferred from the reviewed source, not historical decision logs.
