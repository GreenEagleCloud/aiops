# Eventfrog MCP server (Streamable HTTP) – runs locally and on Cloud Run.
#   docker build -t eventfrog-mcp mcp_servers/eventfrog
#   docker run --rm -p 8001:8001 -e EVENTFROG_API_KEY=... eventfrog-mcp      → http://localhost:8001/mcp
#   or: docker compose up -d eventfrog-mcp           (see docker-compose.yml in the repo root)
FROM python:3.15.2-slim

ENV PYTHONUNBUFFERED=1 \
    MCP_TRANSPORT=streamable-http \
    HOST=0.0.0.0 \
    PORT=8001

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY eventfrog_mcp.py .

RUN useradd --create-home mcp
USER mcp

EXPOSE 8001
CMD ["python", "eventfrog_mcp.py"]
