FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RESOLVEIQ_DB=/data/resolveiq.sqlite
COPY requirements.txt requirements-data.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-data.txt
COPY . .
RUN python scripts/prepare_data.py && useradd -m appuser && mkdir -p /data && chown appuser:appuser /data
USER appuser
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8000"]
