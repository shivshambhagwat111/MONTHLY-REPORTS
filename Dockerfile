FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    LONGTAIL_DATA_DIR=/data TRUST_PROXY=1 HTTPS_ONLY=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && mkdir -p /data && chown app /data
VOLUME /data
EXPOSE 8000
# ONE worker (the data files are guarded by an in-process lock); threads serve several people at once.
# Long timeout: reading three ~25 MB raw exports takes a few seconds.
# Start as root only to hand a freshly mounted disk (/data) to the unprivileged user, then run the site as that user.
CMD ["sh", "-c", "chown -R app /data && exec runuser -u app -- gunicorn app:app --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 --timeout 300"]
