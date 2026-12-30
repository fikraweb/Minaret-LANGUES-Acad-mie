import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, connection, connections, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Admission, Enrollment, History, Identity, Notification, Parent, RefusalReceipt,
    Registration, Student, Trial,
)
from .pupil_office import queue
from .test_admissions import ACCEPT, family, url


def refusal(trial):
    return reverse("pupil_refuse", args=[trial.pk])


def confirmation(client, trial):
    page = client.get(refusal(trial))
    return {"preview": page.context["preview"], "number": trial.pk, "confirm": "yes"}


class PupilOffice(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser("demo-admin")
        self.client.force_login(self.user)
        self.a, self.b = family()
        self.record = self.a.parent.registration
        self.entry = self.a.student.applications.get()
        self.profile = reverse("pupil_profile", args=[self.entry.pk])
        self.waiting = reverse("pupil_queue", args=["waiting"])

    def test_state_machine(self):
        pupil = Student.objects.create(name="Zahra", birth=date(2017, 4, 8))
        entry = Enrollment.objects.create(student=pupil, request=self.record, language="ar")
        trial = Trial.objects.create(student=pupil, parent=self.a.parent)
        self.record.status = "accepted"
        self.record.save()
        self.assertEqual(list(queue("new")), [entry])
        self.assertEqual(queue("waiting").count(), 2)
        trial.start = timezone.now()
        for status in ("pending", "pending", "cancelled", "pending", "scheduled", "completed"):
            if status == "scheduled":
                entry.identity_status = "verified"
                entry.save()
                trial.verified = True
                trial.meet = self.a.meet
                trial.teacher = self.a.teacher
            trial.start += timedelta(days=1)
            trial.end = trial.start + timedelta(hours=1)
            trial.status = status
            trial.save()
            self.assertEqual(queue("new").filter(pk=entry.pk).count(), int(status not in ("scheduled", "completed")))
            self.assertEqual(queue("waiting").filter(pk=entry.pk).count(), int(status in ("scheduled", "completed")))
            page = self.client.get(reverse("pupil_profile", args=[entry.pk]))
            self.assertEqual(url(trial) in page.content.decode(), status == "completed")
            self.assertEqual(refusal(trial) in page.content.decode(), status in ("scheduled", "completed"))
            if status not in ("scheduled", "completed"):
                self.assertEqual(self.client.get(refusal(trial)).status_code, 403)
        self.client.post(url(trial), ACCEPT)
        self.client.post(url(trial), ACCEPT)
        self.assertEqual(Admission.objects.filter(accepted=True).count(), 1)
        self.assertEqual(queue("new").count(), 0)
        self.assertEqual(queue("waiting").count(), 2)
        self.assertEqual(self.client.get(refusal(trial)).status_code, 403)
        self.assertEqual([c[1] for c in self.client.get("/admin/").context["cards"][:3]], [0, 2, 1])

    def scheduled(self):
        child = Student.objects.create(name="Demo Absence", birth=date(2016, 2, 8))
        entry = Enrollment.objects.create(student=child, request=self.record,
                                          language="fr", identity_status="verified")
        trial = Trial.objects.create(student=child, parent=self.a.parent, teacher=self.a.teacher,
                                     verified=True, status="scheduled", meet=self.a.meet,
                                     start=self.a.start, end=self.a.end)
        return entry, trial

    def test_absence_refusal_preserves_siblings(self):
        entry, trial = self.scheduled()
        self.assertTrue(queue("waiting").filter(pk=entry.pk).exists())
        self.assertFalse(queue("new").filter(pk=entry.pk).exists())
        page = self.client.get(reverse("pupil_profile", args=[entry.pk]))
        self.assertContains(page, refusal(trial))
        self.assertNotContains(page, url(trial))
        self.assertContains(page, 'href="tel:+212600000001"')
        self.assertContains(page, 'href="mailto:demo@example.org"')
        self.client.post(url(trial), ACCEPT)
        self.assertFalse(Admission.objects.exists())
        form = confirmation(self.client, trial)
        self.assertEqual(self.client.post(refusal(trial), form).status_code, 302)
        self.assertFalse(Student.objects.filter(pk=trial.student_id).exists())
        self.assertEqual(set(self.record.pupils.values_list("student_id", flat=True)),
                         {self.a.student_id, self.b.student_id})
        self.assertEqual(self.a.history.count() + self.b.history.count(), 2)
        self.assertEqual(Parent.objects.get(), self.a.parent)
        self.assertFalse(RefusalReceipt.objects.get().pending_delete)
        self.assertEqual(self.client.post(refusal(trial), form).status_code, 404)

    def test_recheck_confirmation_and_contact(self):
        entry, trial = self.scheduled()
        form = confirmation(self.client, trial)
        for state, verified in (("pending", True), ("cancelled", True), ("scheduled", False)):
            Trial.objects.filter(pk=trial.pk).update(status=state, verified=verified)
            self.assertTrue(queue("new").filter(pk=entry.pk).exists())
            self.assertEqual(self.client.post(refusal(trial), form).status_code, 403)
        Trial.objects.filter(pk=trial.pk).update(verified=True)
        entry.identity_status = "legacy"
        entry.save()
        self.assertTrue(queue("new").filter(pk=entry.pk).exists())
        self.assertEqual(self.client.get(refusal(trial)).status_code, 403)
        entry.identity_status = "verified"
        entry.save()
        parent = self.a.parent
        Parent.objects.filter(pk=parent.pk).update(email=" ", whatsapp="")
        self.assertTrue(queue("new").filter(pk=entry.pk).exists())
        self.assertEqual(self.client.get(refusal(trial)).status_code, 403)
        Parent.objects.filter(pk=parent.pk).update(whatsapp=parent.whatsapp)
        self.assertTrue(queue("waiting").filter(pk=entry.pk).exists())
        form = confirmation(self.client, trial)
        trial.status = "completed"
        trial.save()
        self.assertEqual(self.client.post(refusal(trial), form).status_code, 403)
        self.assertFalse(RefusalReceipt.objects.exists())

    def test_filter_and_role(self):
        page = self.client.get(self.waiting, {"q": "Nour", "program": self.entry.choices.get().level.program_id})
        self.assertContains(page, "Nour Demo")
        self.assertNotContains(page, "Sami Demo")
        self.assertNotContains(page, self.a.parent.email)
        self.assertContains(self.client.get(self.profile), self.a.parent.email)
        staff = get_user_model().objects.create_user("operator", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="view_contact"))
        self.client.force_login(staff)
        home = self.client.get("/admin/")
        self.assertNotContains(home, self.waiting)
        self.assertNotContains(home, "/admin/compose/")
        self.assertContains(home, "/admin/school/contact/")
        for route in (self.waiting, self.profile, refusal(self.a)):
            self.assertEqual(self.client.get(route).status_code, 403)
        staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="school").exclude(
            codename="purge_refused_pupil"))
        self.assertContains(self.client.get(self.profile), url(self.a))
        self.assertNotContains(self.client.get(self.profile), refusal(self.a))
        self.assertEqual(self.client.post(refusal(self.a), {}).status_code, 403)

    def test_refusal_scope_and_guard(self):
        Identity.objects.create(student=self.a.student, key="only-first")
        Notification.objects.create(trial=self.a)
        shared = Notification.objects.create(request=self.record)
        student_id = self.a.student_id
        self.client.post(url(self.a), dict(ACCEPT, outcome="refuse"))
        self.assertFalse(Admission.objects.exists())
        body = confirmation(self.client, self.a)
        self.assertFalse(RefusalReceipt.objects.exists())
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(csrf.post(refusal(self.a), body).status_code, 403)
        with patch("django.core.signing.time.time", return_value=timezone.now().timestamp() + 610):
            self.assertEqual(self.client.post(refusal(self.a), body).status_code, 403)
        for data in ({}, dict(body, number="0"), dict(body, confirm=""), dict(body, preview="forged")):
            self.assertEqual(self.client.post(refusal(self.a), data).status_code, 403)
        self.assertEqual(self.client.post(refusal(self.b), body).status_code, 403)
        self.assertEqual(self.client.post(refusal(self.a), body).status_code, 302)
        self.assertFalse(Student.objects.filter(pk=student_id).exists())
        self.assertFalse(Identity.objects.exists())
        self.assertFalse(History.objects.filter(trial_id=self.a.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=shared.pk).exists())
        self.assertEqual(self.record.pupils.get().student, self.b.student)
        self.assertTrue(Parent.objects.filter(pk=self.a.parent_id).exists())
        self.assertEqual(self.b.history.count(), 1)
        self.assertEqual(self.client.post(refusal(self.a), body).status_code, 404)
        self.assertEqual(RefusalReceipt.objects.get().operator_number, self.user.pk)
        self.assertFalse(RefusalReceipt.objects.get().pending_delete)
        RefusalReceipt.objects.create(trial_number=self.b.pk, pupil_number=self.b.student_id,
                                      operator_number=self.user.pk)
        with self.assertRaises(DatabaseError), transaction.atomic():
            Trial.objects.filter(pk=self.b.pk).delete()

    def test_ambiguous_legacy_and_changed_scope(self):
        body = confirmation(self.client, self.a)
        Notification.objects.create(trial=self.a)
        self.assertEqual(self.client.post(refusal(self.a), body).status_code, 403)
        shared = Notification.objects.create(trial=self.a, request=self.record)
        self.assertRedirects(self.client.get(refusal(self.a)), self.profile)
        shared.delete()
        second = Registration.objects.create(parent=Parent.objects.create(name="Other", timezone="UTC"))
        Enrollment.objects.create(student=self.a.student, request=second)
        self.assertEqual(queue("waiting").count(), 2)
        self.assertEqual(queue("new").count(), 0)
        self.assertRedirects(self.client.get(refusal(self.a)), self.profile)
        self.entry.identity_status = "legacy"
        self.entry.save()
        self.assertEqual(self.client.get(refusal(self.a)).status_code, 403)
        self.assertFalse(RefusalReceipt.objects.exists())

    def test_mailbox_and_active_teacher_filters(self):
        from .models import Contact, Teacher

        Teacher.objects.create(fr="Former mentor", active=False)
        Contact.objects.create(kind="note", name="Note fixture", email="note@example.invalid")
        Contact.objects.create(kind="complaint", name="Complaint fixture", email="case@example.invalid")
        home = self.client.get("/admin/")
        self.assertContains(home, "teacher/?active__exact=1")
        self.assertContains(home, "contact/?kind__exact=note")
        teachers = self.client.get("/admin/school/teacher/?active__exact=1")
        self.assertNotContains(teachers, "Former mentor")
        self.assertContains(teachers, "Amal")
        notes = self.client.get("/admin/school/contact/?kind__exact=note")
        self.assertContains(notes, "Note fixture")
        self.assertNotContains(notes, "Complaint fixture")

    def test_no_contact_and_existing_refusal(self):
        parent = self.a.parent
        parent.email = parent.whatsapp = ""
        parent.save()
        self.assertEqual(queue("waiting").count(), 0)
        self.assertEqual(queue("new").count(), 2)
        Admission.objects.create(trial=self.a, enrollment=self.entry, accepted=False, decided_by=self.user)
        self.assertEqual(queue("new").count(), 1)
        self.assertEqual(self.client.get(refusal(self.a)).status_code, 403)
        self.assertContains(self.client.get(self.profile), "Refusé")

    def test_rollback(self):
        body = confirmation(self.client, self.a)
        with patch.object(Student, "delete", side_effect=PermissionDenied):
            self.assertEqual(self.client.post(refusal(self.a), body).status_code, 403)
        self.assertFalse(RefusalReceipt.objects.exists())
        self.assertEqual(self.record.pupils.count(), 2)

    def test_standard_password_flow(self):
        old, new = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        self.user.set_password(old)
        self.user.save()
        self.client.force_login(self.user)
        path = reverse("admin:password_change")
        self.assertContains(self.client.get("/admin/"), path)
        form = {"new_password1": new, "new_password2": new}
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(csrf.post(path, dict(form, old_password=old)).status_code, 403)
        self.assertEqual(self.client.post(path, dict(form, old_password="wrong")).status_code, 200)
        self.assertEqual(self.client.post(path, dict(old_password=old, new_password1="1", new_password2="1")).status_code, 200)
        self.assertRedirects(self.client.post(path, dict(form, old_password=old)), reverse("admin:password_change_done"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new))
        self.assertFalse(self.user.check_password(old))


@skipUnless(connection.vendor == "postgresql", "Requires row locks")
class RefusalRace(TransactionTestCase):
    def test_accept_or_remove_once(self):
        a, b = family()
        clients = [Client(), Client()]
        for i, client in enumerate(clients):
            client.force_login(get_user_model().objects.create_superuser(f"user{i}"))
        form = confirmation(clients[1], a)
        barrier = Barrier(2)

        def send(i):
            try:
                barrier.wait(timeout=8)
                return clients[i].post((url(a), refusal(a))[i], (ACCEPT, form)[i]).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(send, (0, 1)))
        self.assertIn(302, codes)
        self.assertEqual(Admission.objects.count() + RefusalReceipt.objects.count(), 1)
        self.assertEqual(Admission.objects.exists(), Student.objects.filter(pk=a.student_id).exists())
        self.assertTrue(Trial.objects.filter(pk=b.pk).exists())
