FROM python:3.13-slim
LABEL org.opencontainers.image.title=nfl-etl \
      org.opencontainers.image.description="ETL pipeline: NFL play-by-play -> per-team offensive efficiency summary" \
      org.opencontainers.image.source=https://github.com/Aadi-Shah10/ds2022-Deliverable_1 \
      org.opencontainers.image.version=1.0.0 \
      org.opencontainers.image.licenses=MIT

# uv installs the exact dependency versions pinned in uv.lock
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /bin/uv
RUN useradd --create-home app
WORKDIR /app

# Dependencies first so this layer is cached when only the code changes.
# Dev dependencies (pytest) are included so the tests can run in the container.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-cache

COPY src/ ./src/
COPY tests/ ./tests/
COPY data/sample/ ./data/sample/
COPY data/expected/ ./data/expected/

ENV PATH=/app/.venv/bin:${PATH} PYTHONPATH=/app/src
RUN mkdir -p /app/output && chown app:app /app/output
USER app

# Default: run the pipeline on the bundled sample, writing to /app/output
# (mount a host folder there to keep the results).
CMD ["python", "-m", "nfl_etl.pipeline"]
