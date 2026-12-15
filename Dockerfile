FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt
COPY academy academy
COPY school school
COPY templates templates
COPY assets assets
COPY manage.py cloudflare/start.py ./
RUN test -s assets/form.js && DEV=1 python manage.py collectstatic --noinput
# Build workspaces may supply root-only files. Keep code read-only at runtime.
RUN chmod -R a+rX,go-w /app
USER 65534:65534
RUN test -r start.py && test -r staticfiles/form.js && DEV=1 python manage.py check
EXPOSE 8000
CMD ["python","start.py"]
