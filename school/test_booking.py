from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone as dt_timezone
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from django.core.exceptions import ValidationError
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, parse_qs
from .booking import parse_appointment, appointment_label, whatsapp_notice

from .models import Admission, Enrollment, Notification, Student, Trial
from .pupil_office import queue
from .test_admissions import ACCEPT, family, url
from .test_pupil_office import confirmation, refusal


def setup_case(case):
    case.actor = get_user_model().objects.create_superuser("scheduler")
    case.client.force_login(case.actor)
    case.a, case.b = family()
    pupil = Student.objects.create(name="Rim Demo", birth=date(2017, 2, 1))
    case.entry = Enrollment.objects.create(
        student=pupil, request=case.a.parent.registration, language="fr"
    )
    case.trial = Trial.objects.create(student=pupil, parent=case.a.parent)
    case.profile = reverse("pupil_profile", args=[case.entry.pk])
    case.path = reverse("pupil_book", args=[case.entry.pk])
    appointment = (timezone.now() + timedelta(days=7)).astimezone(ZoneInfo(case.a.parent.timezone))
    case.data = {"check": case.client.get(case.profile).context["check"], "date": appointment.strftime("%Y-%m-%d"), "time": "14:00", "confirm_identity": "on"}


class Booking(TestCase):
    def setUp(self):
        setup_case(self)

    def schedule(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(
                self.client.post(self.path, self.data), "/admin/pupils/waiting/"
            )
        return Notification.objects.get(trial=self.trial)

    @patch("school.delivery.mail_token", return_value="synthetic")
    @patch("school.delivery.requests.post")
    def test_schedule_accept(self, send, token):
        send.return_value.status_code = 200
        send.return_value.json.return_value = {"id": "fake"}
        notice = self.schedule()
        self.assertEqual(notice.state, "Envoyé")
        self.client.post(self.path, self.data)
        self.client.post(reverse("pupil_retry", args=[notice.pk]))
        send.assert_called_once()
        payload = send.call_args.kwargs["json"]
        self.assertEqual(payload["to"], ["demo@example.org"])
        self.assertIn("Rim Demo", payload["text"])
        self.assertNotIn("Sami Demo", payload["text"])
        self.assertFalse(queue("new").exists())
        self.assertEqual(queue("waiting").count(), 3)
        self.trial.refresh_from_db()
        self.assertEqual(self.trial.start.astimezone(ZoneInfo("Africa/Casablanca")).strftime("%H:%M"), "14:00")
        self.assertEqual(self.trial.booking_timezone, "Africa/Casablanca")
        self.assertEqual(self.trial.end - self.trial.start, timedelta(hours=1))
        label = appointment_label(self.trial)
        self.assertIn(label["date"], payload["text"])
        self.assertIn(label["time"], payload["html"])
        link = whatsapp_notice(self.trial)
        self.assertEqual(urlparse(link).netloc, "wa.me")
        self.assertEqual(urlparse(link).path, "/212600000001")
        self.assertIn(label["date"], parse_qs(urlparse(link).query)["text"][0])
        self.assertTrue(self.trial.confirmed)
        self.assertRedirects(
            self.client.post(url(self.trial), dict(ACCEPT, queue="1")),
            "/admin/school/admission/",
        )
        self.client.post(url(self.trial), ACCEPT)
        self.assertEqual(Admission.objects.get().enrollment, self.entry)
        self.assertEqual(queue("waiting").count(), 2)

    @patch("school.delivery.mail_token", return_value="")
    def test_no_transport_and_refuse(self, token):
        notice = self.schedule()
        self.assertEqual(notice.state, "Configuration requise")
        self.client.post(refusal(self.trial), confirmation(self.client, self.trial))
        self.assertFalse(Student.objects.filter(pk=self.entry.student_id).exists())
        self.assertEqual(self.a.parent.registration.pupils.count(), 2)
        self.assertFalse(Notification.objects.filter(pk=notice.pk).exists())

    @patch("school.delivery.mail_token", return_value="synthetic")
    @patch("school.delivery.send_email", side_effect=[requests.Timeout(), None])
    def test_retry(self, send, token):
        notice = self.schedule()
        self.assertEqual(notice.state, "À réessayer")
        path = reverse("pupil_retry", args=[notice.pk])
        self.client.post(path)
        self.client.post(path)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args_list[0], send.call_args_list[1])

    @patch("school.delivery.mail_token", return_value="")
    def test_expired(self, token):
        notice = self.schedule()
        with patch("school.booking.timedelta", return_value=timedelta(0)):
            self.client.post(reverse("pupil_retry", args=[notice.pk]))
        notice.refresh_from_db()
        self.assertEqual(notice.state, "À contrôler")

    def test_ambiguous(self):
        Student.objects.create(
            name=self.entry.student.name, birth=self.entry.student.birth
        )
        self.assertFalse(self.client.get(self.profile).context["check"])
        self.assertEqual(self.client.post(self.path, self.data).status_code, 403)
        self.assertFalse(Notification.objects.exists())

    @patch("school.delivery.mail_token", return_value="")
    def test_legacy_with_explicit_identity_check(self, token):
        self.entry.identity_status = "legacy"
        self.entry.save(update_fields=["identity_status", "updated"])
        self.data["check"] = self.client.get(self.profile).context["check"]
        self.assertTrue(self.data["check"])
        self.assertEqual(self.client.post(self.path, dict(self.data, confirm_identity="")).status_code, 403)
        self.schedule()
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.identity_status, "verified")

    @patch("school.delivery.mail_token", return_value="")
    def test_invalid_appointment_keeps_new(self, token):
        self.client.post(self.path, dict(self.data, date="2001-01-01"))
        self.assertTrue(queue("new").filter(pk=self.entry.pk).exists())
        self.assertFalse(Notification.objects.filter(trial=self.trial).exists())

    def test_local_time_and_dst(self):
        now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        v = parse_appointment("2026-06-01", "14:00", "America/New_York", now=now)
        self.assertEqual(v, datetime(2026, 6, 1, 18, tzinfo=dt_timezone.utc))
        for d,t in [("2026-03-08", "02:30"), ("2026-11-01", "01:30")]:
            with self.assertRaises(ValidationError):
                parse_appointment(d,t,"America/New_York",now=now)

    def test_permissions(self):
        self.assertEqual(self.client.get(self.path).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.actor)
        self.assertEqual(csrf.post(self.path, self.data).status_code, 403)
        self.client.force_login(
            get_user_model().objects.create_user("limited", is_staff=True)
        )
        self.assertEqual(self.client.post(self.path, self.data).status_code, 403)
        self.assertFalse(Notification.objects.exists())


@skipUnless(connection.vendor == "postgresql", "Requires row locks")
class BookingRace(TransactionTestCase):
    @patch("school.delivery.mail_token", return_value="synthetic")
    @patch("school.delivery.send_email")
    def test_concurrent(self, send, token):
        setup_case(self)
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(self.actor)
        barrier = Barrier(2)

        def submit(client):
            try:
                barrier.wait(timeout=8)
                return client.post(self.path, self.data).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(submit, clients)), [302, 302])
        self.assertEqual(Notification.objects.filter(trial=self.trial).count(), 1)
        send.assert_called_once()
