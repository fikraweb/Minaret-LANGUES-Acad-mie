"""Scroll/return regression checks; run explicitly with the browser test target."""
import os
import time
from urllib.parse import urlparse
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import sync_playwright
from school.models import Program
from school.seo import PAGES


def wait_until(predicate, timeout=3):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if predicate():
            return
        time.sleep(.04)
    raise AssertionError("Timed out waiting for scroll/history state")


class ReelScrollTests(StaticLiveServerTestCase):
    serialized_rollback = True

    def test_public_pages_and_ambassador_scroll(self):
        root = self.live_server_url
        pages = [*PAGES, *(f"programs/{pk}/" for pk in Program.objects.values_list("pk", flat=True))]
        if os.getenv("MINARET_SCROLL_QUICK"):
            pages = ["", "about/"]
        with sync_playwright() as pw:
            executable = os.getenv("MINARET_CHROMIUM", "/tmp/chromium")
            browser = pw.chromium.launch(executable_path=executable, args=["--no-sandbox", "--mute-audio"])
            languages = ("ar",) if os.getenv("MINARET_SCROLL_QUICK") else ("ar", "fr", "en")
            sizes = ((1440, 900, False), (390, 700, True)) if os.getenv("MINARET_SCROLL_QUICK") else ((1440, 900, False), (390, 844, True), (360, 800, True), (320, 568, True))
            for lang in languages:
                for width, height, mobile in sizes:
                    with self.subTest(lang=lang, width=width):
                        context = browser.new_context(
                            viewport={"width": width, "height": height}, is_mobile=mobile,
                            has_touch=mobile, reduced_motion="no-preference" if os.getenv("MINARET_SCROLL_MOTION") else "reduce",
                        )
                        # External embeds are isolated from this regression test; no media
                        # is downloaded, played, or rehosted. All site assets are real.
                        context.route("**/*", lambda route: route.continue_()
                            if route.request.url.startswith(root)
                            else route.fulfill(status=200, content_type="text/html",
                                               body="<title>External frame test fixture</title>"))
                        page = context.new_page()
                        page.set_default_timeout(6000)
                        for path in pages:
                            response = page.goto(f"{root}/{lang}/{path}", wait_until="domcontentloaded")
                            self.assertEqual(response.status, 200, path)
                            page.evaluate("document.fonts.ready")
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), path)
                            page.evaluate("window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'})")
                            wait_until(lambda: page.evaluate("scrollY+innerHeight>=document.documentElement.scrollHeight-3"))
                            page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
                            wait_until(lambda: page.evaluate("scrollY<2"))
                        # Ensure that the preceding browser entry is a different page.
                        page.goto(f"{root}/{lang}/about/")
                        page.goto(f"{root}/{lang}/", wait_until="domcontentloaded")
                        section = page.locator(".ambassadors")
                        rail = section.locator("ol")
                        cards = section.locator("li")
                        prev, nxt = section.locator(".reel-controls button").all()
                        pos = lambda: abs(rail.evaluate("e=>e.scrollLeft"))
                        y = lambda: page.evaluate("scrollY")
                        section.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                        wait_until(lambda:y()>100)
                        nxt.click()
                        wait_until(lambda:pos()>90)
                        prev.click()
                        wait_until(lambda:pos()<3)
                        rail.focus()
                        rail.press("ArrowLeft" if lang=="ar" else "ArrowRight")
                        wait_until(lambda:pos()>90)
                        rail.press("ArrowRight" if lang=="ar" else "ArrowLeft")
                        wait_until(lambda:pos()<3)
                        # A vertical wheel over the horizontal carousel must scroll the site.
                        section.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                        box = rail.bounding_box()
                        page.mouse.move(box["x"]+box["width"]/2, min(height-55,box["y"]+box["height"]*.4))
                        before = y()
                        page.mouse.wheel(0, 240)
                        wait_until(lambda:y()>before+30)
                        # Horizontal trackpad/wheel and genuine touchscreen swipes.
                        section.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                        box=rail.bounding_box()
                        page.mouse.move(box["x"]+box["width"]/2,min(height-55,box["y"]+box["height"]*.4))
                        page.mouse.wheel(-400 if lang=="ar" else 400,0)
                        wait_until(lambda:pos()>80)
                        # Let the native wheel animation settle, then reverse it just
                        # as a user would; resetting mid-gesture races the compositor.
                        time.sleep(.45)
                        page.mouse.wheel(1000 if lang=="ar" else -1000,0)
                        wait_until(lambda:pos()<3)
                        time.sleep(.35)
                        if mobile:
                            session=context.new_cdp_session(page)
                            section.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                            box=rail.bounding_box()
                            touch_y=int(min(height-70,box["y"]+box["height"]*.4))
                            xs=list(range(width-35,35,-18))
                            if lang=="ar":xs.reverse()
                            for i,x in enumerate(xs):
                                session.send("Input.dispatchTouchEvent",{"type":"touchStart" if i==0 else "touchMove","touchPoints":[{"x":x,"y":touch_y}]})
                                time.sleep(.022)
                            session.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                            wait_until(lambda:pos()>80)
                            # Vertical touch gestures over the same cards must keep
                            # moving the page, not get trapped in the horizontal rail.
                            section.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                            box=rail.bounding_box()
                            start_y=int(min(height-55,max(220,box["y"]+box["height"]*.65)))
                            start_scroll=y()
                            for i,ty in enumerate(range(start_y,start_y-156,-20)):
                                session.send("Input.dispatchTouchEvent",{"type":"touchStart" if i==0 else "touchMove","touchPoints":[{"x":width//2,"y":ty}]})
                                time.sleep(.022)
                            session.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                            wait_until(lambda:y()>start_scroll+30)
                        card=cards.nth(3)
                        opener=card.locator("button")
                        card.evaluate("e=>e.scrollIntoView({block:'center',inline:'center',behavior:'instant'})")
                        time.sleep(.15)
                        initial_url=page.url
                        dialog=section.locator("dialog")
                        def show():
                            card.evaluate("e=>e.scrollIntoView({block:'center',inline:'center',behavior:'instant'})")
                            time.sleep(.1)
                            # Playwright click may itself scroll; centre visibility is pre-established.
                            saved_y,saved_x=y(),rail.evaluate("e=>e.scrollLeft")
                            opener.click()
                            wait_until(lambda:dialog.evaluate("d=>d.open"))
                            self.assertTrue(page.evaluate("document.documentElement.classList.contains('reel-modal-open')"))
                            self.assertEqual(page.url,initial_url)
                            if os.getenv("MINARET_SCROLL_QUICK"): print("OPEN",page.evaluate("[history.length,history.state,location.href]"),flush=True)
                            return saved_y,saved_x
                        def verify_closed(saved):
                            wait_until(lambda:not dialog.evaluate("d=>d.open"))
                            wait_until(lambda:abs(y()-saved[0])<=2 and abs(rail.evaluate("e=>e.scrollLeft")-saved[1])<=3)
                            self.assertFalse(page.evaluate("document.documentElement.classList.contains('reel-modal-open')"))
                            self.assertEqual(dialog.locator("iframe").count(),0)
                            self.assertTrue(opener.evaluate("e=>document.activeElement===e"))
                            self.assertEqual(page.url,initial_url)
                            if os.getenv("MINARET_SCROLL_QUICK"): print("CLOSED",page.evaluate("[history.length,history.state,location.href]"),flush=True)
                        saved=show()
                        # Interior click must not be mistaken for backdrop click.
                        bar=dialog.locator(".reel-dialog-toolbar").bounding_box()
                        page.mouse.click(bar["x"]+bar["width"]/2,bar["y"]+bar["height"]/2)
                        self.assertTrue(dialog.evaluate("d=>d.open"))
                        # Outside click/tap dismisses. On a narrow viewport the margin is small.
                        if mobile: page.touchscreen.tap(1,1)
                        else: page.mouse.click(2,2)
                        verify_closed(saved)
                        saved=show();page.evaluate("history.back()");verify_closed(saved)
                        # Forward is safe: reopen, Back returns to the identical location.
                        page.evaluate("history.forward()");wait_until(lambda:dialog.evaluate("d=>d.open"))
                        page.evaluate("history.back()");verify_closed(saved)
                        saved=show();dialog.locator(".reel-dialog-close").click();verify_closed(saved)
                        saved=show();page.keyboard.press("Escape");verify_closed(saved)
                        # Second video is a direct new-tab link and must leave this scroll unchanged.
                        second=cards.nth(1).locator("a.reel-cover")
                        second.evaluate("e=>e.scrollIntoView({block:'center',inline:'center',behavior:'instant'})")
                        saved=(y(),rail.evaluate("e=>e.scrollLeft"))
                        with context.expect_page() as opened: second.click()
                        popup=opened.value;popup.wait_for_load_state()
                        self.assertIn("/reel/Der6sVjxjDE/",urlparse(popup.url).path)
                        popup.close()
                        self.assertFalse(dialog.evaluate("d=>d.open"))
                        self.assertLessEqual(abs(y()-saved[0]),2)
                        self.assertLessEqual(abs(rail.evaluate("e=>e.scrollLeft")-saved[1]),3)
                        # No stale history entry from repeated opens/closures.
                        page.go_back(wait_until="domcontentloaded", timeout=12000)
                        wait_until(lambda: page.url.rstrip("/").endswith("/about"), timeout=10)
                        context.close()
                        print(lang,width,len(pages),"public routes and reel scroll/history PASS",flush=True)
            browser.close()
