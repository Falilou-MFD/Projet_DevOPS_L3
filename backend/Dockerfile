# -------------------------
# Étape 1 - Dépendances Python
# -------------------------
FROM python:3.11-slim-bookworm AS builder

WORKDIR /app

COPY requirements.txt /app/
RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

# -------------------------
# Étape 2 - Image finale non privilégiée
# -------------------------
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --chown=10001:10001 . /app/
RUN chmod +x /app/entrypoint.sh

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=3)" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-", "--error-logfile", "-", "backend.wsgi:application"]
