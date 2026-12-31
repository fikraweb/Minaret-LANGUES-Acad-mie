from django.test import TestCase


class AmbassadorTests(TestCase):
    def test_ordered_links_without_initial_third_party_frames(self):
        codes = "DfIfpoxIWCs Der6sVjxjDE Dew5P8vIdVh Dg5hOkKhGGt Dg2weOco-jj DgU8ZCKR41B".split()
        for lang in ("fr", "ar", "en"):
            home = self.client.get(f"/{lang}/")
            self.assertContains(home, 'href="https://www.instagram.com/reel/', count=7)
            self.assertNotContains(home, "<iframe")
            self.assertContains(home, 'class="reel-progress"', count=1)
            self.assertContains(home, 'class="reel-dialog-instagram"', count=1)
            self.assertContains(home, 'class="reel-dialog-close"', count=1)
            self.assertEqual([url.split("/")[4] for url in home.context["reels"]], codes)
            self.assertContains(home, 'aria-controls="reels"', count=2)
            self.assertEqual(home.context["reels"][1], "https://www.instagram.com/reel/Der6sVjxjDE/?utm_source=ig_web_copy_link&lqvp=MzRlODBiNWFlZA==&avpt=MzRlODBiNWFlZA==")
            for i, (link, poster) in enumerate(home.context["reel_cards"]):
                self.assertEqual(link, home.context["reels"][i])
                self.assertIn(f"/reels/{codes[i]}.", poster)
                self.assertContains(home, f'src="{poster}" alt="" loading="lazy"')
            self.assertContains(home, '<a class="reel-cover" href=', count=1)
            self.assertContains(home, '<button class="reel-cover" type="button" hidden aria-haspopup="dialog" aria-label=', count=5)
            self.assertContains(home, 'class="reel-link"', count=6)
            if lang == "fr":
                self.assertContains(home, "Les Ambassadeurs de Minaret Langues")
            self.assertIn("frame-src https://www.instagram.com", home["Content-Security-Policy"])
            listing = self.client.get(f"/{lang}/programs/")
            self.assertNotContains(listing, "ambassadors-title")
            self.assertIn("frame-src 'none'", listing["Content-Security-Policy"])
