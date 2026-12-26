# Medical RAG Assistant

**Document-grounded retrieval and answer generation | Engineering architecture and implementation case study**

A modular retrieval-augmented generation system for querying medical documents, with a dedicated ingestion pipeline, metadata-filtered vector search, cross-encoder scoring and evidence-linked generation.

> Implementation status is documented explicitly. **Implemented** denotes code present; **Partial** denotes an integration or capability gap; **Proposed** denotes future engineering work. Use synthetic data only. This repository is not a clinically validated or production-certified application.

## Contents

| Foundation | Workflows and contracts | Operations and quality |
|---|---|---|
| [1. Project Overview](#1-project-overview) | [8. Technology Stack](#8-technology-stack) | [15. RAG Evaluation Framework](#15-rag-evaluation-framework) |
| [2. Key Capabilities](#2-key-capabilities) | [9. End-to-End Workflows](#9-end-to-end-workflows) | [16. Security and Failure Handling](#16-security-and-failure-handling) |
| [3. System Context](#3-system-context) | [10. Sequence Diagrams](#10-sequence-diagrams) | [17. Non-Functional Requirements](#17-non-functional-requirements) |
| [4. High-Level Design (HLD)](#4-high-level-design-hld) | [11. Database Design](#11-database-design) | [18. Deployment Architecture](#18-deployment-architecture) |
| [5. Low-Level Design (LLD)](#5-low-level-design-lld) | [12. API Design and Contracts](#12-api-design-and-contracts) | [19. CI/CD Pipeline](#19-cicd-pipeline) |
| [6. Component Architecture](#6-component-architecture) | [13. Dependency Injection](#13-dependency-injection) | [20. Scalability and Production Readiness](#20-scalability-and-production-readiness) |
| [7. Architectural Design Decisions](#7-architectural-design-decisions) | [14. RAG Architecture and Strategy](#14-rag-architecture-and-strategy) | [21. Limitations and Future Roadmap](#21-limitations-and-future-roadmap) |

## 1. Project Overview

A Retrieval-Augmented Generation (RAG) platform for intelligent information retrieval across patient-specific medical records.

The platform is designed to process medical documents through an asynchronous ingestion pipeline, generate semantic embeddings, and index contextual information for metadata-filtered retrieval.

At query time, the NestJS backend orchestrates vector similarity search, cross-encoder reranking, context selection, and LLM-based response generation. Generated responses are validated against the retrieved source documents, retaining document-level and page-level citations.

The architecture separates document ingestion from real-time inference, allowing both workloads to be managed and optimized independently.

| Problem | Architectural response |
|---|---|
| Relevant clinical information is dispersed across documents | Page-aware extraction and semantic indexing |
| Keyword matching misses contextual relevance | Dense retrieval followed by cross-encoder reranking |
| Generated answers can be unsupported | Context-only generation, citation validation and abstention |
| Document preparation is computationally expensive | Independently scheduled ingestion through Apache Airflow |

**Scope:** engineering demonstration using synthetic or de-identified data only. Not a clinical decision-support product, diagnostic tool, or compliance-certified system. Source citations are evidence pointers, not clinical verification.

**Implementation baseline:** commit [58bb7c8](https://github.com/rupalitaneja-3009/medical-rag-assistant/commit/58bb7c8f2565d8478eb33dfc5e93badd907554d4). The current code is reviewed statically; no live provider calls, measured performance or production deployment are asserted.

---

## 2. Key Capabilities

| Capability | Status | Implementation boundary |
|---|---|---|
| Document ingestion | Implemented | Multipart API for PDF, TXT and CSV; 10 MiB limit and SHA-256 duplicate check |
| Asynchronous processing | Implemented | On-demand Airflow DAG following upload |
| Section-aware chunking | Implemented | Page-level medical heading detection, 500 words and 50-word overlap by default |
| Vector indexing and retrieval | Partial | Both paths exist; embedding model and namespace currently diverge |
| Cross-encoder reranking | Implemented | FastAPI CPU inference with vector-score fallback |
| Grounded answer and citations | Implemented | Context-only JSON response; excerpt and metadata validation |
| Conversation history | Implemented | MongoDB persistence, not history-conditioned prompting |
| Evaluation | Partial | Offline evaluator and Streamlit dashboard; current runner/API contract mismatch |
| OCR | Partial | Helper exists but is not invoked by the DAG |
| Authentication and patient authorization | Proposed | Patient filtering is not authorization |

The React interface supports asking questions and inspecting citations. Upload and conversation lookup are API capabilities, not corresponding frontend screens.

---

## 3. System Context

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

[Detailed architecture](docs/architecture.md)

---

## 4. High-Level Design (HLD)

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

## 5. Low-Level Design (LLD)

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

Source: [RAG service](backend/src/rag/rag.service.ts), [document service](backend/src/documents/documents.service.ts), [Bedrock adapter](backend/src/bedrock/bedrock.service.ts).

---

## 6. Component Architecture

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

Repository layout: [frontend](frontend), [backend](backend), [ingestion-pipeline](ingestion-pipeline), [reranker-service](reranker-service), [evaluation](evaluation), [shared](shared). Modules establish code boundaries; only Compose services establish process boundaries.

---

## 7. Architectural Design Decisions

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

Proposed ADRs should capture context, alternatives, decision, consequences and reversal criteria. See [decision records and architecture](docs/architecture.md).

---

## 8. Technology Stack

| Layer | Technology | Role |
|---|---|---|
| Presentation | React, TypeScript, Vite | Query interface and answer/citation rendering |
| Application | NestJS, TypeScript, Mongoose | REST endpoints, DI, persistence and orchestration |
| Workflow | Airflow / Python | On-demand ingestion DAG using LocalExecutor |
| Extraction | pypdf; plain-text readers | PDF page extraction, TXT/CSV content |
| Embeddings | Amazon Titan via Bedrock | Dense representations; current v1/v2 divergence |
| Generation | Claude 3 Haiku default via Bedrock | Source-constrained JSON answers |
| Semantic index | Pinecone | Similarity retrieval and metadata |
| Reranking | FastAPI, sentence-transformers | ms-marco-MiniLM-L-6-v2 cross-encoder |
| Application data | MongoDB 7 | Document state and conversation records |
| Workflow metadata | PostgreSQL 15 | Airflow metadata only |
| Evaluation | Python, Streamlit | Offline metrics and report visualization |
| Local packaging | Docker Compose | Multi-container development topology |

Model identifiers are source defaults, not a guarantee of current provider availability. See [.env.example](.env.example) and [Compose](docker-compose.yml).

---

## 9. End-to-End Workflows

### Document ingestion

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart LR
    A["Upload + checksum"] --> B["Store file + UPLOADED"]
    B --> C["Trigger DAG"]
    C --> D["Validate / EXTRACTING"]
    D --> E["Extract / CHUNKING"]
    E --> F["Chunk / EMBEDDING"]
    F --> G["Embed"]
    G --> H["Upsert / INDEXED"]
    H --> I["Ingestion report"]
    D -.-> X["FAILED where handled"]
    E -.-> X
    F -.-> X
    G -.-> X
    H -.-> X
```

The synchronous upload path returns after DAG submission, not after indexing. PDF extraction uses page text; TXT and CSV are treated as page one. Chunking groups medical sections and defaults to 500 **words** with 50-word overlap. Intermediate JSON artifacts live under shared extracted, chunks, embeddings and reports directories. The DAG includes explicit status updates and error handling; a report failure can leave the document marked INDEXED. OCR is not wired into this DAG.

### Question answering

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart TD
    Q["Question + patient filter"] --> E["Embed query"]
    E --> P["Retrieve up to 20 candidates"]
    P --> D{"Any candidate meets vector threshold?"}
    D -->|No| N["Abstain"]
    D -->|Yes| R["Cross-encoder rerank"]
    R --> S{"Selected candidates after threshold?"}
    S -->|No| N
    S -->|Yes| G["Generate source-only JSON"]
    G --> V{"Parse and validate all citations"}
    V -->|Invalid or unsupported| N
    V -->|Valid| A["Answer + citations"]
    N --> F["Optional history write + metrics"]
    A --> F
```

An upstream provider exception is not equivalent to evidence-based abstention. Reranker failures specifically degrade to vector scores. [Detailed workflows](docs/workflows.md).

---

## 10. Sequence Diagrams

### Sequence A — document upload and asynchronous indexing

```mermaid
%%{init: {"theme":"neutral"}}%%
sequenceDiagram
    actor Client
    participant API as NestJS Documents
    participant DB as MongoDB
    participant FS as Shared storage
    participant AF as Airflow API / scheduler
    participant BR as Bedrock
    participant PC as Pinecone
    Client->>API: POST /api/documents/upload (multipart)
    API->>API: Validate extension, size and SHA-256
    API->>DB: Find duplicate checksum
    alt Duplicate under different document ID
        API-->>Client: 409 Conflict
    else Accepted
        API->>FS: Write source file
        API->>DB: Upsert UPLOADED metadata
        API->>AF: POST DAG run with conf
        AF-->>API: DAG run ID
        API-->>Client: documentId, status, dagRunId
        Note over AF,PC: Asynchronous work after submission
        AF->>DB: Set EXTRACTING
        AF->>FS: Extract pages, chunk and persist artifacts
        AF->>DB: Set CHUNKING / EMBEDDING
        loop Each chunk
            AF->>BR: Embed text (Titan v1 in current DAG)
            BR-->>AF: Embedding
        end
        AF->>PC: Upsert batches of vectors
        AF->>DB: Set INDEXED
        AF->>FS: Write report
        AF->>DB: Store report
        Client->>API: GET /api/documents/:documentId
        API->>DB: Find document
        DB-->>API: Metadata or null
        API-->>Client: Latest document record
    end
```

### Sequence B — evidence retrieval, reranking and answer validation

```mermaid
%%{init: {"theme":"neutral"}}%%
sequenceDiagram
    actor Reviewer
    participant UI as React
    participant RAG as NestJS RagService
    participant BR as Bedrock
    participant PC as Pinecone
    participant RR as FastAPI reranker
    participant DB as MongoDB
    Reviewer->>UI: Enter patient ID and question
    UI->>RAG: POST /api/rag/query
    RAG->>BR: Embed question
    BR-->>RAG: Query vector
    RAG->>PC: topK=20 + patient/type/specialty filters
    PC-->>RAG: Vector matches
    alt No matches or max score below threshold
        RAG->>RAG: Set NO_ANSWER
    else Candidate evidence
        RAG->>RR: POST /rerank
        alt Reranker available
            RR-->>RAG: Ranked scores
        else Reranker failure
            RAG->>RAG: Use vector scores
        end
        RAG->>RAG: Filter score and select topK
        alt Selected evidence exists
            RAG->>BR: Generate context-only JSON
            BR-->>RAG: Answer, citations, usage
            RAG->>RAG: Parse JSON and validate citations
        else No selected evidence
            RAG->>RAG: Set NO_ANSWER
        end
    end
    opt Both sessionId and userId provided
        RAG->>DB: Append user message
        RAG->>DB: Append assistant message and citations
    end
    RAG-->>UI: Answer, citations, counts, latency, usage
    UI-->>Reviewer: Render answer and source excerpts
```

Sequence diagrams show the intended successful interaction of implemented components; model/namespace mismatch and network errors remain separate operational concerns.

---

## 11. Database Design

MongoDB stores operational metadata and history; Pinecone stores searchable chunk vectors. PostgreSQL is exclusively the Airflow metadata database. The data model below uses logical relationships, not foreign-key constraints.

```mermaid
%%{init: {"theme":"neutral"}}%%
erDiagram
    DOCUMENT {
      string documentId UK
      string patientId
      string fileName
      string documentType
      string specialty
      string filePath
      string checksum
      string status
      number fileSize
      object report
    }
    VECTOR_CHUNK {
      string vectorId PK
      string documentId
      string patientId
      number pageNumber
      number chunkIndex
      string section
      string text
      string checksum
    }
    CONVERSATION {
      string sessionId
      string userId
      string patientId
    }
    CHAT_MESSAGE {
      string role
      string content
      array citations
      datetime timestamp
    }
    DOCUMENT ||--o{ VECTOR_CHUNK : "logical documentId"
    CONVERSATION ||--o{ CHAT_MESSAGE : embeds
```

| Storage | Identity / indexes | Consistency notes |
|---|---|---|
| MongoDB documents | Unique documentId; patientId and status indexes | SHA-256 lookup is not a unique constraint; status is a string |
| MongoDB conversations | Individual sessionId, userId and patientId indexes | Upsert keyed by all three; read keyed only by sessionId; no compound uniqueness |
| Pinecone chunks | Deterministic documentId:page:chunk identifier | Metadata includes filename, document type, specialty, text, checksum and section |
| Shared filesystem | Source and derived files grouped by document ID | No transactional coupling with MongoDB or Pinecone |
| PostgreSQL | Airflow-managed task/DAG metadata | Not used by application domain models |

Document lifecycle: UPLOADED → EXTRACTING → CHUNKING → EMBEDDING → INDEXED; handled exceptions can set FAILED. There is no atomic transaction across these stages. Re-ingestion attempts to delete old vectors before upsert, but deletion is best effort; versioned indexing and reconciliation are recommended.

Sources: [document schema](backend/src/documents/schemas/document.schema.ts), [conversation schema](backend/src/conversations/schemas/conversation.schema.ts), [DAG](ingestion-pipeline/dags/medical_document_ingestion.py).

---

## 12. API Design and Contracts

Base URL in local Compose: http://localhost:3000/api. Swagger UI is configured at http://localhost:3000/docs. The bootstrap applies a global validation pipe with whitelisting and transformation. Routes currently have no application-level authentication guard.

| Method and path | Request | Response |
|---|---|---|
| POST /api/documents/upload | multipart: file, documentId, patientId, documentType, specialty | documentId, status, dagRunId |
| GET /api/documents/:documentId | Path identifier | Document metadata or null |
| POST /api/rag/query | JSON question, patientId; optional documentType, specialty, sessionId, userId, topK | Answer with citations, confidence, counts, latency and token usage |
| GET /api/conversations/:sessionId | Path identifier | Conversation record or null |
| GET /api/health | None | status: ok; service: medical-rag-backend |
| POST /rerank (port 5001) | query, documents with id/text/metadata | results sorted by rerankScore |

Upload example (synthetic fixture; create the file locally):
```bash
curl -X POST http://localhost:3000/api/documents/upload \
  -F "file=@synthetic-note.txt" \
  -F "documentId=DEMO-001" \
  -F "patientId=P001" \
  -F "documentType=note" \
  -F "specialty=general"
```

Query example:
```json
{
  "question": "What follow-up interval is recorded in the note?",
  "patientId": "P001",
  "documentType": "note",
  "specialty": "general",
  "sessionId": "demo",
  "userId": "demo-user",
  "topK": 5
}
```

Illustrative abstention response (not a captured run; zero counts assume no retrieval results; latency is an illustrative value):
```json
{
  "answer": "I could not find this information in the available documents.",
  "citations": [],
  "confidence": "low",
  "retrievedChunks": 0,
  "rerankedChunks": 0,
  "latencyMs": 123,
  "usage": { "inputTokens": 0, "outputTokens": 0 }
}
```

topK accepts integers 1–10 (default 5). Required DTO strings are type-checked rather than validated as non-empty. File validation rejects missing files, unsupported extensions and files over 10 MiB (400); duplicate content under another document ID returns 409. Unhandled provider errors follow framework exception handling rather than a standardized domain error envelope. Counts are integer quantities, not arrays of returned chunks.

[Detailed API contracts](docs/api-and-data.md).

---

## 13. Dependency Injection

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

Injection makes dependencies explicit and replacement easier in isolated tests, but interfaces, custom tokens and repository abstractions are not implemented. Source: [AppModule](backend/src/app.module.ts), [RagModule](backend/src/rag/rag.module.ts), [DocumentsModule](backend/src/documents/documents.module.ts).

---

## 14. RAG Architecture and Strategy

### Retrieval and evidence selection

| Stage | Current implementation |
|---|---|
| Embedding | Backend defaults to Titan Text Embeddings v2, 1024 dimensions, normalized |
| Candidate retrieval | Up to 20 dense matches; patientId equality; optional documentType and specialty |
| Initial relevance gate | Abstain if no match or maximum vector score below MIN_VECTOR_SCORE (0.1 default) |
| Reranking | Cross-encoder scores query/text pairs; results sorted descending |
| Context selection | Reject scores below MIN_RERANK_SCORE (-5 default), take topK (5 default) |
| Generation | Claude Haiku default; temperature 0, maximum 1,000 output tokens |
| Prompt | Numbered source tags, context-only instruction, raw JSON answer and citations |
| Validation | Every citation must map to a source and match document ID, file, page, chunk and normalized excerpt |
| Response | Abstain if evidence is unavailable, JSON malformed or citation validation fails |

**Critical integration discrepancy:** the ingestion DAG invokes hardcoded amazon.titan-embed-text-v1 while the query service defaults to v2 (1024 dimensions). It upserts without a namespace while the backend searches the configured namespace (default medical). The fallback index names also differ. Configure and align both code paths, re-index existing vectors, and validate retrieval before claiming a functioning end-to-end demo. Merely setting the environment variables does not fix hardcoded behavior.

The prompt discourages source-borne instructions; this is not comprehensive prompt-injection protection. Citation validation is syntactic: empty excerpts can pass the substring check, section is not independently matched, and claim-level entailment is not performed. Confidence is a high/low heuristic, not a calibrated probability. Stored conversations are not included in the prompt.

Sources: [Bedrock adapter](backend/src/bedrock/bedrock.service.ts), [Pinecone adapter](backend/src/vector-store/pinecone.service.ts), [prompt](backend/src/rag/prompts/grounded.prompt.ts), [validator](backend/src/rag/validators/citation.validator.ts).

---

## 15. RAG Evaluation Framework

Evaluation is an independent engineering feedback loop, not a claim of clinical accuracy or measured production performance.

```mermaid
%%{init: {"theme":"neutral"}}%%
flowchart LR
    D["Golden dataset: expected answers / chunks"] --> R["Offline evaluation runner"]
    R -->|"POST query"| API["RAG API"]
    API -->|"Answer, citations, usage, latency"| R
    R --> M["Retrieval + generation metrics"]
    M --> O["JSON summary / per-query results / CSV"]
    O --> S["Streamlit dashboard"]
```

| Metric | Purpose |
|---|---|
| Hit rate@5 | Fraction of queries with at least one expected chunk among top 5 (special case for empty expected set) |
| Recall@5 | Coverage of expected chunk IDs in the top 5 |
| Precision@5 | Relevance of top-5 candidates |
| MRR | Reciprocal rank of first relevant result |
| Semantic similarity | Expected vs generated answer similarity (embedding or lexical fallback) |
| Citation correctness | Checks citation source position and metadata against retrieved chunks |
| Groundedness | Excerpt-based proxy, not factual entailment |
| No-answer accuracy | Agreement with expected answerability |
| Latency and estimated cost | p50/p95 timing; token-based generation-cost estimate |

**Current blockers:** the runner imports functions from metrics, but the available implementation is metrics/legacy_metrics.py with no package export. The runner expects response.chunks containing IDs and text, whereas the backend returns counts only. Its default URL is localhost:3004, not the NestJS /api endpoint. Compose provides the correct internal base URL to the dashboard container. Resolve the import and response contract, align dataset IDs with indexed fixtures, and set RAG_ENGINE_URL=http://localhost:3000/api for a host run. Do not interpret empty or misleading retrieval metrics as model performance.

The cost estimator uses hardcoded rates; it is not a complete provider bill. No verified benchmark outputs are committed. [Dataset](evaluation/datasets/evaluation_set.json), [runner](evaluation/run_evaluation.py), [metric implementation](evaluation/metrics/legacy_metrics.py), [dashboard](evaluation/dashboard.py).

---

## 16. Security and Failure Handling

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

## 17. Non-Functional Requirements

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

---

## 18. Deployment Architecture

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

Open the frontend on localhost:5173, API docs on localhost:3000/docs, Airflow on localhost:8080 (unpause the DAG if necessary), and evaluation dashboard on localhost:8501. Observe logs with docker compose logs -f backend airflow-scheduler. Do not expose this configuration publicly or commit .env or medical artifacts. No runtime execution is claimed. [Deployment runbook](docs/deployment.md).

---

## 19. CI/CD Pipeline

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

## 20. Scalability and Production Readiness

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

## 21. Limitations and Future Roadmap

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

**Documentation map:** [Architecture and decisions](docs/architecture.md) · [Workflows and sequence diagrams](docs/workflows.md) · [Data and API contracts](docs/api-and-data.md) · [Security and reliability](docs/security-and-reliability.md) · [RAG evaluation](docs/rag-evaluation.md) · [Deployment and roadmap](docs/deployment.md).
