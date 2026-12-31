from django.test import TestCase


class AmbassadorTests(TestCase):
    def test_ordered_links_without_initial_third_party_frames(self):
        codes = "DfIfpoxIWCs Der6sVjxjDE Dew5P8vIdVh Dg5hOkKhGGt Dg2weOco-jj DgU8ZCKR41B".split()
        for lang in ("fr", "ar", "en"):
            home = self.client.get(f"/{lang}/")
            self.assertContains(home, 'href="https://www.instagram.com/reel/', count=6)
            self.assertNotContains(home, "<iframe")
            self.assertEqual([url.split("/")[4] for url in home.context["reels"]], codes)
            if lang == "fr":
                self.assertContains(home, "Les Ambassadeurs de Minaret Langues")
            self.assertIn("frame-src https://www.instagram.com", home["Content-Security-Policy"])
            listing = self.client.get(f"/{lang}/programs/")
            self.assertNotContains(listing, "ambassadors-title")
            self.assertIn("frame-src 'none'", listing["Content-Security-Policy"])
