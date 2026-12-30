"""Run explicitly with python manage.py test browser.check using Chromium."""

import os
import secrets
import shutil
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import sync_playwright

from school.countries import RESIDENCE_CODES
from school.models import Contact, Registration, Student


class Browser(StaticLiveServerTestCase):
    # Restore the seed migration between browser scenarios.
    serialized_rollback = True

    def check_scroll(self, browser, lang):
        page = browser.new_page(
            viewport={"width": 360, "height": 640}, is_mobile=True, has_touch=True,
            # Playwright's wait_for_function evaluates strings; bypass only
            # in this legacy workflow harness, never in the served application.
            bypass_csp=True,
        )
        page.set_default_timeout(3500)
        page.goto(f"{self.live_server_url}/{lang}/")
        page.evaluate("document.fonts.ready")
        page.locator(".menu").tap()
        page.locator("nav.open").wait_for()
        page.locator(".language summary").tap()
        page.locator("nav.open").wait_for(state="hidden")
        page.keyboard.press("Escape")
        self.assertFalse(page.locator(".language").evaluate("el=>el.open"))
        session = page.context.new_cdp_session(page)
        page.evaluate(
            "window.swipeFinished=false; document.addEventListener('scrollend',()=>window.swipeFinished=true,{once:true})"
        )
        for event, y in [
            ("touchStart", 540),
            ("touchMove", 400),
            ("touchMove", 220),
            ("touchEnd", 0),
        ]:
            session.send(
                "Input.dispatchTouchEvent",
                {"type": event, "touchPoints": [{"x": 180, "y": y}] if y else []},
            )
        page.wait_for_function("scrollY>50 && window.swipeFinished")
        page.set_viewport_size({"width": 640, "height": 360})
        page.wait_for_function("innerWidth===640")
        page.mouse.move(300, 160)
        page.mouse.wheel(0, 30000)
        page.wait_for_function(
            "scrollY+innerHeight>=document.documentElement.scrollHeight-2"
        )
        page.mouse.wheel(0, -30000)
        page.wait_for_function("scrollY===0")
        page.locator(".menu").tap()
        page.locator("nav.open").wait_for()
        self.assertLessEqual(page.locator("nav").bounding_box()["height"], 280)
        self.assertTrue(page.locator("nav").evaluate("el=>el.scrollHeight<=el.clientHeight"))
        page.set_viewport_size({"width": 1300, "height": 768})
        page.locator("nav.open").wait_for(state="hidden")
        page.set_viewport_size({"width": 1024, "height": 768})
        page.locator(".menu").focus()
        page.keyboard.press("Enter")
        page.locator("nav a:first-child:focus").wait_for()
        page.keyboard.press("Escape")
        page.locator(".menu:focus").wait_for()
        page.evaluate("scrollTo(0,document.body.scrollHeight)")
        page.locator(".back-top").click()
        page.wait_for_function("scrollY===0")
        page.close()

    def test_public_strict_csp(self):
        # Real CSP remains enforced. Locator operations do not need eval.
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            for lang, width in (("ar", 390), ("en", 768), ("fr", 1440)):
                page = browser.new_page(viewport={"width": width, "height": 850})
                problems = []
                page.on("pageerror", lambda error: problems.append(str(error)))
                page.on("console", lambda msg: problems.append(msg.text) if "Content Security Policy" in msg.text or "violates the following" in msg.text else None)
                for path in ("", "careers/", "feedback/", "register/"):
                    response = page.goto(f"{self.live_server_url}/{lang}/{path}")
                    self.assertEqual(response.status, 200)
                    csp = response.headers["content-security-policy"]
                    turnstile = " https://challenges.cloudflare.com" if path == "feedback/" else ""
                    self.assertIn(f"script-src 'self'{turnstile} 'nonce-", csp)
                    self.assertEqual("https://challenges.cloudflare.com" in csp, path == "feedback/")
                    page.locator("main").wait_for()
                page.locator("#app form").wait_for()
                page.locator("#app button[type=submit]").click()
                page.locator("#app [role=alert]").wait_for()
                self.assertEqual(problems, [])
                page.close()
            browser.close()

    @patch.dict(os.environ, {"RESEND_API_KEY": "", "WA_TOKEN": ""})
    def test_workflow(self):
        password = secrets.token_urlsafe(28)
        get_user_model().objects.create_superuser("operator", password=password)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            for lang, width in [("ar", 390), ("en", 768), ("fr", 1440)]:
                self.check_scroll(browser, lang)
                page = browser.new_page(viewport={"width": width, "height": 920}, bypass_csp=True)
                page.set_default_timeout(4000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))

                def check():
                    self.assertEqual(errors, [])
                    self.assertTrue(
                        page.evaluate(
                            "document.documentElement.scrollWidth<=innerWidth"
                        ),
                        page.url,
                    )

                for path in (
                    "",
                    "about/",
                    "programs/",
                    "programs/1/",
                    "team/",
                    "privacy/",
                    "faq/",
                    "feedback/",
                    "careers/",
                    "contact/",
                ):
                    page.goto(f"{self.live_server_url}/{lang}/{path}")
                    page.evaluate("document.fonts.ready")
                    check()
                    page.mouse.move(width // 2, 250)
                    page.mouse.wheel(0, 30000)
                    page.wait_for_function(
                        "scrollY+innerHeight>=document.documentElement.scrollHeight-2"
                    )
                    page.mouse.wheel(0, -30000)
                    page.wait_for_function("scrollY===0")
                    if path == "faq/":
                        page.locator("main summary").first.click()
                        page.locator("main details p").first.wait_for(state="visible")
                self.assertEqual(page.locator("#contact form").count(), 0)
                self.assertEqual(page.locator("#contact .socials a").count(), 3)
                page.locator("header .btn").click()

                def next_step():
                    page.locator("#app button[type=submit]").click()
                    check()

                page.locator("#app form").wait_for()
                next_step()
                page.locator("#app [role=alert]").wait_for()
                page.locator("#app input:focus").wait_for()
                for i, v in enumerate(
                    ["Example Parent", "test@example.org", "+212600000000"]
                ):
                    page.locator("#app input").nth(i).fill(v)
                country = page.locator("#app select[name=country]")
                self.assertEqual(
                    country.locator("option").count(), len(RESIDENCE_CODES) + 1
                )
                country.select_option("IN")
                self.assertIn("GMT+05:30", page.locator(".local-clock").inner_text())
                country.select_option("CA")
                page.locator("select[name=timezone]").select_option("America/Vancouver")
                next_step()
                page.locator("#app h2:focus").wait_for()
                self.assertTrue(
                    page.locator("#app h2").evaluate(
                        "h=>h.getBoundingClientRect().top>=0 && h.getBoundingClientRect().bottom<innerHeight"
                    )
                )
                page.locator("#app form > button").click()
                page.locator("#app fieldset:last-of-type input:focus").wait_for()
                for i in range(2):
                    box = page.locator("#app fieldset").nth(i)
                    for j, v in enumerate(["Child " + str(i), "2014-02-03"]):
                        box.locator("input").nth(j).fill(v)
                    language = box.locator('select[name="language"]')
                    self.assertEqual(language.locator("option").count(), 11)
                    language.select_option(["Spanish", "French"][i])
                next_step()
                for i in range(2):
                    box = page.locator("#app fieldset").nth(i)
                    for j in range(2):
                        box.locator("input").nth(j).check()
                        box.locator("select").nth(j).select_option(index=1)
                next_step()
                self.assertEqual(page.locator("select[name=timezone]").input_value(), "America/Vancouver")
                for i in range(2):
                    page.locator(".slots").nth(i).locator("input").first.check()
                next_step()
                self.assertEqual(page.locator(".review-student").count(), 2)
                self.assertEqual(page.locator(".review-course").count(), 4)
                self.assertIn({"ar": "الإسبانية", "fr": "Espagnol", "en": "Spanish"}[lang],
                              page.locator(".review-student").first.inner_text())
                page.locator("#app input").check()
                next_step()
                page.locator("#app [role=status]").wait_for()
                check()
            page.goto(self.live_server_url + "/admin/")
            page.locator("#id_username").fill("operator")
            page.locator("#id_password").fill(password)
            page.locator("#login-form [type=submit]").click()
            page.locator(".stats").wait_for()
            page.goto(self.live_server_url + "/admin/school/registration/")
            page.locator("#changelist-search input[name=q]").fill("Child")
            page.keyboard.press("Enter")
            page.locator("#result_list a.remove-request").first.click()
            page.locator("dialog[open] .record-confirm button").wait_for()
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="hidden")
            parent = page.get_by_text("Example Parent").first
            self.assertEqual(parent.inner_text(), "EXAMPLE PARENT")
            self.assertIn("CHILD 0", page.locator("#result_list .field-children").first.inner_text())
            parent.click()
            page.locator(".family-summary").wait_for()
            self.assertEqual(
                page.locator(".family-name").all_inner_texts(),
                ["EXAMPLE PARENT", "CHILD 0", "CHILD 1"],
            )
            self.assertEqual(page.locator('.family-summary a[href*="/review-identity/"]').count(), 2)
            self.assertEqual(page.locator(".family-course").count(), 4)
            page.locator(".office-language button").click()
            page.locator("html[dir=rtl] .family-summary").wait_for()
            for width in (1366, 390):
                page.set_viewport_size({"width": width, "height": 800})
                page.wait_for_function(
                    """() => {
                        const el = document.querySelector('.family-summary');
                        const bounds = el.getBoundingClientRect();
                        return el.scrollWidth <= el.clientWidth && bounds.left >= 0 && bounds.right <= innerWidth;
                    }"""
                )
                for selector in (".family-days", ".family-hours", ".family-course"):
                    page.wait_for_function(
                        """selector => {
                            const el = document.querySelector(selector);
                            const box = el.getBoundingClientRect();
                            return box.width > 0 && box.left >= 0 && box.right <= innerWidth;
                        }""", arg=selector
                    )
            page.goto(self.live_server_url + "/admin/school/trial/?status__exact=all")
            for width in (390, 1366):
                page.set_viewport_size({"width": width, "height": 820})
                page.locator(".academy-list .field-parent_phone a").first.wait_for()
                self.assertEqual(page.locator(".field-communication a.wa-contact").count(), 0)
                self.assertTrue(page.locator("#result_list").evaluate("t=>t.scrollWidth<=t.parentElement.clientWidth+1"))
                page.locator("#result_list a.remove-request").first.click()
                box = page.locator("dialog[open]").bounding_box()
                self.assertAlmostEqual(box["x"] + box["width"] / 2, width / 2, delta=2)
                if width == 390:
                    page.locator("dialog[open] [data-dismiss]").click()
            page.locator("dialog[open] button").click()
            page.wait_for_url("**/admin/school/trial/?status__exact=all")
            page.locator("#result_list .field-child_name a").first.click()
            page.locator(".family-summary .parent-card").wait_for()
            self.assertEqual(page.locator(".family-summary .child-card").count(), 2)
            browser.close()
        self.assertEqual(Student.objects.count(), 6)
        self.assertEqual(Registration.objects.count(), 3)
        self.assertEqual(Contact.objects.count(), 0)
