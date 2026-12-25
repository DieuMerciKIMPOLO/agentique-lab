FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py ./

ENV AGENTIQUE_MCP_TRANSPORT=streamable-http \
    AGENTIQUE_MCP_HOST=0.0.0.0 \
    AGENTIQUE_MCP_PORT=8001
EXPOSE 8001
CMD ["python", "server.py"]
