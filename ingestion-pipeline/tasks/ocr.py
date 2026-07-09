"""OCR helpers used by the Airflow extraction task.
AWS Textract is preferred for scanned medical PDFs; Tesseract can be added as a local fallback.
"""
import os
import boto3

def extract_with_textract(file_path: str) -> str:
    client = boto3.client("textract", region_name=os.getenv("AWS_REGION", "ap-south-1"))
    with open(file_path, "rb") as f:
        response = client.detect_document_text(Document={"Bytes": f.read()})
    return "\n".join(block["Text"] for block in response.get("Blocks", []) if block.get("BlockType") == "LINE")
