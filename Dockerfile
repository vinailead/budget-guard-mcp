FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app
COPY budget_guard.py mcp_server.py pyproject.toml server.json ./

USER appuser
ENTRYPOINT ["python3", "mcp_server.py"]
