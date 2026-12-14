FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=3000
WORKDIR /srv/dinesphere

RUN groupadd --system --gid 10001 dinesphere \
    && useradd --system --uid 10001 --gid dinesphere --home-dir /nonexistent --shell /usr/sbin/nologin dinesphere
COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY --chown=dinesphere:dinesphere app ./app
COPY --chown=dinesphere:dinesphere config.py wsgi.py ./
COPY --chown=dinesphere:dinesphere migrations ./migrations
COPY --chown=dinesphere:dinesphere scripts/container-entrypoint.sh ./scripts/container-entrypoint.sh
RUN chmod 0555 ./scripts/container-entrypoint.sh \
    && python -m compileall -q app config.py wsgi.py \
    && mkdir -p /tmp/dinesphere && chown dinesphere:dinesphere /tmp/dinesphere
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os; from urllib.request import urlopen; urlopen('http://127.0.0.1:' + os.getenv('PORT', '3000') + '/healthz', timeout=3)" || exit 1
ENTRYPOINT ["/srv/dinesphere/scripts/container-entrypoint.sh"]
CMD ["sh", "-c", "exec gunicorn --bind=0.0.0.0:${PORT:-3000} --workers=2 --threads=4 --timeout=45 --graceful-timeout=15 --max-requests=1200 --max-requests-jitter=150 --access-logfile=- --error-logfile=- wsgi:app"]
