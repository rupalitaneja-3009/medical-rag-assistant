# End-to-end workflows and sequence diagrams

[Return to README](../README.md) · Baseline: commit 58bb7c8

## End-to-End Workflows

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

An upstream provider exception is not equivalent to evidence-based abstention. Reranker failures specifically degrade to vector scores. [Detailed workflows](workflows.md).

---

## Sequence Diagrams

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

### Artifact and status hand-offs

| Task | Input | Output / side effect |
|---|---|---|
| validate_document | DAG run conf and shared file | Recalculate checksum; inspect previous record; EXTRACTING |
| extract_text | Document information | Page JSON in /shared/extracted; CHUNKING |
| chunk_text | Extracted pages | Section-aware chunks in /shared/chunks; EMBEDDING |
| generate_embeddings | Chunk artifact | /shared/embeddings JSON; 3 attempts per chunk |
| index_pinecone | Embedding artifact | Deterministic IDs; batches of 100; INDEXED |
| generate_ingestion_report | Indexing result | /shared/reports JSON and MongoDB report field |

DAG execution is unscheduled (manual trigger), catchup disabled and default task retries zero. Backend Airflow adapter submits a timestamped manual run ID with Basic authentication; retrying an upload is not guaranteed to be idempotent. The document ID is not a sanitized storage key. A failed report does not undo an indexed document.
