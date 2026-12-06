FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 INFERENCE_OPTIMIZER_DATA=/data
WORKDIR /app
COPY console/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd -u 10001 --create-home optimizer && mkdir /data && chown optimizer:optimizer /data
COPY inference_optimizer.py ./
COPY optimizer ./optimizer
COPY console ./console
COPY samples/benchmark/cases ./samples/benchmark/cases
COPY samples/benchmark/documents ./samples/benchmark/documents
USER optimizer
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=4s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/healthz',timeout=2).read()"
CMD ["python","-m","uvicorn","console.app:create","--factory","--host","0.0.0.0","--port","8787","--no-proxy-headers"]
