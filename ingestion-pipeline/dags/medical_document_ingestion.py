import os
import hashlib
import json
import re
import time
import logging
from datetime import datetime
from airflow import DAG
from airflow.decorators import task
from airflow.operators.python import get_current_context
from pymongo import MongoClient
import boto3
from pinecone import Pinecone
from pypdf import PdfReader

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("medical_ingestion")

# MongoDB connection helper
def get_db():
    mongo_uri = os.getenv("MONGO_URI", "mongodb://mongodb:27017/medical_rag")
    client = MongoClient(mongo_uri)
    return client.get_database("medical_rag")

# Update document status in MongoDB
def update_status(doc_id, status, error_message=None, metadata_update=None):
    db = get_db()
    update_data = {
        "status": status,
        "updatedAt": datetime.utcnow()
    }
    if error_message:
        update_data["error"] = error_message
    if metadata_update:
        update_data.update(metadata_update)
        
    db.documents.update_one(
        {"documentId": doc_id},
        {"$set": update_data},
        upsert=True
    )
    logger.info(f"Document {doc_id} status updated to {status}")

default_args = {
    'owner': 'airflow',
    'start_date': datetime(2023, 1, 1),
    'retries': 0,
}

with DAG(
    dag_id='medical_document_ingestion',
    default_args=default_args,
    schedule_interval=None,
    catchup=False,
    tags=['medical', 'rag'],
) as dag:

    @task(task_id='validate_document')
    def validate_document(**kwargs):
        # Retrieve DAG run config parameters
        context = get_current_context()
        conf = context.get('dag_run').conf or {}
        
        doc_id = conf.get('documentId')
        patient_id = conf.get('patientId')
        file_name = conf.get('fileName')
        doc_type = conf.get('documentType')
        specialty = conf.get('specialty')
        file_path = conf.get('filePath') # absolute path in container, e.g. /shared/uploads/filename
        
        if not all([doc_id, patient_id, file_name, doc_type, specialty, file_path]):
            raise ValueError(f"Missing required parameters in configuration. Provided: {conf}")

        logger.info(f"Validating document {doc_id} (file: {file_name}) for patient {patient_id}")
        
        # Check if file exists
        if not os.path.exists(file_path):
            update_status(doc_id, "FAILED", f"File path not found: {file_path}")
            raise FileNotFoundError(f"File not found: {file_path}")
            
        # File type validation
        ext = os.path.splitext(file_name)[1].lower()
        if ext not in ['.pdf', '.txt', '.csv']:
            update_status(doc_id, "FAILED", f"Unsupported file type: {ext}")
            raise ValueError(f"Unsupported file type: {ext}")
            
        # File size validation (limit 10MB)
        file_size = os.path.getsize(file_path)
        if file_size > 10 * 1024 * 1024:
            update_status(doc_id, "FAILED", "File size exceeds 10MB limit")
            raise ValueError("File too large")

        # Compute SHA-256 checksum
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        checksum = sha256_hash.hexdigest()

        # Check for duplicate document in MongoDB
        db = get_db()
        duplicate = db.documents.find_one({"checksum": checksum})
        
        is_replacement = False
        if duplicate:
            if duplicate.get("documentId") != doc_id:
                # Same content, different documentId -> Reject
                err_msg = f"Duplicate document detected (checksum matches documentId: {duplicate.get('documentId')})"
                update_status(doc_id, "FAILED", err_msg)
                raise ValueError(err_msg)
            else:
                # Same content, same documentId -> Idempotent replacement/re-run
                is_replacement = True
                logger.info(f"Re-ingesting existing document {doc_id}")

        # Update DB record with file size, checksum, and initial status
        update_status(doc_id, "EXTRACTING", metadata_update={
            "patientId": patient_id,
            "fileName": file_name,
            "documentType": doc_type,
            "specialty": specialty,
            "fileSize": file_size,
            "checksum": checksum,
            "isReplacement": is_replacement,
            "uploadedAt": datetime.utcnow()
        })
        
        return {
            "documentId": doc_id,
            "patientId": patient_id,
            "fileName": file_name,
            "documentType": doc_type,
            "specialty": specialty,
            "filePath": file_path,
            "checksum": checksum,
            "isReplacement": is_replacement
        }

    @task(task_id='extract_text')
    def extract_text(doc_info):
        doc_id = doc_info["documentId"]
        file_path = doc_info["filePath"]
        file_name = doc_info["fileName"]
        
        logger.info(f"Extracting text from document {doc_id}")
        
        raw_text = ""
        ext = os.path.splitext(file_name)[1].lower()
        
        try:
            if ext == '.pdf':
                reader = PdfReader(file_path)
                pages_text = []
                for i, page in enumerate(reader.pages):
                    text = page.extract_text() or ""
                    pages_text.append({"pageNumber": i + 1, "text": text})
                
                # Format to save raw extraction details
                raw_text_data = {"pages": pages_text}
            elif ext == '.txt':
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    text = f.read()
                raw_text_data = {"pages": [{"pageNumber": 1, "text": text}]}
            elif ext == '.csv':
                import csv
                rows = []
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    reader = csv.reader(f)
                    for row in reader:
                        rows.append(",".join(row))
                text = "\n".join(rows)
                raw_text_data = {"pages": [{"pageNumber": 1, "text": text}]}
            else:
                raise ValueError(f"Unsupported extraction format: {ext}")
            
            # Save extracted text to shared volume
            out_dir = "/shared/extracted"
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"{doc_id}.json")
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(raw_text_data, f, ensure_ascii=False, indent=2)
                
            update_status(doc_id, "CHUNKING")
            return {**doc_info, "extractedPath": out_path}
            
        except Exception as e:
            update_status(doc_id, "FAILED", f"Text extraction failed: {str(e)}")
            raise e

    @task(task_id='chunk_text')
    def chunk_text(doc_info):
        doc_id = doc_info["documentId"]
        extracted_path = doc_info["extractedPath"]
        
        # Load configuration
        chunk_size = int(os.getenv("CHUNKER_SIZE", 500))
        chunk_overlap = int(os.getenv("CHUNKER_OVERLAP", 50))
        
        logger.info(f"Chunking document {doc_id} (size: {chunk_size}, overlap: {chunk_overlap})")
        
        # Heading regex mapping for section identification
        sections_regex = {
            "Chief Complaint": re.compile(r"^\s*(chief\s+complaint|cc)\b", re.IGNORECASE),
            "Medical History": re.compile(r"^\s*(medical\s+history|history\s+of\s+present\s+illness|hpi|past\s+medical\s+history|pmh)\b", re.IGNORECASE),
            "Diagnosis": re.compile(r"^\s*(diagnosis|dx|assessment|impression)\b", re.IGNORECASE),
            "Medication": re.compile(r"^\s*(medications|medication|rx|drugs|current\s+medications)\b", re.IGNORECASE),
            "Procedure": re.compile(r"^\s*(procedure|procedures|surgical\s+history|operation)\b", re.IGNORECASE),
            "Investigation": re.compile(r"^\s*(investigations|investigation|labs|laboratory|imaging|x-ray|mri)\b", re.IGNORECASE),
            "Discharge Instructions": re.compile(r"^\s*(discharge\s+instructions|plan|discharge\s+plan|follow-up|followup)\b", re.IGNORECASE),
        }
        
        try:
            with open(extracted_path, 'r', encoding='utf-8') as f:
                raw_text_data = json.load(f)
                
            chunks = []
            chunk_global_idx = 0
            
            # Process page by page
            for page in raw_text_data["pages"]:
                page_num = page["pageNumber"]
                text = page["text"]
                
                # Split text into lines to identify headings
                lines = text.split('\n')
                
                current_section = "General"
                section_lines = []
                
                # Helper function to chunk text
                def create_chunks_for_section(section_name, section_text, p_num):
                    nonlocal chunk_global_idx
                    words = re.sub(r'\s+', ' ', section_text).strip().split(' ')
                    words = [w for w in words if w]
                    
                    if not words:
                        return []
                        
                    section_chunks = []
                    start = 0
                    while start < len(words):
                        end = min(start + chunk_size, len(words))
                        chunk_words = words[start:end]
                        chunk_txt = " ".join(chunk_words)
                        
                        section_chunks.append({
                            "documentId": doc_id,
                            "patientId": doc_info["patientId"],
                            "fileName": doc_info["fileName"],
                            "documentType": doc_info["documentType"],
                            "specialty": doc_info["specialty"],
                            "pageNumber": p_num,
                            "chunkIndex": chunk_global_idx,
                            "section": section_name,
                            "text": chunk_txt,
                            "checksum": doc_info["checksum"]
                        })
                        chunk_global_idx += 1
                        start += chunk_size - chunk_overlap
                    return section_chunks

                for line in lines:
                    line_stripped = line.strip()
                    matched_section = None
                    
                    # Check if line matches any section headers
                    for sec_name, regex in sections_regex.items():
                        if regex.match(line_stripped):
                            matched_section = sec_name
                            break
                            
                    if matched_section:
                        # Before switching section, chunk current section accumulator
                        if section_lines:
                            chunks.extend(create_chunks_for_section(current_section, "\n".join(section_lines), page_num))
                        current_section = matched_section
                        section_lines = [line]
                    else:
                        section_lines.append(line)
                        
                # Flush the last section in the page
                if section_lines:
                    chunks.extend(create_chunks_for_section(current_section, "\n".join(section_lines), page_num))

            # Save chunks to JSON
            out_dir = "/shared/chunks"
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"{doc_id}.json")
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(chunks, f, ensure_ascii=False, indent=2)
                
            update_status(doc_id, "EMBEDDING")
            return {**doc_info, "chunksPath": out_path, "totalChunks": len(chunks)}
            
        except Exception as e:
            update_status(doc_id, "FAILED", f"Chunking failed: {str(e)}")
            raise e

    @task(task_id='generate_embeddings')
    def generate_embeddings(doc_info):
        doc_id = doc_info["documentId"]
        chunks_path = doc_info["chunksPath"]
        
        logger.info(f"Generating embeddings for document {doc_id}")
        
        try:
            with open(chunks_path, 'r', encoding='utf-8') as f:
                chunks = json.load(f)
                
            # Initialize boto3 Bedrock client
            bedrock = boto3.client(
                service_name='bedrock-runtime',
                region_name=os.getenv("AWS_REGION", "ap-south-1")
            )
            
            embedded_chunks = []
            
            for chunk in chunks:
                body = json.dumps({"inputText": chunk["text"]})
                
                # Retry embed request up to 3 times
                retries = 3
                while retries > 0:
                    try:
                        response = bedrock.invoke_model(
                            body=body,
                            modelId="amazon.titan-embed-text-v1",
                            contentType="application/json",
                            accept="application/json"
                        )
                        response_body = json.loads(response.get('body').read())
                        embedding = response_body.get('embedding')
                        
                        embedded_chunks.append({
                            **chunk,
                            "embedding": embedding
                        })
                        break
                    except Exception as embed_err:
                        retries -= 1
                        logger.warning(f"Error calling Bedrock embeddings: {embed_err}. Retries left: {retries}")
                        if retries == 0:
                            raise embed_err
                        time.sleep(1) # Backoff
            
            # Save embedded chunks to file
            out_dir = "/shared/embeddings"
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"{doc_id}.json")
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(embedded_chunks, f, ensure_ascii=False, indent=2)
                
            update_status(doc_id, "EMBEDDING", metadata_update={"embeddingModel": "amazon.titan-embed-text-v1"})
            return {**doc_info, "embeddingsPath": out_path}
            
        except Exception as e:
            update_status(doc_id, "FAILED", f"Embedding generation failed: {str(e)}")
            raise e

    @task(task_id='index_pinecone')
    def index_pinecone(doc_info):
        doc_id = doc_info["documentId"]
        embeddings_path = doc_info["embeddingsPath"]
        is_replacement = doc_info["isReplacement"]
        
        logger.info(f"Indexing vectors into Pinecone for document {doc_id}")
        
        try:
            with open(embeddings_path, 'r', encoding='utf-8') as f:
                embedded_chunks = json.load(f)
                
            # Initialize Pinecone
            pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY", ""))
            index_name = os.getenv("PINECONE_INDEX", "health-insurance-policies")
            index = pc.Index(index_name)
            
            # If replacement, delete old vectors first using metadata filter
            if is_replacement:
                logger.info(f"Deleting existing vectors in Pinecone for documentId: {doc_id}")
                try:
                    index.delete(filter={"documentId": {"$eq": doc_id}})
                except Exception as del_err:
                    logger.warning(f"Could not delete old vectors (index might be empty or filter not indexed): {del_err}")
            
            # Prepare vectors for batch upsert
            vectors_to_upsert = []
            for chunk in embedded_chunks:
                # Deterministic ID: {documentId}:{pageNumber}:{chunkIndex}
                vec_id = f"{chunk['documentId']}:{chunk['pageNumber']}:{chunk['chunkIndex']}"
                
                # Metadata to store (cannot contain lists/nested objects in Pinecone)
                metadata = {
                    "documentId": chunk["documentId"],
                    "patientId": chunk["patientId"],
                    "fileName": chunk["fileName"],
                    "documentType": chunk["documentType"],
                    "specialty": chunk["specialty"],
                    "pageNumber": int(chunk["pageNumber"]),
                    "chunkIndex": int(chunk["chunkIndex"]),
                    "section": chunk["section"],
                    "text": chunk["text"],
                    "checksum": chunk["checksum"]
                }
                
                vectors_to_upsert.append({
                    "id": vec_id,
                    "values": chunk["embedding"],
                    "metadata": metadata
                })
                
            # Upsert in batches of 100
            batch_size = 100
            for i in range(0, len(vectors_to_upsert), batch_size):
                batch = vectors_to_upsert[i:i + batch_size]
                logger.info(f"Upserting batch {i//batch_size + 1} ({len(batch)} vectors)")
                index.upsert(vectors=batch)
                
            # Update ingestion status
            update_status(doc_id, "INDEXED")
            return doc_info
            
        except Exception as e:
            update_status(doc_id, "FAILED", f"Pinecone indexing failed: {str(e)}")
            raise e

    @task(task_id='generate_ingestion_report')
    def generate_ingestion_report(doc_info):
        doc_id = doc_info["documentId"]
        logger.info(f"Generating ingestion report for document {doc_id}")
        
        try:
            db = get_db()
            doc_record = db.documents.find_one({"documentId": doc_id})
            
            report = {
                "documentId": doc_id,
                "patientId": doc_info["patientId"],
                "fileName": doc_info["fileName"],
                "fileSize": doc_record.get("fileSize"),
                "checksum": doc_info["checksum"],
                "totalChunks": doc_info.get("totalChunks", 0),
                "isReplacement": doc_info["isReplacement"],
                "embeddingModel": doc_record.get("embeddingModel"),
                "status": "INDEXED",
                "completedAt": datetime.utcnow().isoformat()
            }
            
            # Save report to file
            out_dir = "/shared/reports"
            os.makedirs(out_dir, exist_ok=True)
            report_path = os.path.join(out_dir, f"{doc_id}.json")
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
                
            # Save report to DB
            db.documents.update_one(
                {"documentId": doc_id},
                {"$set": {"report": report}}
            )
            
            logger.info("Ingestion report generated successfully.")
            return report
            
        except Exception as e:
            logger.error(f"Failed to generate ingestion report: {str(e)}")
            raise e

    # Build DAG workflow
    info = validate_document()
    extracted = extract_text(info)
    chunked = chunk_text(extracted)
    embedded = generate_embeddings(chunked)
    indexed = index_pinecone(embedded)
    report = generate_ingestion_report(indexed)
