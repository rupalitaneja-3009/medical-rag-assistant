# Medical RAG Assistant

A production-style Retrieval-Augmented Generation (RAG) system that enables users to query medical documents using natural language. The system processes uploaded documents, generates vector embeddings, retrieves the most relevant context, reranks search results, and produces grounded responses with verifiable citations using AWS Bedrock.

---

## Features

- Upload and process medical documents
- Automated ingestion using Apache Airflow
- OCR fallback for scanned PDFs
- Section-aware document chunking
- Amazon Titan embeddings
- Pinecone vector search
- Metadata-filtered retrieval
- Cross-encoder reranking
- Claude on AWS Bedrock for grounded answer generation
- Source citations with every response
- Conversation history storage
- Evaluation dashboard for retrieval quality

---

## Architecture

```text
                React Frontend
                      │
                      ▼
               NestJS Backend
          Upload API │ Query API
              │              │
              ▼              ▼
        Apache Airflow   Titan Embedding
              │              │
              ▼              ▼
     OCR → Chunking → Pinecone Search
                           │
                           ▼
                  FastAPI Reranker
                           │
                           ▼
                 Claude (AWS Bedrock)
                           │
                           ▼
               Answer + Citations
```

---

## Tech Stack

| Layer | Technology |
|--------|------------|
| Frontend | React + TypeScript |
| Backend | NestJS |
| Workflow | Apache Airflow |
| LLM | Claude (AWS Bedrock) |
| Embeddings | Amazon Titan |
| Vector Database | Pinecone |
| Database | MongoDB |
| Reranking | FastAPI + Cross Encoder |
| Evaluation | Streamlit |
| Deployment | Docker Compose |

---

## Project Structure

```text
medical-rag-assistant/
│
├── frontend/
├── backend/
├── ingestion-pipeline/
├── reranker-service/
├── evaluation/
├── shared/
├── docker-compose.yml
└── README.md
```

---

## Running the Project

### Backend

```bash
cd backend
npm install
npm run format
npm run lint
npm run build
npm run start:dev
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Docker

```bash
docker compose up --build
```

---

## Hallucination Prevention

- Metadata filtering
- Section-aware chunking
- Cross-encoder reranking
- Strict context-only prompting
- Citation validation
- Deterministic "Not Found" response

---

## Future Improvements

- Authentication & RBAC
- Hybrid Search (BM25 + Vector)
- S3 document storage
- CI/CD pipeline
- Kubernetes deployment
- Multi-document conversations

---

## License

This project is intended for learning, portfolio, and demonstration purposes.