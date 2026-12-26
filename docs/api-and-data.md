# Database design and API contracts

[Return to README](../README.md) · Baseline: commit 58bb7c8

## Database Design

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

Sources: [document schema](../backend/src/documents/schemas/document.schema.ts), [conversation schema](../backend/src/conversations/schemas/conversation.schema.ts), [DAG](../ingestion-pipeline/dags/medical_document_ingestion.py).

---

## API Design and Contracts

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

[Detailed API contracts](api-and-data.md).

### Contract notes

The citation object carries sourceId, documentId, fileName, pageNumber, chunkIndex, section and excerpt. Source IDs refer to the 1-indexed selected prompt context, not global vector IDs. The reranker client sends each candidate's ID, text and metadata and joins the returned result by ID. The conversation write contains role, content, citations and timestamp; the separate GET returns the lean record.

Example status response shape on upload: documentId = DEMO-001, status = UPLOADED and dagRunId = manual__DEMO-001__ plus a millisecond timestamp. It does not promise successful indexing. GET endpoints currently return null for missing records rather than an explicit 404.

An API revision should provide stable reason codes, properly scoped identity, explicit response DTOs, request IDs, pagination and version-aware retrieval evidence for evaluation. These are proposals, not endpoints already implemented.
