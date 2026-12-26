FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NESE_DATABASE_PATH=/app/data/nese.sqlite3

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m pip install --no-cache-dir . \
    && groupadd --system --gid 10001 nese \
    && useradd --system --uid 10001 --gid nese --home-dir /nonexistent --shell /usr/sbin/nologin nese \
    && mkdir -p /app/data \
    && chown -R nese:nese /app

USER 10001:10001
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=2).read()" || exit 1

ENTRYPOINT ["nese"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8765"]
