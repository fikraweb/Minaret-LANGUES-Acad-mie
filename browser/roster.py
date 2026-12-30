import os
import shutil
import uuid
from datetime import date, time, timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.utils import timezone
from playwright.sync_api import sync_playwright

from school.models import (
    Admission,
    Candidate,
    Choice,
    Contact,
    Enrollment,
    LessonSlot,
    Parent,
    Program,
    Registration,
    Student,
    Teacher,
    Trial,
)
from school.test_removal import new_pair


class Review(StaticLiveServerTestCase):
    serialized_rollback = True

    def test_staff(self):
        actor = get_user_model().objects.create_superuser("preview")
        self.client.force_login(actor)
        entry = new_pair()
        for e in entry.request.pupils.all():
            Choice.objects.create(
                enrollment=e, level=Program.objects.first().levels.first()
            )
        parent = Parent.objects.create(
            name="Demo",
            email="guardian@example.org",
            whatsapp="+212600000001",
            country="MA",
            timezone="Africa/Casablanca",
            language="fr",
        )
        reg = Registration.objects.create(parent=parent)
        teacher = Teacher.objects.create(fr="Amal", ar="أمل", en="Amal")
        start = timezone.now() + timedelta(days=5)
        for name in ("Sami Demo", "Nour Demo"):
            student = Student.objects.create(name=name, birth=date(2016, 1, 1))
            e = Enrollment.objects.create(
                student=student, request=reg, identity_status="verified", language="fr"
            )
            Choice.objects.create(
                enrollment=e, level=Program.objects.first().levels.first()
            )
            a = Trial.objects.create(
                student=student,
                parent=parent,
                teacher=teacher,
                start=start,
                end=start + timedelta(hours=1),
                meet="https://meet.google.com/abc-defg-hij",
                status="scheduled",
                verified=True,
            )
        screenshots = os.getenv("ROSTER_SCREENSHOTS")
        if screenshots:
            Path(screenshots).mkdir(exist_ok=True)
        admission = Admission.objects.create(
            trial=a,
            enrollment=a.student.applications.get(),
            accepted=True,
            decided_by=actor,
        )
        LessonSlot.objects.create(
            admission=admission,
            teacher=a.teacher,
            program=Program.objects.first(),
            day=1,
            start=time(11),
            timezone="Europe/Paris",
        )
        Contact.objects.create(
            name="Salma Demo", kind="note", email="salma@example.org", message="test"
        )
        Contact.objects.create(
            name="Karim Demo",
            kind="complaint",
            email="karim@example.org",
            message="Test",
        )
        Candidate.objects.create(
            name="Adam Demo",
            token=uuid.uuid4(),
            cv=b"fake",
            email="adam@example.org",
            subject="Français",
        )
        Teacher.objects.create(fr="Maha Demo", ar="مها", active=True)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=shutil.which("chromium"),
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            for lang, w in [("fr", 1440), ("ar", 390), ("ar", 1440), ("fr", 390)]:
                p = browser.new_page(
                    viewport={"width": w, "height": 900},
                    reduced_motion="reduce",
                    is_mobile=w < 500,
                    has_touch=w < 500,
                )
                p.set_default_timeout(15000)
                p.context.add_cookies(
                    [
                        {"name": k, "value": v, "url": self.live_server_url}
                        for k, v in [
                            ("sessionid", self.client.cookies["sessionid"].value),
                            ("minaret_admin_language", lang),
                        ]
                    ]
                )

                def snap(key, p=p, w=w, lang=lang):
                    p.evaluate("document.fonts.ready")
                    p.wait_for_timeout(180)
                    if key == "09-inbox":
                        self.assertGreater(
                            p.locator("#result_list").bounding_box()["width"],
                            min(w, 900) * 0.75,
                        )
                    self.assertTrue(
                        p.evaluate(
                            "document.documentElement.scrollWidth<=innerWidth+1"
                        ),
                        key,
                    )
                    if screenshots:
                        p.screenshot(path=f"{screenshots}/{lang}{w}-{key}.png")

                def home(n, p=p):
                    p.goto(self.live_server_url + "/admin/")
                    p.locator(".stats a").nth(n).click()

                home(0)
                snap("01-new")
                p.locator(".row-options .danger-link").first.click()
                snap("02-confirm")
                p.locator(".refusal .desk-actions a").click()
                p.locator(".summary-card").wait_for()
                home(1)
                snap("03-wait")
                p.locator(".quick .danger-link").first.click()
                p.locator(".refusal").wait_for()
                home(2)
                snap("04-active")
                p.locator(".roster-action").first.click()
                p.locator("dialog[open] .roster-confirm").wait_for()
                snap("05-archive")
                p.locator("dialog[open] [data-dismiss]").click()
                p.locator(".roster-action").first.click()
                p.locator("dialog[open] button").click()
                p.locator(".roster-tabs").wait_for()
                p.locator(".roster-tabs a").last.click()
                p.locator(".roster-action").wait_for()
                snap("06-restore")
                p.locator(".roster-action").click()
                p.locator("dialog[open] button").click()
                p.locator(".roster-tabs").wait_for()
                for key, path in [
                    ("07-applicants", "candidate/"),
                    ("08-teachers", "teacher/?active__exact=1"),
                    ("09-inbox", "contact/?kind__exact=note"),
                    ("10-programs", "program/"),
                    ("11-faq", "faq/"),
                ]:
                    p.goto(self.live_server_url + "/admin/school/" + path)
                    p.locator("#result_list .remove-request").first.wait_for()
                    snap(key)
                    p.locator("#result_list .remove-request").first.click()
                    p.locator("dialog[open] #confirm-info").wait_for()
                    if key == "09-inbox":
                        snap("12-feedback")
                    p.locator("dialog[open] [data-dismiss]").click()
                    if key == "09-inbox":
                        p.locator(".feedback-delete-all").click()
                        p.locator("input[name=snapshot]").wait_for(state="attached")
                        self.assertIn(
                            "2", p.locator(".record-confirm strong").inner_text()
                        )
                        snap("13-cleanup")
                        p.locator(".record-confirm form a").click()
                        p.wait_for_url("**/admin/school/contact/")
                        p.locator("#result_list .remove-request").nth(1).wait_for()
                        self.assertEqual(
                            p.locator("#result_list .remove-request").count(), 2
                        )
                p.close()
            browser.close()
        self.assertEqual(Admission.objects.filter(archived_at__isnull=True).count(), 1)
        self.assertEqual(Contact.objects.count(), 2)
