# Cleanup performed

Retained and consolidated: Airflow ingestion, SHA-256/idempotency, section-aware chunking, Titan embeddings, Pinecone filters, FastAPI cross-encoder, Claude grounding, citation validation, MongoDB status/history, evaluation dashboard.

Removed: `policy-service`, duplicated NestJS `chat-service`/`ingestion-service`/`rag-engine` applications, Redis without an active use case, Hello World boilerplate, nested `.git`, `node_modules`, `dist`, caches, `__MACOSX`, and real `.env` files.

Changed: one modular NestJS backend owns public APIs and RAG orchestration. Airflow owns ingestion. FastAPI owns only reranking. React owns the chat UI.
