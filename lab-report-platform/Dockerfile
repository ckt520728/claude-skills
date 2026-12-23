FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_THREAD_LIMIT=2
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-chi-tra postgresql-client fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements*.txt ./
RUN pip install -r requirements.txt

FROM base AS dev
RUN pip install -r requirements-dev.txt
COPY . .
RUN useradd -m app && mkdir -p /data /staticfiles && chown app /data /staticfiles
USER app

FROM base AS prod
COPY . .
RUN useradd -m app && mkdir -p /data /staticfiles && chown app /data /staticfiles
USER app
CMD ["sh", "scripts/start-web.sh"]
