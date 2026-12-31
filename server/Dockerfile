FROM python:3.12-slim-bookworm
RUN pip install --no-cache-dir mcp==2.4.1 httpx==0.28.1 uvicorn && useradd -u 1000 app
WORKDIR /app
COPY *.py ./
COPY data data
USER app
CMD ["python", "server.py"]
