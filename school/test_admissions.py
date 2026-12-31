from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from .models import (
    Admission,
    Choice,
    Enrollment,
    LessonSlot,
    Parent,
    Program,
    Registration,
    Student,
    Teacher,
    Trial,
)


def family(status="completed"):
    parent = Parent.objects.create(name="Parent Demo", email="demo@example.org",
        whatsapp="+212600000001", country="MA", timezone="Africa/Casablanca", language="fr")
    record = Registration.objects.create(parent=parent, days="1", hours="10")
    teacher = Teacher.objects.create(ar="أمل", fr="Amal", en="Amal")
    start = timezone.now() - timedelta(days=2)
    trials = []
    for name in ("Nour Demo", "Sami Demo"):
        pupil = Student.objects.create(name=name, birth=date(2016, 1, 1))
        entry = Enrollment.objects.create(student=pupil, request=record,
            identity_status="verified", language="fr")
        program = Program.objects.first()
        if program:
            Choice.objects.create(enrollment=entry, level=program.levels.first())
        trials.append(Trial.objects.create(student=pupil, parent=parent, verified=True,
            teacher=teacher, start=start, end=start + timedelta(hours=1),
            meet="https://meet.google.com/abc-defg-hij", status=status))
    return trials


def url(trial):
    return f"/admin/school/trial/{trial.pk}/decide/"


ACCEPT = {"confirm": "on", "outcome": "accept", "reason": "private review"}
LIST = "/admin/school/admission/"


class Admissions(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_superuser("manager")
        self.client.force_login(self.actor)
        self.first, self.second = family()

    def test_siblings_audit_and_replay(self):
        trial = self.first
        self.assertContains(self.client.get(f"/admin/school/trial/{trial.pk}/change/"), url(trial))
        self.assertContains(self.client.get(url(trial)), "Nour Demo")
        self.client.post(url(trial), {"outcome": "accept"})
        self.assertFalse(Admission.objects.exists())
        self.client.post(url(trial), ACCEPT)
        self.client.post(url(trial), dict(ACCEPT, outcome="refuse"))
        # Existing historical refusals remain readable and cannot be promoted.
        Admission.objects.create(trial=self.second, enrollment=self.second.student.applications.get(),
                                 decided_by=self.actor, accepted=False, reason="private review")
        decision = Admission.objects.get(accepted=True)
        self.assertEqual(decision.trial, trial)
        self.assertEqual(decision.decided_by, self.actor)
        self.assertEqual(decision.enrollment.request.status, "new")
        self.assertEqual(trial.history.count(), 1)
        self.assertContains(self.client.get("/admin/school/trial/?status__exact=completed"), "Refusé")
        self.assertContains(self.client.get(f"/admin/school/trial/{self.second.pk}/change/"), "private review")
        page = self.client.get(LIST)
        self.assertContains(page, "Nour Demo")
        for value in ("Sami Demo", "demo@example.org", "private review", "+212600000001"):
            self.assertNotContains(page, value)
        self.assertContains(page, "À définir")
        rejected = Admission.objects.get(accepted=False)
        self.assertEqual(self.client.get(f"{LIST}{rejected.pk}/change/").status_code, 302)
        self.assertContains(self.client.get(f"{LIST}{decision.pk}/change/"), "demo@example.org")
        self.assertNotContains(self.client.get(LIST + "?q=Sami"), "Nour Demo")
        self.client.cookies["minaret_admin_language"] = "ar"
        self.assertContains(self.client.get(LIST), "لم يحدد بعد")

    def test_invalid_sources(self):
        entry = self.first.student.applications.get()
        for state in ("legacy", "pending"):
            entry.identity_status = state
            entry.save()
            self.client.post(url(self.first), ACCEPT)
        other = Parent.objects.create(name="Other", timezone="UTC")
        another = Registration.objects.create(parent=other)
        Enrollment.objects.create(request=another, student=self.first.student, identity_status="verified")
        self.client.post(url(self.first), ACCEPT)
        trial = Trial.objects.create(parent=other, student=Student.objects.create(
            name="New", birth=date(2015, 1, 1)))
        Enrollment.objects.create(student=trial.student, request=another, identity_status="verified")
        self.client.post(url(trial), ACCEPT)
        self.assertFalse(Admission.objects.exists())

    def test_permissions_and_csrf(self):
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.actor)
        self.assertEqual(csrf.post(url(self.first), ACCEPT).status_code, 403)
        staff = get_user_model().objects.create_user("clerk", is_staff=True)
        staff.user_permissions.add(*Permission.objects.filter(codename__in=[
            "view_trial", "change_trial", "view_admission", "view_registration",
            "view_parent", "view_student", "view_enrollment", "view_choice",
            "view_teacher", "view_program",
        ]))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(LIST).status_code, 403)
        self.assertEqual(self.client.get(
            "/admin/school/trial/?status__exact=completed&admission__isnull=True"
        ).status_code, 400)
        staff.user_permissions.add(Permission.objects.get(codename="view_history"))
        self.assertEqual(self.client.get(LIST).status_code, 200)
        self.assertEqual(self.client.post(url(self.first), ACCEPT).status_code, 403)
        self.assertFalse(Admission.objects.exists())
        staff.user_permissions.add(Permission.objects.get(codename="decide_admission"))
        self.client.post(url(self.first), ACCEPT)
        decision = Admission.objects.get()
        self.assertEqual(self.client.post(f"{LIST}{decision.pk}/change/", {"notes": "x"}).status_code, 403)

    def test_confirmed_schedule(self):
        self.client.post(url(self.first), ACCEPT)
        decision = Admission.objects.get()
        program = Program.objects.first()
        data = {"slots-TOTAL_FORMS": 1, "slots-INITIAL_FORMS": 0,
                "slots-MIN_NUM_FORMS": 0, "slots-MAX_NUM_FORMS": 1000,
                "slots-0-program": program.pk, "slots-0-teacher": self.first.teacher_id,
                "slots-0-day": 2, "slots-0-start": "15:30", "slots-0-timezone": "Invalid/Zone",
                "accepted": "0", "notes": "Confirmed", "_save": "1"}
        path = f"{LIST}{decision.pk}/change/"
        self.client.post(path, data)
        self.assertFalse(LessonSlot.objects.exists())
        data["slots-0-timezone"] = "Europe/Paris"
        self.assertEqual(self.client.post(path, data).status_code, 302)
        decision.refresh_from_db()
        self.assertTrue(decision.accepted)
        self.assertEqual(self.first.history.count(), 1)
        for query in (f"enrollment__choices__level__program__id__exact={program.pk}",
                      f"slots__program__id__exact={program.pk}",
                      f"slots__teacher__id__exact={self.first.teacher_id}",
                      f"decided_at__year={decision.decided_at.year}"):
            self.assertContains(self.client.get(LIST + "?" + query), "15:30 · Europe/Paris")


@skipUnless(connection.vendor == "postgresql", "Row locking requires PostgreSQL")
class AdmissionRace(TransactionTestCase):
    def test_conflicting_decisions(self):
        first, _ = family()
        barrier = Barrier(2)
        clients = [Client(), Client()]
        for i, client in enumerate(clients):
            client.force_login(get_user_model().objects.create_superuser(f"manager{i}"))

        def submit(i):
            try:
                barrier.wait(timeout=10)
                return clients[i].post(url(first), ACCEPT).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(submit, range(2))), [302, 302])
        decision = Admission.objects.get()
        self.assertTrue(decision.accepted)
