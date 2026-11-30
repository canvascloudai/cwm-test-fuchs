# syntax=docker/dockerfile:1.7
FROM public.ecr.aws/docker/library/python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
RUN uv sync --frozen --no-dev

FROM public.ecr.aws/docker/library/python:3.13-slim
# pip is not needed at runtime (dependencies live in /app/.venv) and vendors
# libraries that scanners flag; remove it to shrink the attack surface.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip && rm -rf /root/.cache \
    && useradd --system --uid 10001 --no-create-home adpilot
WORKDIR /app
COPY --from=build --chown=adpilot:adpilot /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER adpilot
EXPOSE 8000
CMD ["uvicorn", "--factory", "adpilot.main_api:app", "--host", "0.0.0.0", "--port", "8000"]
