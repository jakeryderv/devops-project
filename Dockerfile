FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b AS base
WORKDIR /srv
FROM base AS deps
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
FROM base
# Refresh Alpine security fixes and omit the installer from the runtime.
RUN apk upgrade --no-cache busybox busybox-binsh ssl_client sqlite-libs \
    && python -m pip uninstall -y pip
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=deps /srv/.venv .venv
COPY app app
COPY migrations migrations
COPY alembic.ini .
COPY data/seed data/seed
# Local checkouts can have owner-only directories. Keep code root-owned and readable.
RUN chmod -R a+rX app migrations data alembic.ini
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
