FROM node:22.22.3-bookworm-slim AS web
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13.5-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.11.17 /uv /usr/local/bin/uv
WORKDIR /app
ENV FLASK_APP=app FLASK_SKIP_DOTENV=1 PYTHONDONTWRITEBYTECODE=1 PATH=/app/.venv/bin:$PATH
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
COPY --from=web /ui/dist frontend/dist
RUN useradd --create-home --uid 10001 stock && mkdir -p artifacts && chown stock artifacts docs
USER stock
CMD ["waitress-serve","--call","--port=5050","app:create_app"]

FROM base AS tests
USER root
RUN uv sync --frozen
USER stock
ENV RUFF_CACHE_DIR=/tmp/ruff-cache
CMD ["python","-m","pytest","-q","-o","cache_dir=/tmp/pytest-cache"]

FROM tests AS browser
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
# Playwright's bundled Node needs libatomic before it can install browser dependencies.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
RUN python -m playwright install --with-deps chromium
USER stock
CMD ["python","-m","e2e.smoke"]

FROM base AS app
