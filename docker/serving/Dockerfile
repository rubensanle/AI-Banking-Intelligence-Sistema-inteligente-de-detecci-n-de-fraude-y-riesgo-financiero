# API and web interface. The model and the data are never copied: they are mounted when it runs.
# Tag for humans, digest for reproducibility.
FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base

FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /build
COPY pyproject.toml uv.lock README.md ./

# The dependencies go first: changing the code does not install them again.
FROM builder AS api-environment
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --group serving --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --group serving --no-editable

FROM builder AS app-environment
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --group app --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --group app --no-editable

FROM base AS runtime
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin bankguard
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv/bankguard

FROM runtime AS api
# LightGBM needs OpenMP, which the slim image does not include.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=api-environment /opt/venv /opt/venv
COPY configs ./configs
# The only folder where it writes: the trace of the assistant.
RUN install -d -o bankguard -g bankguard artifacts/assistant
ENV BANKGUARD_PROJECT_ROOT=/srv/bankguard \
    BANKGUARD_API__HOST=0.0.0.0 \
    BANKGUARD_LOG_FORMAT=json \
    MPLCONFIGDIR=/tmp \
    NUMBA_CACHE_DIR=/tmp
USER bankguard
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=60s --start-interval=2s --retries=3 \
    CMD ["python", "-m", "bankguard.api.health"]
CMD ["bankguard", "serve"]

FROM runtime AS app
COPY --from=app-environment /opt/venv /opt/venv
# With a known address, Streamlit does not ask an external service for the public one.
ENV HOME=/tmp \
    STREAMLIT_BROWSER_SERVER_ADDRESS=localhost \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_FILE_WATCHER_TYPE=none \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_CLIENT_TOOLBAR_MODE=viewer \
    STREAMLIT_THEME_PRIMARY_COLOR=#257de0
USER bankguard
EXPOSE 8501
HEALTHCHECK --interval=10s --timeout=5s --start-period=60s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"]
CMD ["streamlit", "run", "/opt/venv/lib/python3.12/site-packages/bankguard/app/main.py"]
