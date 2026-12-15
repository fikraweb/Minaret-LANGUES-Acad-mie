"""Bind HTTP before remote database initialization. One threaded worker per container."""

import os
import threading
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "academy.settings")
_lock = threading.Lock()
_app = None
_retry = 0
_failure = "BOOT"


def initialize():
    from django.core.wsgi import get_wsgi_application
    from django.core.management import call_command
    from django.db import connection
    from django.core.exceptions import ValidationError

    global _failure
    _failure = "CONFIG"
    django_app = get_wsgi_application()
    from django.contrib.auth import get_user_model
    from django.contrib.auth.password_validation import validate_password

    _failure = "DB-CONNECT"
    try:
        with connection.cursor() as cursor:
            _failure = "DB-LOCK"
            cursor.execute("SELECT pg_try_advisory_lock(51503274)")
            if not cursor.fetchone()[0]:
                raise RuntimeError("Migration already running")
        # Closing the direct connection releases the session lock, even on error.
        _failure = "DB-MIGRATE"
        call_command("migrate", interactive=False, verbosity=0)
        _failure = "ADMIN"
        User = get_user_model()
        password = os.getenv("ADMIN_PASSWORD")
        if password and not User.objects.filter(is_superuser=True).exists():
            user = User(
                username=os.getenv("ADMIN_USERNAME", "").strip(),
                email=os.getenv("ADMIN_EMAIL", "").strip(),
                is_staff=True,
                is_superuser=True,
            )
            try:
                if not user.email:
                    raise ValidationError("Missing administrator email")
                validate_password(password, user)
                user.set_password(password)
                user.full_clean()
            except ValidationError:
                _failure = "ADMIN-INVALID"
                raise
            user.save()
        os.environ.pop("ADMIN_PASSWORD", None)
        return django_app
    finally:
        connection.close()


def application(environ, start_response):
    global _app, _failure, _retry
    if _app is None:
        with _lock:
            if _app is None and time.monotonic() >= _retry:
                try:
                    _app = initialize()
                except Exception as exc:
                    # Do not expose URLs, credentials or traceback details.
                    if _failure == "DB-CONNECT":
                        message = str(exc).lower()
                        for marker, code in [
                            ("password authentication", "DB-AUTH"),
                            ("certificate verify", "DB-TLS"),
                            ("could not translate", "DB-DNS"),
                            ("failed to resolve", "DB-DNS"),
                            ("timeout", "DB-TIMEOUT"),
                        ]:
                            if marker in message:
                                _failure = code
                                break
                    print("Startup failed", _failure, type(exc).__name__, flush=True)
                    _retry = time.monotonic() + 10
            if _app is None:
                start_response(
                    "503 Service Unavailable",
                    [
                        ("Content-Type", "text/plain; charset=utf-8"),
                        ("Cache-Control", "no-store"),
                        ("Retry-After", "10"),
                    ],
                )
                return [
                    f"Minaret — Service temporairement indisponible ({_failure})".encode()
                ]
    return _app(environ, start_response)
