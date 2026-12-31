FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt
COPY academy academy
COPY school school
COPY templates templates
COPY assets assets
COPY manage.py cloudflare/start.py ./
RUN test -s assets/form.js && BUILD_STATIC=1 DEV=1 python manage.py collectstatic --noinput
# Build workspaces may supply root-only files. Keep code read-only at runtime.
RUN chmod -R a+rX,go-w /app
USER 65534:65534
RUN test -r start.py && test -r staticfiles/form.js && DEV=1 python manage.py check
EXPOSE 8000
CMD ["gunicorn","--no-control-socket","--bind","0.0.0.0:8000","--workers","1","--threads","4","--timeout","120","start:application"]
