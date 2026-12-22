FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MALLOC_ARENA_MAX=2

WORKDIR /app
COPY requirements.txt .
# Also download the small embedding model's tokenizer now, so the server never downloads at startup
RUN pip install -r requirements.txt \
 && (python -c "from wordllama import WordLlama; WordLlama.load()" \
     || echo "WARNING: embedding model download failed; the app will use keyword search only")

COPY app ./app
COPY web ./web

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
