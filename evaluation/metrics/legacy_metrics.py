import logging
import math

logger = logging.getLogger("metrics")

try:
    from sentence_transformers import SentenceTransformer
    HAS_SENTENCE_TRANSFORMERS = True
except ImportError:
    HAS_SENTENCE_TRANSFORMERS = False
    logger.warning("sentence-transformers not installed. Falling back to Jaccard similarity for semantic calculations.")

# Load model lazily for semantic similarity
_similarity_model = None

def get_similarity_model():
    global _similarity_model, HAS_SENTENCE_TRANSFORMERS
    if not HAS_SENTENCE_TRANSFORMERS:
        return None
    if _similarity_model is None:
        try:
            # MiniLM is small and fast for CPU semantic similarity
            _similarity_model = SentenceTransformer('all-MiniLM-L6-v2')
        except Exception as e:
            logger.error(f"Failed to load local SentenceTransformer: {e}. Disabling model.")
            HAS_SENTENCE_TRANSFORMERS = False
            return None
    return _similarity_model

def pure_cosine_similarity(v1, v2):
    dot_product = sum(a * b for a, b in zip(v1, v2))
    norm_v1 = sum(a * a for a in v1) ** 0.5
    norm_v2 = sum(a * a for a in v2) ** 0.5
    if norm_v1 == 0 or norm_v2 == 0:
        return 0.0
    return float(dot_product / (norm_v1 * norm_v2))

def compute_jaccard_similarity(text1, text2):
    """
    Fallback word overlap (Jaccard similarity) if sentence-transformers is not available.
    """
    words1 = set(text1.lower().replace('.', '').replace(',', '').split())
    words2 = set(text2.lower().replace('.', '').replace(',', '').split())
    if not words1 and not words2:
        return 1.0
    intersection = words1.intersection(words2)
    union = words1.union(words2)
    return float(len(intersection) / len(union))

def compute_semantic_similarity(text1, text2):
    if not text1 or not text2:
        return 0.0
        
    model = get_similarity_model()
    if model is None:
        # Fallback
        if text1.strip().lower() == text2.strip().lower():
            return 1.0
        return compute_jaccard_similarity(text1, text2)
        
    try:
        embeddings = model.encode([text1, text2])
        # Convert embeddings to standard lists for our pure cosine function
        emb1 = [float(x) for x in embeddings[0]]
        emb2 = [float(x) for x in embeddings[1]]
        return pure_cosine_similarity(emb1, emb2)
    except Exception as e:
        logger.error(f"Error computing model embeddings: {e}. Falling back to Jaccard.")
        return compute_jaccard_similarity(text1, text2)

def calculate_retrieval_metrics(retrieved_chunk_ids, expected_chunk_ids, k=5):
    """
    Computes Hit Rate@K, Recall@K, Precision@K, and MRR@K
    """
    if not expected_chunk_ids:
        return {
            "hit_rate": 1.0 if not retrieved_chunk_ids else 0.0,
            "recall": 1.0 if not retrieved_chunk_ids else 0.0,
            "precision": 1.0 if not retrieved_chunk_ids else 0.0,
            "mrr": 1.0 if not retrieved_chunk_ids else 0.0
        }
        
    retrieved_k = retrieved_chunk_ids[:k]
    
    # Hit Rate: 1 if any expected chunk is retrieved, else 0
    hits = [c for c in expected_chunk_ids if c in retrieved_k]
    hit_rate = 1.0 if len(hits) > 0 else 0.0
    
    # Recall: fraction of expected chunks retrieved
    recall = len(hits) / len(expected_chunk_ids)
    
    # Precision: fraction of retrieved chunks that are expected
    precision = len(hits) / len(retrieved_k) if retrieved_k else 0.0
    
    # MRR: Mean Reciprocal Rank
    mrr = 0.0
    for idx, c in enumerate(retrieved_k):
        if c in expected_chunk_ids:
            mrr = 1.0 / (idx + 1)
            break
            
    return {
        "hit_rate": hit_rate,
        "recall": recall,
        "precision": precision,
        "mrr": mrr
    }

def calculate_generation_metrics(
    generated_answer,
    expected_answer,
    citations,
    retrieved_chunks,
    should_answer
):
    """
    Computes groundedness, citation accuracy, no-answer accuracy, and semantic similarity
    """
    no_answer_str = "I could not find this information in the available documents."
    is_no_answer = generated_answer.strip().lower() == no_answer_str.lower()
    
    # 1. No-answer accuracy
    if should_answer:
        no_answer_accuracy = 1.0 if not is_no_answer else 0.0
    else:
        no_answer_accuracy = 1.0 if is_no_answer else 0.0

    # 2. Semantic Similarity
    semantic_similarity = compute_semantic_similarity(generated_answer, expected_answer)
    
    # 3. Groundedness and citation checks
    citation_correctness = 1.0
    citation_completeness = 1.0
    groundedness = 1.0
    
    if not is_no_answer and citations:
        retrieved_ids = [c["id"] for c in retrieved_chunks]
        
        correct_citations = 0
        valid_grounding = 0
        
        for cit in citations:
            try:
                source_idx = int(cit["sourceId"].replace("SOURCE_", "")) - 1
            except Exception:
                citation_correctness = 0.0
                break
                
            if source_idx < 0 or source_idx >= len(retrieved_chunks):
                citation_correctness = 0.0
                break
                
            chunk = retrieved_chunks[source_idx]
            
            # Check metadata matches chunk details
            if (
                chunk.get("metadata", {}).get("documentId") != cit.get("documentId") or
                chunk.get("metadata", {}).get("fileName") != cit.get("fileName") or
                chunk.get("metadata", {}).get("pageNumber") != cit.get("pageNumber") or
                chunk.get("metadata", {}).get("chunkIndex") != cit.get("chunkIndex")
            ):
                citation_correctness = 0.0
                break
            
            # Check if excerpt is in chunk text
            chunk_text = chunk.get("metadata", {}).get("text", "").lower()
            excerpt = cit.get("excerpt", "").lower()
            if excerpt and excerpt in chunk_text:
                valid_grounding += 1
            else:
                groundedness = 0.0
                
            correct_citations += 1
            
        citation_correctness = correct_citations / len(citations) if citations else 1.0
        groundedness = valid_grounding / len(citations) if citations else 1.0
        
    elif is_no_answer and not citations:
        citation_correctness = 1.0
        groundedness = 1.0
    else:
        citation_correctness = 0.0
        groundedness = 0.0
        
    return {
        "semantic_similarity": semantic_similarity,
        "citation_correctness": citation_correctness,
        "groundedness": groundedness,
        "no_answer_accuracy": no_answer_accuracy
    }
