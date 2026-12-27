# AudioHeavy API container. Built from the repo root because the API reads
# data/mixes.json, which lives outside api/. Runs the same on Railway, Render,
# Fly.io or a laptop:
#   docker build -t audioheavy-api . && docker run -p 8000:8000 audioheavy-api
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /srv/api
COPY api/pyproject.toml api/uv.lock api/README.md ./
RUN uv sync --locked --no-dev

COPY api/app ./app
COPY data/mixes.json /srv/data/mixes.json

RUN useradd --system --no-create-home api
USER api

ENV PATH="/srv/api/.venv/bin:$PATH" PORT=8000
EXPOSE 8000

# The host sets PORT. exec lets the server receive the stop signal directly.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
