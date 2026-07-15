import os
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any
from sentence_transformers import CrossEncoder

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("reranker")

app = FastAPI(title="Cross Encoder Reranker Service")

# Load model lazily or at startup
MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"
logger.info(f"Loading CrossEncoder model: {MODEL_NAME} on CPU...")
model = CrossEncoder(MODEL_NAME, device="cpu")
logger.info("CrossEncoder model loaded successfully.")

class DocumentInput(BaseModel):
    id: str
    text: str
    metadata: Dict[str, Any] = {}

class RerankRequest(BaseModel):
    query: str
    documents: List[DocumentInput]

class RerankResult(BaseModel):
    id: str
    text: str
    metadata: Dict[str, Any]
    rerankScore: float

class RerankResponse(BaseModel):
    results: List[RerankResult]

@app.post("/rerank", response_model=RerankResponse)
async def rerank(request: RerankRequest):
    if not request.documents:
        return RerankResponse(results=[])

    try:
        pairs = [[request.query, doc.text] for doc in request.documents]
        logger.info(f"Reranking {len(pairs)} documents for query: '{request.query[:50]}...'")
        
        # Compute scores
        scores = model.predict(pairs).tolist()
        
        # Map scores to docs
        scored_docs = []
        for doc, score in zip(request.documents, scores):
            scored_docs.append(
                RerankResult(
                    id=doc.id,
                    text=doc.text,
                    metadata=doc.metadata,
                    rerankScore=float(score)
                )
            )
        
        # Sort by rerank score descending
        scored_docs.sort(key=lambda x: x.rerankScore, reverse=True)
        return RerankResponse(results=scored_docs)

    except Exception as e:
        logger.error(f"Error during reranking: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 5001))
    uvicorn.run(app, host="0.0.0.0", port=port)
