# syntax=docker/dockerfile:1
# Stage 1: static export of the review UI.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# Stage 2: Python engine + API, serving the static UI from the same origin.
FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FILINGTRACE_DATA=/app/data \
    FILINGTRACE_VAR=/app/var \
    FILINGTRACE_WEB=/app/web/out
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN pip install .
COPY data/ ./data/
COPY --from=web /web/out ./web/out
# Build the read model offline from the pinned excerpts and fail the image if the
# excerpt hashes, the pinned digest, the snapshot or the golden figures disagree.
RUN filingtrace verify-excerpts && filingtrace build && filingtrace verify \
 && useradd --system --uid 10001 --home /app filingtrace && chown -R filingtrace /app/var
USER filingtrace
EXPOSE 10000
CMD ["sh", "-c", "exec filingtrace serve --host 0.0.0.0 --port ${PORT:-10000}"]
