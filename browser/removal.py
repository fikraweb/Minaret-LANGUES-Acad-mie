"""Destructive UI checks are limited to Django's synthetic test database."""

import shutil

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import sync_playwright

from school.models import Contact, Student
from school.test_removal import new_pair


class RemovalBrowser(StaticLiveServerTestCase):
    serialized_rollback = True

    def test_individual_confirmations(self):
        self.client.force_login(get_user_model().objects.create_superuser("demo"))
        entry = new_pair()
        trial_pk = entry.student.trial.pk
        Contact.objects.create(name="Test individual", kind="note")
        Contact.objects.create(name="Test retained", kind="complaint")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page(
                viewport={"width": 390, "height": 844}, has_touch=True
            )
            page.context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": self.client.cookies["sessionid"].value,
                        "url": self.live_server_url,
                    },
                    {
                        "name": "minaret_admin_language",
                        "value": "ar",
                        "url": self.live_server_url,
                    },
                ]
            )
            page.goto(self.live_server_url + "/admin/")
            page.locator(".stats a").first.click()
            page.locator(".pupil-row", has_text="Jad Demo").locator(
                ".danger-link"
            ).click()
            page.locator(".refusal input[name=confirm]").check()
            page.locator(".refusal input[name=number]").fill(str(trial_pk))
            page.locator(".refusal button").click()
            page.wait_for_url("**/pupils/new/")
            self.assertEqual(page.locator(".pupil-name").count(), 1)
            page.goto(self.live_server_url + "/admin/school/contact/?kind__exact=note")
            page.locator("#result_list .remove-request").click()
            page.locator("dialog[open] button").click()
            page.locator("#result_list .remove-request").wait_for(state="hidden")
            self.assertIn("kind__exact=note", page.url)
            # The remaining complaint is outside the active note filter.
            page.locator(".feedback-delete-all").click()
            page.locator("input[name=snapshot]").wait_for(state="attached")
            self.assertIn("1", page.locator(".record-confirm strong").inner_text())
            page.locator(".record-confirm form a").click()
            page.wait_for_url("**/admin/school/contact/")
            page.locator("#result_list .remove-request").wait_for()
            self.assertEqual(page.locator("#result_list .remove-request").count(), 1)
            self.assertIn("Test retained", page.locator("#result_list").inner_text())
            page.locator(".feedback-delete-all").click()
            page.locator(".record-confirm button[name=confirm]").click()
            page.wait_for_url("**/admin/school/contact/")
            self.assertEqual(page.locator("#result_list .remove-request").count(), 0)
            browser.close()
        self.assertEqual(Student.objects.get().name, "Lina Demo")
        self.assertFalse(Contact.objects.exists())
