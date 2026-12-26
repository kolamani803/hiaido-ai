FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services ./services
COPY packages ./packages
COPY prototypes ./prototypes
COPY database ./database
COPY docker ./docker

RUN uv sync --frozen --no-dev --all-packages \
  && chmod +x docker/preview-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["./docker/preview-entrypoint.sh"]
