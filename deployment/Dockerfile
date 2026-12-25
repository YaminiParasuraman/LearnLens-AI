FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE_PATH=/app/models \
    MALLOC_ARENA_MAX=2

WORKDIR /app

# Install system dependencies for FFmpeg, FFprobe, Tesseract OCR (eng), tesserocr, and Deno
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    unzip \
    ffmpeg \
    tesseract-ocr \
    tesseract-ocr-eng \
    libtesseract-dev \
    libleptonica-dev \
    pkg-config \
    build-essential \
    && curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh \
    && deno --version \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies with layer caching
COPY backend/requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Download the embedding model into the image
COPY backend/app/services/onnx_model.py /tmp/onnx_model.py
RUN python /tmp/onnx_model.py

# Copy backend application code
COPY backend/app ./app
COPY backend/scripts ./scripts

EXPOSE 10000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
