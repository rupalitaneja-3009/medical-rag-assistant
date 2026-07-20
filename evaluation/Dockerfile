FROM python:3.11-slim
WORKDIR /app
COPY evaluation/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY evaluation ./evaluation
CMD ["streamlit","run","evaluation/dashboard.py","--server.address=0.0.0.0"]
