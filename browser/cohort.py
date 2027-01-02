"""Run with manage.py test browser.cohort in the isolated test environment."""

import shutil
import subprocess
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.db import connections
from django.utils import timezone
from playwright.sync_api import sync_playwright

from school.guardians import children, directory
from school.models import (
    Admission,
    Choice,
    Enrollment,
    RefusalReceipt,
    Registration,
    Student,
)
from school.pupil_office import queue
from school.test_admissions import ACCEPT, url
from school.test_pupil_office import confirmation, refusal


class Cohort(StaticLiveServerTestCase):
    serialized_rollback = True

    def register(self, p, i, offset):
        lang = ("ar", "fr", "en")[i % 3]
        country, zone = (
            ("CA", "America/Vancouver"),
            ("IN", "Asia/Kolkata"),
            ("MA", "Africa/Casablanca"),
        )[i % 3]
        p.goto(f"{self.live_server_url}/{lang}/register/")
        submit = p.locator("#app button[type=submit]")
        if i == 0:
            submit.click()
            p.locator("#app [role=alert]").wait_for()
        for j, value in enumerate(
            [f"Parent Demo {i}", f"demo{i}@example.org", f"+2126000000{i:02}"]
        ):
            p.locator("#app input").nth(j).fill(value)
        p.locator("#app select[name=country]").select_option(country)
        if country == "CA":
            p.locator("select[name=timezone]").select_option(zone)
        submit.click()
        p.locator("#app fieldset").first.wait_for()
        size = 2 if i < 5 else 1
        if size == 2:
            p.locator("#app form > button").click()
        for j in range(size):
            box = p.locator("#app fieldset").nth(j)
            box.locator("input").first.fill(f"Demo Child {offset + j:02}")
            box.locator("input").nth(1).fill("2016-02-29")
            box.locator('select[name="language"]').select_option("Spanish")
        submit.click()
        for j in range(size):
            box = p.locator("#app fieldset").nth(j)
            box.locator("input[type=checkbox]").nth((offset + j) % 4).check()
            box.locator("select").first.select_option(index=1)
        submit.click()
        for j, index in enumerate((i % 7, i % 11)):
            p.locator(".slots").nth(j).locator("input").nth(index).check()
        submit.click()
        p.locator(".review").wait_for()
        self.assertEqual(p.locator(".review-student").count(), size)
        p.locator(".review-consent input").check()
        with p.expect_response("**/apply/") as response:
            submit.click()
        self.assertEqual(response.value.status, 201, (i, response.value.text()))
        p.locator("#app [role=status]").wait_for()
        reg = Registration.objects.get(reference=response.value.json()["reference"])
        self.assertEqual((reg.parent.country, reg.parent.timezone), (country, zone))
        self.assertEqual(
            reg.days, ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"][i % 7]
        )
        self.assertEqual(reg.hours, f"{i % 11:02}:00")
        return offset + size

    # Sync Playwright owns a dormant event loop between blocking page calls.
    # Test process only, with sequential ORM checks after responses complete.
    @patch.dict("os.environ", {"DJANGO_ALLOW_ASYNC_UNSAFE": "true"})
    @patch("school.views.notify")
    @patch("school.booking.dispatch")
    def test_twenty(self, dispatch, notify):
        self.client.force_login(
            get_user_model().objects.create_superuser("demo-cohort")
        )
        errors = []
        with sync_playwright() as pw, ExitStack() as cleanup:
            # Close connections scoped to the Playwright loop before leaving it.
            cleanup.callback(connections.close_all)
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            pages = []
            for width in (390, 1440):
                p = browser.new_page(
                    viewport={"width": width, "height": 900},
                    has_touch=width == 390,
                    reduced_motion="reduce",
                )
                p.set_default_timeout(6000)
                p.route(
                    "**/*",
                    lambda r: (
                        r.continue_()
                        if r.request.url.startswith(self.live_server_url + "/")
                        else r.abort()
                    ),
                )
                p.on("pageerror", lambda e: errors.append(str(e)))
                pages.append(p)
            offset = 0
            for i in range(15):
                offset = self.register(pages[i % 2], i, offset)
            self.assertEqual(notify.call_count, 15)
            self.assertEqual(
                Choice.objects.values("level__program_id")
                .distinct()
                .order_by()
                .count(),
                4,
            )
            self.assertEqual((queue("new").count(), directory().count()), (20, 0))
            for p in pages:
                p.context.add_cookies(
                    [
                        {
                            "name": "sessionid",
                            "value": self.client.cookies["sessionid"].value,
                            "url": self.live_server_url,
                        }
                    ]
                )
            entries = list(Enrollment.objects.order_by("student__name"))
            date = (timezone.now() + timedelta(days=9)).date().isoformat()
            root = self.live_server_url + "/admin/"
            for i, e in enumerate(entries):
                p = pages[i % 2]
                p.goto(root + "pupils/new/")
                p.locator(".pupil-name", has_text=e.student.name).click()
                p.locator("[data-book-open]").wait_for()
                text = p.locator(".pupil-desk").inner_text()
                for value in [
                    e.student.name,
                    e.request.parent.name,
                    e.request.parent.email,
                    e.request.parent.timezone,
                    e.request.parent.whatsapp,
                    "29/02/2016",
                ]:
                    self.assertIn(value, text)
                program = e.choices.get().level.program
                self.assertTrue(
                    any(label in text for label in [program.fr, program.ar] if label)
                )
                self.assertIn(e.request.hours, p.locator(".pupil-desk").text_content())
                self.assertEqual(
                    p.locator(".folio a[href^='https://wa.me/']").first.get_attribute(
                        "href"
                    ),
                    "https://wa.me/" + e.request.parent.whatsapp.lstrip("+"),
                )
                p.locator("[data-book-open]").click()
                p.locator("#booking-dialog [name=date]").fill(date)
                local = f"{10 + i // 4:02}:{15 * (i % 4):02}"
                p.locator("#booking-dialog [name=time]").fill(local)
                check = p.locator("#booking-dialog [name=confirm_identity]")
                if check.count():
                    check.check()
                p.locator(".booking-submit").click()
                p.wait_for_url("**/pupils/waiting/")
                e.student.trial.refresh_from_db()
                self.assertEqual(
                    e.student.trial.start.astimezone(
                        ZoneInfo(e.request.parent.timezone)
                    ).strftime("%Y-%m-%d %H:%M"),
                    date + " " + local,
                )
            self.assertEqual(
                (
                    dispatch.call_count,
                    queue("new").count(),
                    queue("waiting").count(),
                    directory().count(),
                ),
                (20, 0, 20, 0),
            )
            p.goto(root + "pupils/waiting/")
            p.locator("#office-all").check()
            self.assertEqual(p.locator(".office-pick:checked").count(), 20)
            p.locator("#office-selection button").click()
            p.locator(".batch-review a").click()
            p.locator(".approve").first.wait_for()
            self.assertEqual(queue("waiting").count(), 20)
            approved = [0, 1, 2, 3, 4, 6, 8, 10, 11, 12, 13, 14]
            for i in approved:
                trial = entries[i].student.trial
                p = pages[i % 2]
                p.goto(root + "pupils/waiting/")
                p.locator(".pupil-row", has_text=entries[i].student.name).locator(
                    ".approve"
                ).click()
                p.wait_for_url("**/school/admission/")
                self.client.post(url(trial), ACCEPT)
                self.assertEqual(
                    Admission.objects.filter(trial=trial, accepted=True).count(), 1
                )
            for i in [5, 7, 15, 16]:
                trial = entries[i].student.trial
                path = refusal(trial)
                if i == 5:
                    p.goto(self.live_server_url + path)
                    p.locator(".refusal .desk-actions a").click()
                    p.locator(".academy-close").wait_for()
                proof = confirmation(self.client, trial)
                self.assertTrue(Student.objects.filter(pk=trial.student_id).exists())
                self.assertEqual(self.client.post(path, proof).status_code, 302)
                self.assertFalse(Student.objects.filter(pk=trial.student_id).exists())
            self.assertEqual(
                (
                    Admission.objects.count(),
                    RefusalReceipt.objects.count(),
                    queue("waiting").count(),
                    directory().count(),
                    Student.objects.count(),
                ),
                (12, 4, 4, 10, 16),
            )
            for guardian in directory():
                self.assertCountEqual(
                    [name for _, name in children(guardian)],
                    [
                        entries[i].student.name
                        for i in approved
                        if entries[i].request.parent_id == guardian.pk
                    ],
                )
            p.goto(root + "school/admission/?q=Demo%20Child%2000")
            self.assertEqual(p.locator("#result_list .field-pupil").count(), 1)
            with p.expect_download(timeout=30000) as download:
                p.locator(".folio-export").click()
            self.assertTrue(
                Path(download.value.path()).read_bytes().startswith(b"%PDF-")
            )
            if shutil.which("pdftotext"):
                extracted = subprocess.check_output(
                    ["pdftotext", str(download.value.path()), "-"]
                ).decode()
                for i, e in enumerate(entries):
                    self.assertEqual(
                        e.student.name in extracted, i in approved, e.student.name
                    )
            self.assertFalse(errors, errors)
            browser.close()
