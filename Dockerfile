FROM python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS builder

ENV UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /build

COPY pyproject.toml uv.lock README.md ./

RUN python -m pip install --no-cache-dir uv==0.14.0 \
    && uv sync --locked --no-dev --no-install-project

FROM python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/opt/app/src \
    PYTHONUNBUFFERED=1

RUN groupadd --system --gid 10001 s7logger \
    && useradd --system --uid 10001 --gid 10001 --home-dir /opt/app s7logger

WORKDIR /opt/app

COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini /opt/app/alembic.ini
COPY migrations/ /opt/app/migrations/
COPY src/ /opt/app/src/
COPY THIRD_PARTY_NOTICES.md LICENSE-DRAFT.md /opt/app/
COPY compliance/licenses/ /opt/app/compliance/licenses/
COPY compliance/sbom/plc-hiccup-logger.cdx.json /opt/app/compliance/sbom/

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).read()"]

CMD ["uvicorn", "s7_logger.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
