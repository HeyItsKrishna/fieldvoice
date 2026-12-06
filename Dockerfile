FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY corpus.json inventory.json retrieval.py corpus_data.py ./
ENV PORT=8080
CMD ["sh", "-c", "python -m uvicorn backend.app:app --host 0.0.0.0 --port $PORT"]
