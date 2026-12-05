# One image per Python service, each with only its own locked dependencies (FIX.md Fix 0 and 10).
#   docker build -f docker/service.Dockerfile --build-arg SERVICE=kitchen .
FROM ghcr.io/astral-sh/uv:0.13.9 AS uv

FROM python:3.13-slim
ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    SERVICE=${SERVICE}
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app

# Dependencies first (cached until a lock file changes), then the code.
COPY shared/pyproject.toml shared/pyproject.toml
COPY shared/__init__.py shared/__init__.py
COPY ${SERVICE}/pyproject.toml ${SERVICE}/uv.lock ${SERVICE}/
RUN uv sync --project ${SERVICE} --frozen --no-dev --no-install-project
COPY shared shared
COPY ${SERVICE} ${SERVICE}

RUN useradd --create-home --uid 10001 arcade \
    && mkdir -p /data /app/logs /app/data/calls && chown -R arcade:arcade /data /app/logs /app/data
USER arcade
ENV PATH="/app/${SERVICE}/.venv/bin:${PATH}" LOG_DIR=/app/logs
EXPOSE 8300 8301 8302 8303
# Run from /app, so gateway, mystery, kitchen, quiz and shared import as top-level packages.
CMD ["sh", "-c", "exec uvicorn ${SERVICE}.main:app --host 0.0.0.0 --port ${PORT} --no-access-log"]
