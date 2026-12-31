"""Exercise visible selections and guardian membership on synthetic records only."""
import os
import shutil
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.utils import timezone
from playwright.sync_api import sync_playwright

from school.models import Contact, Parent, Student, Admission
from school.test_removal import new_pair


class OfficeBrowser(StaticLiveServerTestCase):
    serialized_rollback = True

    @patch("school.booking.dispatch")
    def test_visible_selection_and_journey(self, dispatch):
        self.client.force_login(get_user_model().objects.create_superuser("demo-operator"))
        new_pair()
        Parent.objects.update(whatsapp="+212600000000")
        root = self.live_server_url + "/admin/"
        output = os.environ.get("OFFICE_SCREENSHOTS")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            for lang, width in [("ar",390), ("fr",1440)]:
                p = browser.new_page(viewport={"width":width, "height":850},
                                     has_touch=width==390, reduced_motion="reduce")
                p.set_default_timeout(8000)
                p.context.add_cookies([{"name": name, "value": value, "url":self.live_server_url}
                    for name,value in [("sessionid",self.client.cookies["sessionid"].value),
                                       ("minaret_admin_language",lang)]])
                errors = []
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.route("**/*",lambda r:r.continue_() if r.request.url.startswith(root.split("/admin/")[0]+"/") else r.abort())

                def snap(key):
                    p.evaluate("document.fonts.ready")
                    self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), key)
                    if output:
                        p.screenshot(path=str(Path(output)/f"{lang}-{key}.png"))

                p.goto(root)
                self.assertFalse(p.locator('#nav-sidebar a[href="/admin/school/registration/"]').count())
                p.locator(".stats a").first.click()
                if lang=="ar":
                    p.locator(".office-pick").first.check()
                    p.locator("#office-all").check()
                    self.assertEqual(p.locator(".office-pick:checked").count(),2)
                    p.locator("#office-selection button").click()
                    p.locator(".batch-review a").click()
                    p.locator(".pupil-name").first.wait_for()
                    self.assertEqual(p.locator(".pupil-name").count(),2)
                    p.locator(".pupil-name",has_text="Jad").click()
                    p.locator("[data-book-open]").wait_for()
                    p.locator(".academy-close").wait_for()
                    snap("student")
                    p.locator("[data-book-open]").click()
                    p.locator('#booking-dialog [name=date]').fill((timezone.now()+timedelta(days=7)).date().isoformat())
                    p.locator('#booking-dialog [name=time]').fill("15:00")
                    p.locator('#booking-dialog [name=confirm_identity]').check()
                    p.locator('.booking-submit').click()
                    p.wait_for_url("**/pupils/waiting/")
                    p.locator(".approve").click()
                    p.wait_for_url("**/school/admission/")
                if lang == "fr":
                    p.locator(".pupil-name",has_text="Lina").click()
                    p.locator(".academy-close").wait_for()
                    snap("student")
                p.goto(root+"school/parent/")
                self.assertIn("Jad Demo",p.locator("#result_list").inner_text())
                self.assertNotIn("Lina Demo",p.locator("#result_list").inner_text())
                snap("parents")
                p.locator("#result_list tbody th a").first.click()
                p.locator(".academy-close").wait_for()
                snap("guardian")
                p.keyboard.press("Escape")
                p.wait_for_url("**/school/parent/")
                p.goto(root+"school/admission/")
                p.locator("#result_list tbody th a").first.click()
                p.locator(".academy-close").first.wait_for()
                snap("official")
                p.locator(".academy-close").first.click()
                p.wait_for_url("**/school/admission/")
                p.locator("#office-all").check()
                p.locator("#office-selection button").click()
                p.locator(".batch-review a").click()
                p.locator(".roster-action").wait_for()
                self.assertEqual(p.locator(".roster-action").count(),1)
                p.goto(root+"school/contact/?kind__exact=note")
                p.locator("#office-all").check()
                self.assertEqual(p.locator(".office-pick:checked").count(),2)
                snap("selection")
                p.locator("#office-selection button").click()
                p.locator(".batch-review").wait_for()
                snap("confirmation")
                if lang=="ar":
                    p.locator(".batch-review a").click()
                else:
                    p.locator(".batch-review button").click()
                p.wait_for_url("**/contact/?kind__exact=note")
                self.assertFalse(errors,errors)
                p.close()
            browser.close()
        self.assertEqual(Contact.objects.get().kind,"complaint")
        self.assertEqual(Admission.objects.count(),1)
        self.assertEqual(Student.objects.count(),2)
        dispatch.assert_called_once()

    def setUp(self):
        for name, kind in [("Yasmine Demo","note"),("Amine Demo","note"),("Sami Demo","complaint")]:
            Contact.objects.create(name=name,kind=kind,email="demo@example.invalid")
