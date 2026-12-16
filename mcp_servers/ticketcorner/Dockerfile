# Ticketcorner MCP server (Streamable HTTP) – runs locally and on Cloud Run.
#   docker build -t ticketcorner-mcp mcp_servers/ticketcorner
#   docker run --rm -p 8001:8001 ticketcorner-mcp      → http://localhost:8001/mcp
#   or: docker compose up -d ticketcorner-mcp           (see docker-compose.yml in the repo root)
FROM python:3.15.2-slim

ENV PYTHONUNBUFFERED=1 \
    MCP_TRANSPORT=streamable-http \
    HOST=0.0.0.0 \
    PORT=8001

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ticketcorner_mcp.py .

RUN useradd --create-home mcp
USER mcp

EXPOSE 8001
CMD ["python", "ticketcorner_mcp.py"]
