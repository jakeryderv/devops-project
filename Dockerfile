FROM ghcr.io/astral-sh/uv:0.13.17@sha256:8378047194bd6f361220fb1a9af9cebb3f348ae967f2c7d5997d47fc3dd64fe9 AS uv
FROM python:3.12-alpine@sha256:cacea6413405af7efdaae645a67f890109dc8a3b5f138162491a2e56e87306a8 AS base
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
