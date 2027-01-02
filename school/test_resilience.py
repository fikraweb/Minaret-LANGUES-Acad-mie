"""Deterministic, synthetic requests only. Run via Django's test runner."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from . import guardians, pupil_office
from .models import (
    Admission,
    Enrollment,
    Notification,
    Parent,
    Program,
    RefusalReceipt,
    Registration,
    Student,
    Trial,
)
from .test_admissions import ACCEPT, url
from .test_booking import setup_case
from .test_pupil_office import confirmation, refusal


def fixture(i, levels):
    country, zone = [
        ("MA", "Africa/Casablanca"),
        ("CA", "America/Vancouver"),
        ("IN", "Asia/Kolkata"),
        ("FR", "Europe/Paris"),
    ][i % 4]
    return {
        "name": f"QA Parent {i}",
        "email": f"guardian{i}@example.invalid",
        "country": country,
        "timezone": zone,
        "whatsapp": f"+21260000{i:04}",
        "token": str(uuid4()),
        "consent": True,
        "days": [i % 7, (i + 2) % 7],
        "hours": [8, 14 + i % 8],
        "children": [
            {
                "name": f"QA Pupil {i}-{j}",
                "birth": "2016-02-29",
                "language": "Arabic",
                "courses": [{"level": str(levels[(i + j) % 4])}],
            }
            for j in range(2 if i < 20 else 1)
        ],
    }


def apply_form(data, i=0):
    return Client().post(
        "/" + ("ar", "fr", "en")[i % 3] + "/apply/",
        data=data,
        content_type="application/json",
        REMOTE_ADDR=f"192.0.2.{i + 1}",
    )


class RegistrationQA(TestCase):
    def setUp(self):
        self.levels = [
            p.levels.filter(active=True).first().pk
            for p in Program.objects.filter(active=True).order_by("pk")
        ]

    @patch("school.views.notify")
    @patch("school.booking.dispatch")
    def test_hundred(self, dispatch, notify):
        for i in range(100):
            data = fixture(i, self.levels)
            self.assertEqual(apply_form(data, i).status_code, 201, i)
            if i % 10 == 0:
                duplicate = apply_form(data, i)
                self.assertEqual(duplicate.status_code, 400)
                self.assertNotIn("reference", duplicate.json())
        self.assertEqual(notify.call_count, 100)
        self.assertEqual(
            (
                Registration.objects.count(),
                Parent.objects.count(),
                pupil_office.queue("new").count(),
                Trial.objects.count(),
            ),
            (100, 100, 120, 120),
        )
        self.client.force_login(
            get_user_model().objects.create_superuser("fixture-owner")
        )
        entries = list(
            Enrollment.objects.select_related(
                "student__trial", "request__parent"
            ).order_by("pk")[:50]
        )
        date = (timezone.now() + timedelta(days=12)).date().isoformat()
        for i, e in enumerate(entries):
            profile = self.client.get(reverse("pupil_profile", args=[e.pk]))
            self.assertContains(profile, e.request.parent.email)
            self.assertContains(profile, e.student.name)
            form = {
                "check": profile.context["check"],
                "date": date,
                "time": f"{9 + i % 10:02}:00",
                "confirm_identity": "on",
            }
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(
                    self.client.post(
                        reverse("pupil_book", args=[e.pk]), form
                    ).status_code,
                    302,
                )
            t = e.student.trial
            t.refresh_from_db()
            self.assertEqual(
                t.start.astimezone(ZoneInfo(e.request.parent.timezone)).strftime(
                    "%H:%M"
                ),
                form["time"],
            )
        self.assertEqual(
            (
                dispatch.call_count,
                pupil_office.queue("waiting").count(),
                guardians.directory().count(),
            ),
            (50, 50, 0),
        )
        # Ten sibling pairs accepted together. Ten split decisions, then ten pending.
        for i, e in enumerate(entries[:40]):
            t = e.student.trial
            if i < 20 or i % 2 == 0:
                self.client.post(url(t), ACCEPT)
                self.client.post(url(t), ACCEPT)
                self.assertEqual(Admission.objects.get(trial=t).enrollment_id, e.pk)
            else:
                self.assertEqual(
                    self.client.post(
                        refusal(t), confirmation(self.client, t)
                    ).status_code,
                    302,
                )
                self.assertFalse(Student.objects.filter(pk=t.student_id).exists())
        self.assertEqual(
            (
                pupil_office.queue("new").count(),
                pupil_office.queue("waiting").count(),
                Admission.objects.filter(accepted=True).count(),
                RefusalReceipt.objects.count(),
                guardians.directory().count(),
                Student.objects.count(),
            ),
            (70, 10, 30, 10, 20, 110),
        )
        for guardian in guardians.directory():
            self.assertCountEqual(
                [name for _, name in guardians.children(guardian)],
                [
                    e.student.name
                    for i, e in enumerate(entries[:40])
                    if e.request.parent_id == guardian.pk and (i < 20 or i % 2 == 0)
                ],
            )

    @patch("school.views.notify")
    def test_invalid_atomic(self, notify):
        data = fixture(0, self.levels)
        for i, change in enumerate(
            [
                {"consent": False},
                {"days": [True]},
                {"hours": [24]},
                {"days": [0, 0]},
                {"hours": [9, 9]},
                {"timezone": "Asia/Kolkata"},
                {"name": " "},
                {"email": "bad"},
                {"token": "bad"},
                {"name": "x\x00"},
                {"children": []},
                {"children": [data["children"][0]] * 2},
                {"children": [data["children"][0], {}]},
                {"children": [dict(data["children"][1], birth="2100-01-01")]},
            ]
        ):
            with self.subTest(i=i), self.captureOnCommitCallbacks(execute=True):
                payload = {**data, "token": str(uuid4()), **change}
                self.assertEqual(apply_form(payload, i).status_code, 400)
        self.assertFalse(Registration.objects.exists())
        self.assertFalse(Parent.objects.exists())
        self.assertFalse(Student.objects.exists())
        notify.assert_not_called()

    @patch("school.views.notify")
    def test_bulk_rollback_and_escaped_card(self, notify):
        data = fixture(0, self.levels)
        data["children"][0]["name"] = "<b>QA</b>"
        self.assertEqual(apply_form(data).status_code, 201)
        self.client.force_login(get_user_model().objects.create_superuser("qa"))
        ids = list(Enrollment.objects.order_by("pk").values_list("pk", flat=True))
        card = self.client.get(reverse("pupil_profile", args=[ids[0]]))
        self.assertContains(card, "&lt;b&gt;QA&lt;/b&gt;")
        path = "/admin/pupils/new/"
        preview = self.client.post(path, {"selected": ids, "_batch": "preview"})
        original = pupil_office.purge

        def interrupted(request, trial, counts):
            if RefusalReceipt.objects.exists():
                raise PermissionDenied
            original(request, trial, counts)

        with patch("school.pupil_office.purge", side_effect=interrupted) as purge:
            result = self.client.post(
                path,
                {
                    "selected": ids,
                    "_batch": "confirm",
                    "confirm": "yes",
                    "proof": preview.context["proof"],
                },
            )
            self.assertEqual(purge.call_count, 2)
            self.assertEqual(result.status_code, 403)
        self.assertEqual(
            (
                Student.objects.count(),
                Trial.objects.count(),
                RefusalReceipt.objects.count(),
            ),
            (2, 2, 0),
        )

    @patch("school.views.notify")
    def test_new_token_same_identity_is_not_authenticated(self, notify):
        data = fixture(25, self.levels)
        for _ in range(2):
            data["token"] = str(uuid4())
            self.assertEqual(apply_form(data).status_code, 201)
        self.assertEqual(
            (
                Student.objects.count(),
                Parent.objects.count(),
                guardians.directory().count(),
            ),
            (2, 2, 0),
        )


class ProviderQA(TestCase):
    @patch("school.delivery.mail_token", return_value="mock")
    @patch("school.delivery.requests.post")
    def test_unexpected_response_retry(self, send, token):
        setup_case(self)
        send.return_value.status_code = 200
        send.return_value.json.return_value = []
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.path, self.data)
        notice = Notification.objects.get(trial=self.trial)
        self.assertEqual(notice.state, "À réessayer")
        retry = reverse("pupil_retry", args=[notice.pk])
        for code, body in [
            (302, {"id": "redirect"}),
            (200, {"id": " "}),
            (200, {"id": 123}),
            (200, None),
        ]:
            send.return_value.status_code = code
            send.return_value.json.return_value = body
            self.client.post(retry)
            notice.refresh_from_db()
            self.assertEqual(notice.state, "À réessayer")
        send.return_value.json.return_value = {"id": "fixture"}
        self.client.post(retry)
        self.client.post(retry)
        notice.refresh_from_db()
        self.assertEqual(notice.state, "Envoyé")
        self.assertEqual(send.call_count, 6)
        self.assertEqual(
            len({c.kwargs["headers"]["Idempotency-Key"] for c in send.call_args_list}),
            1,
        )


@skipUnless(connection.vendor == "postgresql", "requires PostgreSQL")
class RegistrationRace(TransactionTestCase):
    @patch("school.views.notify")
    def test_concurrent_applications(self, notify):
        levels = [
            p.levels.filter(active=True).first().pk
            for p in [
                Program.objects.create(ar=str(i), fr=str(i), en=str(i), active=True)
                for i in range(4)
            ]
        ]
        barrier = Barrier(8, timeout=15)
        replay = fixture(28, levels)

        def submit(i):
            try:
                data = deepcopy(replay) if i < 4 else fixture(i + 40, levels)
                barrier.wait()
                return apply_form(data, i).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(8) as executor:
            self.assertCountEqual(
                list(executor.map(submit, range(8))), [201] * 5 + [400] * 3
            )
        self.assertEqual(
            (Registration.objects.count(), Student.objects.count(), notify.call_count),
            (5, 5, 5),
        )


class ObsoleteInvitation(TestCase):
    def setUp(self):
        setup_case(self)
        # A booking close enough for the retry window to outlast the appointment.
        start = timezone.now() + timedelta(hours=2)
        local = start.astimezone(ZoneInfo(self.a.parent.timezone))
        self.data.update(date=local.strftime("%Y-%m-%d"), time=local.strftime("%H:%M"))
        with (
            patch("school.delivery.mail_token", return_value=""),
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.client.post(self.path, self.data)
        self.trial.refresh_from_db()
        self.notice = Notification.objects.get(trial=self.trial)
        self.retry = reverse("pupil_retry", args=[self.notice.pk])

    @patch("school.delivery.mail_token", return_value="fake")
    @patch("school.delivery.send_email")
    def test_retry_after_start(self, send, token):
        with patch(
            "school.booking.timezone.now",
            return_value=self.trial.start + timedelta(minutes=1),
        ):
            self.client.post(self.retry)
        send.assert_not_called()
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.state, "À contrôler")

    @patch("school.delivery.mail_token", return_value="fake")
    @patch("school.delivery.send_email")
    def test_retry_after_admission(self, send, token):
        self.client.post(url(self.trial), ACCEPT)
        self.assertTrue(Admission.objects.filter(trial=self.trial).exists())
        self.client.post(self.retry)
        send.assert_not_called()
        self.assertNotContains(self.client.get(self.profile), self.retry)
