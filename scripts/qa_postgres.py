"""Run isolated PostgreSQL tests and a synthetic cold-backup restore rehearsal.

Requires initdb and pg_ctl on PATH. Run unprivileged from a disposable checkout.
No DSN or existing database directory is accepted.
"""

import os
import secrets
import shutil
import socket
import sys
from contextlib import contextmanager
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory


def main():
    if os.geteuid() == 0 or sys.flags.optimize:
        raise SystemExit("Use an unprivileged account and enable Python assertions")
    with TemporaryDirectory(prefix="minaret-qa-", dir="/tmp") as tmp:
        root = Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        env = {
            "PATH": os.environ["PATH"],
            "HOME": os.environ["HOME"],
            "DEV": "1",
            "PGHOST": "127.0.0.1",
            "PGPORT": port,
            "PGUSER": "qa",
            "PGDATABASE": "postgres",
            "PGPASSWORD": secrets.token_hex(24),
            "PYTHONUTF8": "1",
        }
        pw = root / "init.pw"
        pw.write_text(env["PGPASSWORD"])

        def call(*args):
            run(args, env=env, check=True, cwd=Path(__file__).resolve().parents[1])

        def django(*args):
            call(sys.executable, "manage.py", *args)

        @contextmanager
        def running(path):
            call(
                "pg_ctl",
                "-D",
                path,
                "-o",
                f"-h 127.0.0.1 -p {port} -c log_min_messages=fatal",
                "-w",
                "start",
            )
            try:
                yield
            finally:
                call("pg_ctl", "-D", path, "-m", "fast", "-w", "stop")

        source = root / "source"
        restored = root / "restore"
        call(
            "initdb",
            "-D",
            source,
            "-A",
            "scram-sha-256",
            "--pwfile",
            pw,
            "-U",
            "qa",
            "--locale=C",
            "-E",
            "UTF8",
        )
        pw.unlink()
        with (source / "postgresql.conf").open("a") as config:
            config.write("\nunix_socket_directories = ''\n")
        with running(source):
            django("test", "school", "--noinput")
            django("migrate", "auth", "--noinput", "--verbosity", "0")
            django("migrate", "school", "0020", "--noinput", "--verbosity", "0")
            django(
                "shell",
                "-c",
                """
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from school.test_admissions import family
from django.contrib.auth import get_user_model
a,b=family()
actor=get_user_model().objects.create_superuser('qa-restore')
old=MigrationExecutor(connection).loader.project_state([('school','0020_booking_timezone')]).apps
old.get_model('school','Admission').objects.create(trial_id=a.pk, enrollment_id=a.student.applications.get().pk,
    accepted=True,decided_by_id=actor.pk)
""",
            )
        # Plain file copy only after clean shutdown. No external tablespaces.
        shutil.copytree(source, restored, symlinks=True)
        with running(restored):
            django(
                "shell",
                "-c",
                """
from django.db import connection
with connection.cursor() as c:
    c.execute("SELECT count(*) FROM school_admission WHERE accepted")
    assert c.fetchone()==(1,)
    c.execute("SELECT count(*) FROM django_migrations WHERE app='school' AND name='0021_roster_archive'")
    assert c.fetchone()==(0,)
""",
            )
            django("migrate", "--noinput", "--verbosity", "0")
            django("migrate", "--check")
            django(
                "shell",
                "-c",
                """
from school.models import Admission, Trial, Student, Enrollment
from school.guardians import directory, children
from django.db import transaction, DatabaseError
guardian=directory().get()
assert (Student.objects.count(),Enrollment.objects.count(),Trial.objects.count())==(2,2,2)
assert Admission.objects.get().archived_at is None
assert list(children(guardian).values_list("trial__student__name",flat=True))==["Nour Demo"]
try:
    with transaction.atomic():
        Trial.objects.all().update(status='pending')
except DatabaseError as exc:
    if 'Trial used' not in str(exc):
        raise
else:
    raise AssertionError('Expected the completed trial lock')
assert Trial.objects.filter(status='completed').count()==2
print("Restored synthetic 0020, applied migrations, checked roster, siblings, trigger and rollback")
""",
            )


if __name__ == "__main__":
    main()
