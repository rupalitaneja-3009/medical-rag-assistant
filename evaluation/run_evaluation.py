import os
import json
import csv
import time
import math
import logging
import requests
from datetime import datetime
from metrics import calculate_retrieval_metrics, calculate_generation_metrics

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("eval_runner")

RAG_URL = os.getenv("RAG_ENGINE_URL", "http://localhost:3004")
DATASET_PATH = "evaluation/datasets/evaluation_set.json"
RESULTS_DIR = "evaluation/results"

def load_dataset():
    if not os.path.exists(DATASET_PATH):
        raise FileNotFoundError(f"Evaluation dataset not found at {DATASET_PATH}")
    with open(DATASET_PATH, 'r') as f:
        return json.load(f)

def run_query(patient_id, question):
    url = f"{RAG_URL}/rag/query"
    payload = {
        "question": question,
        "patientId": patient_id,
        "topK": 5
    }
    
    try:
        response = requests.post(url, json=payload, timeout=30)
        if response.status_code == 200:
            return response.json(), None
        else:
            return None, f"HTTP Error {response.status_code}: {response.text}"
    except Exception as e:
        return None, f"Connection error: {str(e)}"

# Pure Python statistic helpers
def mean(lst):
    return sum(lst) / len(lst) if lst else 0.0

def percentile(lst, q):
    if not lst:
        return 0.0
    sorted_lst = sorted(lst)
    k = (len(sorted_lst) - 1) * (q / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_lst[int(k)])
    d0 = sorted_lst[int(f)] * (c - k)
    d1 = sorted_lst[int(c)] * (k - f)
    return float(d0 + d1)

def main():
    logger.info("Starting Medical RAG Evaluation...")
    os.makedirs(RESULTS_DIR, exist_ok=True)
    
    try:
        dataset = load_dataset()
    except Exception as e:
        logger.error(f"Failed to load dataset: {e}")
        return

    results = []
    latencies = []
    costs = []
    
    total_queries = len(dataset)
    successful_queries = 0
    no_answers = 0
    failures = 0
    
    # Track metrics arrays
    hit_rates = []
    recalls = []
    precisions = []
    mrrs = []
    semantic_sims = []
    citation_accs = []
    groundedness_scores = []
    no_answer_accs = []
    
    for record in dataset:
        q_id = record["id"]
        patient_id = record["patientId"]
        question = record["question"]
        expected_answer = record["expectedAnswer"]
        expected_chunk_ids = record["expectedChunkIds"]
        should_answer = record["shouldAnswer"]
        
        logger.info(f"Running Eval for {q_id} (Patient: {patient_id}) - Question: '{question[:40]}...'")
        
        start_time = time.time()
        response, err = run_query(patient_id, question)
        latency = (time.time() - start_time) * 1000  # ms
        
        if err:
            logger.error(f"Error executing {q_id}: {err}")
            failures += 1
            results.append({
                "id": q_id,
                "question": question,
                "patientId": patient_id,
                "status": "FAILED",
                "error": err,
                "latencyMs": latency,
                "cost": 0.0,
                "hit_rate": 0.0,
                "recall": 0.0,
                "precision": 0.0,
                "mrr": 0.0,
                "semantic_similarity": 0.0,
                "citation_correctness": 0.0,
                "groundedness": 0.0,
                "no_answer_accuracy": 0.0
            })
            continue
            
        successful_queries += 1
        latencies.append(response.get("latencyMs", latency))
        
        # Calculate cost
        # Claude 3 Haiku pricing: $0.25 / M input tokens, $1.25 / M output tokens
        usage = response.get("usage", {})
        input_tokens = usage.get("inputTokens", 0)
        output_tokens = usage.get("outputTokens", 0)
        cost = (input_tokens * 0.25 / 1e6) + (output_tokens * 1.25 / 1e6)
        costs.append(cost)
        
        answer = response.get("answer", "")
        citations = response.get("citations", [])
        
        is_no_answer = answer.strip().lower() == "I could not find this information in the available documents.".lower()
        if is_no_answer:
            no_answers += 1
            
        # Get chunk IDs and details from response (returned by our updated NestJS rag.service)
        chunks_detail = response.get("chunks", [])
        retrieved_ids = [c["id"] for c in chunks_detail]
        
        # Retrieval Metrics
        ret_metrics = calculate_retrieval_metrics(retrieved_ids, expected_chunk_ids, k=5)
        
        # Generation Metrics
        gen_metrics = calculate_generation_metrics(
            answer,
            expected_answer,
            citations,
            chunks_detail,
            should_answer
        )
        
        # Append scores
        hit_rates.append(ret_metrics["hit_rate"])
        recalls.append(ret_metrics["recall"])
        precisions.append(ret_metrics["precision"])
        mrrs.append(ret_metrics["mrr"])
        semantic_sims.append(gen_metrics["semantic_similarity"])
        citation_accs.append(gen_metrics["citation_correctness"])
        groundedness_scores.append(gen_metrics["groundedness"])
        no_answer_accs.append(gen_metrics["no_answer_accuracy"])
        
        passed = (
            ret_metrics["hit_rate"] >= 0.5 and 
            gen_metrics["no_answer_accuracy"] == 1.0 and 
            (is_no_answer or (gen_metrics["semantic_similarity"] >= 0.5 and gen_metrics["citation_correctness"] == 1.0))
        )
        
        results.append({
            "id": q_id,
            "patientId": patient_id,
            "question": question,
            "expectedAnswer": expected_answer,
            "generatedAnswer": answer,
            "shouldAnswer": should_answer,
            "isNoAnswer": is_no_answer,
            "status": "PASSED" if passed else "FAILED_METRICS",
            "latencyMs": response.get("latencyMs", latency),
            "inputTokens": input_tokens,
            "outputTokens": output_tokens,
            "cost": cost,
            "expectedChunkIds": expected_chunk_ids,
            "returnedChunkIds": retrieved_ids,
            "citations": citations,
            "hitRate": ret_metrics["hit_rate"],
            "recall": ret_metrics["recall"],
            "precision": ret_metrics["precision"],
            "mrr": ret_metrics["mrr"],
            "semanticSimilarity": gen_metrics["semantic_similarity"],
            "citationCorrectness": gen_metrics["citation_correctness"],
            "groundedness": gen_metrics["groundedness"],
            "noAnswerAccuracy": gen_metrics["no_answer_accuracy"]
        })

    # Aggregates
    avg_latency = mean(latencies)
    p50_latency = percentile(latencies, 50)
    p95_latency = percentile(latencies, 95)
    
    total_cost = sum(costs)
    avg_cost = mean(costs)
    
    summary = {
        "evaluationDate": datetime.utcnow().isoformat(),
        "totalQuestions": total_queries,
        "successfulQueries": successful_queries,
        "failedQueries": failures,
        "answerRate": float(total_queries - no_answers - failures) / total_queries if total_queries else 0.0,
        "noAnswerRate": float(no_answers) / total_queries if total_queries else 0.0,
        "failureRate": float(failures) / total_queries if total_queries else 0.0,
        
        # Averages
        "hitRateAt5": mean(hit_rates),
        "recallAt5": mean(recalls),
        "precisionAt5": mean(precisions),
        "mrr": mean(mrrs),
        
        "semanticSimilarity": mean(semantic_sims),
        "citationAccuracy": mean(citation_accs),
        "groundedness": mean(groundedness_scores),
        "noAnswerAccuracy": mean(no_answer_accs),
        
        # System
        "avgLatencyMs": avg_latency,
        "p50LatencyMs": p50_latency,
        "p95LatencyMs": p95_latency,
        "totalCostUSD": total_cost,
        "avgCostUSD": avg_cost,
        "avgInputTokens": mean([r["inputTokens"] for r in results if r["status"] != "FAILED"]),
        "avgOutputTokens": mean([r["outputTokens"] for r in results if r["status"] != "FAILED"])
    }
    
    # Save Results
    results_path = os.path.join(RESULTS_DIR, "evaluation_results.json")
    with open(results_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2)
        
    summary_path = os.path.join(RESULTS_DIR, "evaluation_summary.json")
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2)
        
    # Save CSV
    csv_path = os.path.join(RESULTS_DIR, "evaluation_results.csv")
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            "id", "patientId", "question", "status", "shouldAnswer", "isNoAnswer",
            "latencyMs", "cost", "hitRate", "semanticSimilarity", "citationCorrectness", 
            "groundedness", "noAnswerAccuracy"
        ])
        for r in results:
            writer.writerow([
                r["id"], r["patientId"], r["question"], r["status"], r["shouldAnswer"], r.get("isNoAnswer", False),
                r["latencyMs"], r["cost"], r.get("hitRate", 0.0), r.get("semanticSimilarity", 0.0), 
                r.get("citationCorrectness", 0.0), r.get("groundedness", 0.0), r.get("noAnswerAccuracy", 0.0)
            ])
            
    logger.info(f"Evaluation complete. Summary: {json.dumps(summary, indent=2)}")
    logger.info(f"Results saved to {RESULTS_DIR}")

if __name__ == "__main__":
    main()
