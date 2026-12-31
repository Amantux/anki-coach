FROM python:3.12-slim-bookworm
RUN pip install --no-cache-dir mcp==2.4.1 httpx==0.28.1 uvicorn tzdata \
    && useradd -u 1000 app && mkdir /state && chown app /state
WORKDIR /app
COPY *.py ./
COPY data data
USER app
VOLUME /state
CMD ["python", "server.py"]
