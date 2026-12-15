"""Bind HTTP before remote database initialization. One threaded worker per container."""

import os
import threading
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "academy.settings")
_lock = threading.Lock()
_app = None
_retry = 0
_failure = "BOOT"
_admin_error = None


def bootstrap_admin():
    """Return only a non-sensitive field code. Never reset an existing account."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    User = get_user_model()
    password = os.getenv("ADMIN_PASSWORD", "")
    if User.objects.filter(is_superuser=True).exists():
        return None
    username = os.getenv("ADMIN_USERNAME", "").strip()
    email = os.getenv("ADMIN_EMAIL", "").strip()
    if not username:
        return "ADMIN-USERNAME-MISSING"
    if not email:
        return "ADMIN-EMAIL-MISSING"
    if not password:
        return "ADMIN-PASSWORD-MISSING"

    user = User(username=username, email=email, is_staff=True, is_superuser=True)
    try:
        user.full_clean(exclude=["password"])
    except ValidationError as error:
        if "username" in error.error_dict:
            if any(e.code == "unique" for e in error.error_dict["username"]):
                return "ADMIN-USERNAME-TAKEN"
            return "ADMIN-USERNAME-FORMAT"
        if "email" in error.error_dict:
            return "ADMIN-EMAIL-FORMAT"
        return "ADMIN-PROFILE"
    try:
        validate_password(password, user)
    except ValidationError as error:
        return {
            "password_too_short": "ADMIN-PASSWORD-SHORT",
            "password_too_similar": "ADMIN-PASSWORD-SIMILAR",
            "password_too_common": "ADMIN-PASSWORD-COMMON",
            "password_entirely_numeric": "ADMIN-PASSWORD-NUMERIC",
        }.get(error.error_list[0].code, "ADMIN-PASSWORD-FORMAT")
    user.set_password(password)
    user.save()
    return None


def initialize():
    from django.core.wsgi import get_wsgi_application
    from django.core.management import call_command
    from django.db import connection

    global _failure, _admin_error
    _failure = "CONFIG"
    django_app = get_wsgi_application()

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
        _admin_error = bootstrap_admin()
        os.environ.pop("ADMIN_PASSWORD", None)
        if _admin_error:
            print("Administrator setup pending", _admin_error, flush=True)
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
    path = environ.get("PATH_INFO", "")
    if _admin_error and (path == "/admin" or path.startswith("/admin/")):
        start_response(
            "503 Service Unavailable",
            [
                ("Content-Type", "text/plain; charset=utf-8"),
                ("Cache-Control", "no-store"),
            ],
        )
        return [
            f"Minaret — Configuration administrateur requise ({_admin_error})".encode()
        ]
    return _app(environ, start_response)
