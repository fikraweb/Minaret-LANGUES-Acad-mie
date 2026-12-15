import os
import django
from django.core.management import call_command
from django.db import connection

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "academy.settings")
print("Starting Django configuration", flush=True)
django.setup()
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

# Use a direct PostgreSQL connection for the session-level advisory lock.
print("Opening PostgreSQL connection", flush=True)
with connection.cursor() as cursor:
    cursor.execute("SELECT pg_advisory_lock(51503274)")
    try:
        print("Applying database migrations", flush=True)
        call_command("migrate", interactive=False, verbosity=0)
        User = get_user_model()
        if (
            os.getenv("ADMIN_PASSWORD")
            and not User.objects.filter(is_superuser=True).exists()
        ):
            print("Validating initial administrator", flush=True)
            user = User(
                username=os.environ["ADMIN_USERNAME"],
                email=os.environ["ADMIN_EMAIL"],
                is_staff=True,
                is_superuser=True,
            )
            validate_password(os.environ["ADMIN_PASSWORD"], user)
            user.set_password(os.environ["ADMIN_PASSWORD"])
            user.full_clean()
            user.save()
    finally:
        cursor.execute("SELECT pg_advisory_unlock(51503274)")
connection.close()
os.environ.pop("ADMIN_PASSWORD", None)
os.execvp(
    "gunicorn",
    [
        "gunicorn",
        "--no-control-socket",
        "--bind",
        "0.0.0.0:8000",
        "--workers",
        "2",
        "--timeout",
        "60",
        "academy.wsgi",
    ],
)
