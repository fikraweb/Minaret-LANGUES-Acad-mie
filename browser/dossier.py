"""Exercise the same dashboard links, language cookie and download as staff."""

import os
import shutil
from datetime import time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import sync_playwright

from school.models import Admission, LessonSlot, Program
from school.test_admissions import family


class Directory(StaticLiveServerTestCase):
    serialized_rollback = True

    def test_print(self):
        user = get_user_model().objects.create_superuser("preview")
        self.client.force_login(user)
        for i, trial in enumerate(family(status="scheduled")):
            trial.student.name = ("نور التجريبية", "Sami Demo")[i]
            trial.student.save()
            entry = trial.student.applications.get()
            entry.information = (
                "" if not i else ("قراءة وكتابة · Atelier de lecture. " * 90)
            )
            entry.save()
            entry.request.days = "Lun, Mer"
            entry.request.hours = "16:00, 18:00"
            entry.request.save()
            admission = Admission.objects.create(
                trial=trial, enrollment=entry, decided_by=user, accepted=True
            )
            if not i:
                LessonSlot.objects.create(
                    admission=admission,
                    teacher=trial.teacher,
                    program=Program.objects.first(),
                    day=2,
                    start=time(16),
                    timezone="Africa/Casablanca",
                )
        output = os.getenv("DOSSIER_PREVIEW")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=shutil.which("chromium"), args=["--no-sandbox"]
            )
            for lang, width in [("ar", 1440), ("fr", 390), ("fr", 1440), ("ar", 390)]:
                p = browser.new_page(
                    viewport={"width": width, "height": 960},
                    reduced_motion="reduce",
                    is_mobile=width < 600,
                    has_touch=width < 600,
                )
                p.set_default_timeout(12000)
                p.context.add_cookies(
                    [
                        {"name": key, "value": value, "url": self.live_server_url}
                        for key, value in [
                            ("sessionid", self.client.cookies["sessionid"].value),
                            ("minaret_admin_language", lang),
                        ]
                    ]
                )

                def capture(name, p=p, lang=lang, width=width):
                    p.evaluate("document.fonts.ready")
                    if output:
                        p.screenshot(
                            path=f"{output}/{lang}-{width}-{name}.png", full_page=True
                        )
                    self.assertTrue(
                        p.evaluate(
                            "document.documentElement.scrollWidth<=innerWidth+1"
                        ),
                        name,
                    )

                p.goto(self.live_server_url + "/admin/")
                capture("home")
                p.locator(".stats a").nth(2).click()
                capture("list")
                p.locator(".filter-open-button").click()
                p.locator(".filter-open-button").wait_for(state="attached")
                p.keyboard.press("Escape")
                p.locator("#searchbar").fill("نور")
                p.locator("#searchbar").press("Enter")
                p.wait_for_url("**/*?q=*")
                self.assertEqual(p.locator("#result_list .field-pupil").count(), 1)
                self.assertEqual(p.locator(".folio-export").count(), 1)
                with p.expect_download() as download:
                    p.locator(".folio-export").click()
                pdf = download.value
                self.assertTrue(Path(pdf.path()).read_bytes().startswith(b"%PDF-"))
                if output and width == 1440:
                    pdf.save_as(f"{output}/{lang}.pdf")
                p.locator("#result_list .folio-open").click()
                p.locator(".folio").wait_for()
                capture("profile")
                p.close()
            browser.close()
