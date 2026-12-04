# One image for the gateway and the three game services. Each service runs its own command.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements-gateway.txt .
RUN pip install -r requirements-gateway.txt

COPY shared shared
COPY gateway gateway
COPY mystery mystery
COPY kitchen kitchen
COPY quiz quiz

RUN useradd --create-home --uid 10001 arcade && mkdir /data && chown arcade:arcade /data
USER arcade
