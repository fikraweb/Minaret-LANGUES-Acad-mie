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
USER 65534:65534
EXPOSE 8000
CMD ["python","start.py"]
