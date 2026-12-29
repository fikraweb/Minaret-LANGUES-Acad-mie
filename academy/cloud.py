"""Cloudflare-only adapters. The container has no public ingress."""

import base64
import hashlib
import json
import re
import time
from contextvars import ContextVar
from urllib.parse import unquote, urlsplit

import requests
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.files.storage import Storage


def database(dsn):
    # Accept a copied Neon URI, shell snippet, or single .env entry.
    dsn = dsn.strip()
    for prefix in ("psql ", "DATABASE_URL="):
        if dsn.startswith(prefix):
            dsn = dsn[len(prefix) :].strip()
    if len(dsn) > 1 and dsn[0] in ("'", '"') and dsn[-1] == dsn[0]:
        dsn = dsn[1:-1]
    url = urlsplit(dsn)
    if url.scheme not in ("postgres", "postgresql") or not (
        url.hostname and url.path.strip("/") and url.username and url.password
    ):
        raise ValueError("Expected a PostgreSQL connection URL")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": url.hostname,
        "PORT": url.port or 5432,
        "NAME": unquote(url.path[1:]),
        "USER": unquote(url.username),
        "PASSWORD": unquote(url.password),
        "OPTIONS": {
            "sslmode": "verify-full",
            "sslrootcert": "/etc/ssl/certs/ca-certificates.crt",
            "connect_timeout": 8,
        },
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "DISABLE_SERVER_SIDE_CURSORS": True,
    }


mail_credential = ContextVar("mail_credential", default="")


def open_mail(request, header="HTTP_X_ACADEMY_MAIL", scope_prefix=""):
    envelope = request.META.pop(header, "")
    if not envelope:
        return ""
    try:
        data = base64.b64decode(envelope, validate=True)
        key = hashlib.sha256(
            ("academy-mail-v1:" + settings.SECRET_KEY).encode()
        ).digest()
        scope = f"{scope_prefix}{request.method} {request.path}".encode()
        timestamp, token = json.loads(AESGCM(key).decrypt(data[:12], data[12:], scope))
        if abs(time.time() - timestamp) <= 120 and isinstance(token, str) and token:
            return token
    except (InvalidTag, ValueError, TypeError):
        pass
    return None


class Edge:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.META["HTTP_HOST"] = request.META.get("HTTP_X_ACADEMY_HOST", "")
        request.META["REMOTE_ADDR"] = request.META.get("HTTP_X_ACADEMY_IP", "unknown")
        request.META["HTTP_X_FORWARDED_PROTO"] = "https"
        verdict = open_mail(request, "HTTP_X_ACADEMY_FEEDBACK", "feedback ")
        request.feedback_turnstile = {}
        if verdict:
            try:
                result = json.loads(verdict)
                if (isinstance(result, dict) and isinstance(result.get("sitekey"), str)
                    and type(result.get("available")) is bool and type(result.get("verified")) is bool):
                    request.feedback_turnstile = result
            except (ValueError, TypeError):
                pass
        reset = mail_credential.set(open_mail(request))
        try:
            return self.get_response(request)
        finally:
            mail_credential.reset(reset)


class Images(Storage):
    def exists(self, name):
        # Every upload has a new random UUID assigned during re-encoding.
        return False

    def url(self, name):
        return "/media/" + name

    def _save(self, name, content):
        if not re.fullmatch(r"public/[a-f0-9]{32}\.webp", name):
            raise ValueError("Invalid public image name")
        result = requests.put(
            "http://images.internal/" + name,
            data=content.read(),
            timeout=15,
            allow_redirects=False,
        )
        if result.status_code != 201:
            raise OSError("Image storage failed")
        return name
