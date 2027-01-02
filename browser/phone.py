"""Registration phone picker: real browser interactions against an isolated live server."""
import json
import os
import shutil
from pathlib import Path

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import sync_playwright

from school.models import Registration
from school.countries import RESIDENCE_CODES


class PhonePicker(StaticLiveServerTestCase):
    serialized_rollback = True

    def test_registration_phone(self):
        screenshots = os.getenv("PHONE_SCREENSHOTS")
        with sync_playwright() as pw:
            chromium = os.getenv("CHROMIUM_EXECUTABLE") or shutil.which("chromium")
            browser = pw.chromium.launch(executable_path=chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
            for lang in ("ar", "fr", "en"):
                for width in (360, 390, 1366):
                    with self.subTest(lang=lang, width=width):
                        context = browser.new_context(
                            viewport={"width": width, "height": 844},
                            is_mobile=width < 600, has_touch=width < 600,
                        )
                        page = context.new_page()
                        page.set_default_timeout(6000)
                        errors = []
                        payloads = []
                        external = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        page.on("console", lambda msg: errors.append(msg.text) if "violates the following" in msg.text or "Content Security Policy" in msg.text else None)

                        def intercept(route):
                            request = route.request
                            if not request.url.startswith(self.live_server_url + "/"):
                                external.append(request.url)
                                return route.abort()
                            if request.method != "GET":
                                if request.url.endswith("/apply/") and request.method == "POST":
                                    payloads.append(json.loads(request.post_data))
                                    return route.fulfill(status=201, content_type="application/json",
                                                         body='{"reference":"DEMO-ONLY"}')
                                return route.abort()
                            return route.continue_()

                        page.route("**/*", intercept)
                        response = page.goto(f"{self.live_server_url}/{lang}/register/")
                        self.assertEqual(response.status, 200)
                        page.locator("#app form").wait_for()
                        raw = page.locator("#whatsapp-national")
                        picker = page.locator(".phone-code-button")
                        residence = page.locator("select[name=country]")
                        submit = page.locator("#app [type=submit]")
                        page.locator("#app input[type=text]").first.fill("Example guardian")
                        page.locator("#app input[type=email]").fill("parent@example.org")
                        raw.fill("+212600000000")
                        self.assertIn("+212", picker.inner_text())
                        self.assertEqual(raw.input_value(), "+212600000000")
                        raw.fill("")
                        residence.select_option("MA")
                        self.assertIn("+212", picker.inner_text())
                        raw.fill("+420601123456")
                        self.assertIn("+212", picker.inner_text())
                        submit.click()
                        alert = page.locator("#app [role=alert]")
                        alert.wait_for()
                        self.assertIn({"ar": "غير متاح", "fr": "n’est pas proposé", "en": "not offered"}[lang], alert.inner_text())
                        self.assertEqual(raw.input_value(), "+420601123456")
                        raw.fill("")
                        residence.select_option("FR")
                        self.assertIn("+33", picker.inner_text())
                        raw.fill("0612345678")
                        residence.select_option("IT")
                        self.assertIn("+33", picker.inner_text(), "do not change the code of an entered number")
                        self.assertEqual(raw.input_value(), "0612345678")

                        picker.click()
                        search = page.get_by_role("combobox", name={
                            "ar": "ابحث عن دولة أو رمز", "fr": "Rechercher un pays ou un indicatif",
                            "en": "Search country or code",
                        }[lang])
                        search.wait_for()
                        self.assertTrue(search.evaluate("el => document.activeElement === el"))
                        option_ids = page.locator("#phone-country-list [role=option]").evaluate_all(
                            "nodes => nodes.map(n => n.id.replace('phone-region-', ''))"
                        )
                        residence_ids = residence.locator("option").evaluate_all("nodes => nodes.map(n => n.value).filter(Boolean)")
                        self.assertEqual(set(option_ids), set(residence_ids))
                        self.assertEqual(len(option_ids), len(RESIDENCE_CODES))
                        search.fill("+212")
                        self.assertEqual(page.locator("#phone-country-list [role=option]").count(), 1)
                        page.locator("#phone-region-MA").wait_for()
                        if screenshots and width == 390:
                            page.locator(".whatsapp-field").scroll_into_view_if_needed()
                            page.screenshot(path=str(Path(screenshots) / (lang + "-country-picker.png")))
                        search.fill("+1")
                        page.locator("#phone-region-US").wait_for()
                        page.locator("#phone-region-CA").wait_for()
                        search.fill({"ar": "المغرب", "fr": "Maroc", "en": "Morocco"}[lang])
                        page.locator("#phone-region-MA").wait_for()
                        search.press("Enter")
                        self.assertIn("+212", picker.inner_text())
                        self.assertEqual(raw.input_value(), "0612345678")
                        picker.click()
                        search.fill("+39")
                        page.locator("#phone-region-IT").wait_for()
                        self.assertEqual(page.locator("#phone-country-list [role=option]").count(), 1)
                        # Mouse/touch selection, then keyboard escape path.
                        page.locator("#phone-region-IT").tap() if width < 600 else page.locator("#phone-region-IT").click()
                        self.assertIn("+39", picker.inner_text())
                        self.assertEqual(raw.input_value(), "0612345678")
                        residence.select_option("CA")
                        self.assertIn("+39", picker.inner_text())
                        page.locator("select[name=timezone]").select_option("America/Vancouver")
                        picker.click()
                        search.press("Escape")
                        self.assertFalse(page.locator(".phone-country-popover").count())
                        self.assertTrue(picker.evaluate("el => document.activeElement === el"))

                        raw.fill("+33612345678")
                        submit.click()
                        page.locator("#app [role=alert]").wait_for()
                        self.assertEqual(raw.get_attribute("aria-invalid"), "true")
                        self.assertIn("whatsapp-help", raw.get_attribute("aria-describedby"))
                        self.assertEqual(raw.input_value(), "+33612345678")
                        self.assertIn("+39", picker.inner_text())
                        raw.fill("02 12345678")
                        self.assertFalse(page.locator("#app [role=alert]").count())
                        if screenshots:
                            page.locator(".whatsapp-field").scroll_into_view_if_needed()
                            page.screenshot(path=str(Path(screenshots) / (lang + "-" + str(width) + ".png")))
                        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
                        self.assertAlmostEqual(raw.bounding_box()["y"], picker.bounding_box()["y"], delta=2)
                        submit.click()
                        page.locator("#app fieldset").wait_for()
                        page.locator("#app .buttons button[type=button]").click()
                        raw.wait_for()
                        self.assertEqual(raw.input_value(), "02 12345678")
                        self.assertIn("+39", picker.inner_text())
                        submit.click()
                        child = page.locator("#app fieldset")
                        child.locator("input").nth(0).fill("Example child")
                        child.locator("input").nth(1).fill("2016-01-01")
                        child.locator('select[name="language"]').select_option("Arabic")
                        submit.click()
                        child.locator("input[type=checkbox]").first.check()
                        child.locator("select").first.select_option(index=1)
                        submit.click()
                        page.locator(".slots").nth(0).locator("input").first.check()
                        page.locator(".slots").nth(1).locator("input").nth(10).check()
                        submit.click()
                        page.locator(".review").wait_for()
                        self.assertIn("+390212345678", page.locator(".review").inner_text())
                        page.locator(".review-consent input").check()
                        submit.click()
                        page.locator("#app [role=status]").wait_for()
                        self.assertEqual(len(payloads), 1)
                        self.assertEqual(payloads[0]["whatsapp"], "+390212345678")
                        self.assertEqual(payloads[0]["country"], "CA")
                        self.assertNotIn("phoneRegion", payloads[0])
                        self.assertEqual(errors, [])
                        self.assertEqual(external, [])
                        # A page reload starts a clean form, as before; no PII persisted.
                        page.reload()
                        raw.wait_for()
                        self.assertEqual(raw.input_value(), "")
                        self.assertNotIn("+39", picker.inner_text())
                        context.close()
            browser.close()
        self.assertEqual(Registration.objects.count(), 0)
