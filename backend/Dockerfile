FROM python:3.12-slim

WORKDIR /app

# Pick up upstream Debian security patches at build time — the base image itself lags
# behind CVE fixes between its own release cycles.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY kol_matcher ./kol_matcher
COPY config ./config

# Make `import kol_matcher` resolve from /app (the backend service root).
ENV PYTHONPATH=/app

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "kol_matcher.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
