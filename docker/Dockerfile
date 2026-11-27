# Optional: run the app in a container (not needed for development).
# Build from the repo root:  docker build -f docker/Dockerfile -t smart-campus .
# Run:                       docker run --rm -p 8000:8000 smart-campus
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

# Install dependencies first (cached layer), then copy the code.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev

COPY app ./app

ENV APP_ENV=production HOST=0.0.0.0 PORT=8000
EXPOSE 8000
RUN useradd --create-home appuser && mkdir -p /app/data && chown appuser /app/data
USER appuser
CMD ["python", "-m", "app"]
