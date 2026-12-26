# RAG architecture and evaluation methodology

[Return to README](../README.md) · Baseline: commit 58bb7c8

## RAG Architecture and Strategy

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

Sources: [Bedrock adapter](../backend/src/bedrock/bedrock.service.ts), [Pinecone adapter](../backend/src/vector-store/pinecone.service.ts), [prompt](../backend/src/rag/prompts/grounded.prompt.ts), [validator](../backend/src/rag/validators/citation.validator.ts).

---

## RAG Evaluation Framework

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

The cost estimator uses hardcoded rates; it is not a complete provider bill. No verified benchmark outputs are committed. [Dataset](../evaluation/datasets/evaluation_set.json), [runner](../evaluation/run_evaluation.py), [metric implementation](../evaluation/metrics/legacy_metrics.py), [dashboard](../evaluation/dashboard.py).

### Evaluation design

The dataset identifies expected answer, expectedChunkIds and whether each question should be answerable. The evaluator compares the first five returned chunk IDs against the expected set. In the legacy helper recall divides by expected count, precision divides by the number actually returned (up to five), and MRR is the reciprocal of the first relevant rank, truncated at five. Empty expected sets are scored as perfect only when no candidates were returned. Semantic similarity may fall back from MiniLM cosine to Jaccard, so results must record which method ran.

Proposed benchmark protocol: pin dataset revision, fixture hashes, index/model/namespace, chunk size, thresholds, reranker version and run timestamp. Compare dense-only and reranked variants with identical inputs. Report answerable and unanswerable subsets separately, errors separately from abstentions, citation correctness and excerpt grounding separately from claim-level support, and latency p50/p95. Do not publish a score until the contract mismatch is resolved and the run is reproducible.
