import io
import json
import tempfile
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from .admin import export
from .review_identity import verify_identity
from .models import (
    FAQ,
    Choice,
    Contact,
    Content,
    Enrollment,
    Notification,
    Parent,
    Program,
    Registration,
    Settings,
    Student,
    Teacher,
    Trial,
    ValidationError,
)


@patch.dict("os.environ", {"WA_TOKEN": "", "RESEND_API_KEY": ""})
class Platform(TestCase):
    def setUp(self):
        self.url = "/en/apply/"
        choices = [
            {
                "level": str(p.levels.filter(active=True).first().pk),
                "experience": "Basic",
                "goals": "Read",
            }
            for p in Program.objects.all()[:2]
        ]
        self.data = {
            "name": "Parent Test",
            "whatsapp": "+212600000000",
            "email": "test@example.org",
            "country": "MA",
            "timezone": "Africa/Casablanca",
            "consent": True,
            "days": [0, 3],
            "hours": [8, 16],
            "token": str(uuid.uuid4()),
            "children": [
                {
                    "name": n,
                    "birth": "2016-01-01",
                    "language": "English",
                    "courses": choices,
                }
                for n in ("First", "Second")
            ],
        }

    def post(self):
        return self.client.post(
            self.url, json.dumps(self.data), content_type="application/json"
        )

    def register(self):
        result = self.post()
        self.assertEqual(result.status_code, 201)
        return Registration.objects.get(reference=result.json()["reference"])

    def test_whatsapp_is_one_canonical_ascii_number_independent_of_residence(self):
        # The public API keeps one international value, not a country-code pair.
        self.data["whatsapp"] = "+390212345678"
        request = self.register()
        self.assertEqual(request.parent.whatsapp, "+390212345678")
        self.assertEqual(request.parent.country, "MA")
        for number in ("0612345678", "+212 612345678", "+212612345678 ext 9",
                       "+212٦١٢٣٤٥٦٧٨", "+212+212612345678"):
            with self.subTest(number=number):
                self.data["token"] = str(uuid.uuid4())
                self.data["whatsapp"] = number
                self.assertEqual(self.post().status_code, 400)
        self.assertEqual(Registration.objects.count(), 1)

    def test_registration_alert(self):
        Settings.objects.filter(pk=1).update(
            notify_whatsapp=True, alert_phone="+212777734170", whatsapp="+212600000001"
        )
        with (
            patch.dict(
                "os.environ",
                {
                    "WA_TOKEN": "dummy",
                    "WA_VERSION": "v23.0",
                    "WA_PHONE_ID": "123",
                    "WA_TEMPLATE": "new_registration",
                    "WA_LANGUAGE": "ar",
                    "RESEND_API_KEY": "test",
                },
            ),
            patch("school.delivery.requests.post") as post,
        ):
            post.return_value.status_code = 200
            post.return_value.json.return_value = {
                "id": "email",
                "messages": [{"id": "wamid.test"}],
            }
            record = self.register()
            self.post()
            calls = [call.kwargs["json"] for call in post.call_args_list]
            self.assertEqual(
                [c["to"] for c in calls],
                [["admissions@minaretclass.com"], "212777734170", ["test@example.org"]],
            )
            template = calls[1]["template"]
            self.assertEqual(template["language"]["code"], "ar")
            self.assertEqual(
                template["components"][0]["parameters"],
                [{"type": "text", "text": str(record.reference)}],
            )
            self.assertTrue(
                record.notification_set.filter(
                    channel="WhatsApp", state="Accepté par le fournisseur"
                ).exists()
            )

    def test_alert_settings(self):
        self.client.force_login(get_user_model().objects.create_superuser("alerts"))
        for lang in ("fr", "ar"):
            self.client.cookies["minaret_admin_language"] = lang
            page = self.client.get("/admin/school/settings/1/change/")
            self.assertContains(page, 'name="whatsapp"')
            self.assertNotContains(page, 'name="notify_whatsapp"')
            self.assertNotContains(page, 'name="alert_phone"')
            self.assertNotContains(page, "WA_TOKEN")
        Settings.objects.filter(pk=1).update(
            notify_whatsapp=True, alert_phone="+212600000002"
        )
        self.assertNotContains(self.client.get("/ar/contact/"), "212600000002")
        record = self.register()
        self.assertTrue(
            record.notification_set.filter(
                channel="WhatsApp", state="Non configuré"
            ).exists()
        )

    def test_sidebar_logout(self):
        user = get_user_model().objects.create_superuser(
            "logout-test", email="hidden@example.org"
        )
        self.client.force_login(user)
        for lang, label in (("fr", "Se déconnecter"), ("ar", "تسجيل الخروج")):
            self.client.post("/admin/language/", {"language": lang, "next": "/admin/"})
            page = self.client.get("/admin/")
            self.assertContains(page, label)
            self.assertNotContains(page, user.email)
            self.assertContains(page, 'action="/admin/logout/"')
        self.assertRedirects(
            self.client.post("/admin/logout/", {"next": "/admin/login/"}),
            "/admin/login/",
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_academy_navigation(self):
        for path in ("/ar/", "/ar/about/", "/ar/team/"):
            page = self.client.get(path)
            self.assertContains(page, ">من نحن</a>", count=1)
            self.assertContains(page, "فريقنا التربوي")
            self.assertNotContains(page, "فريقنا التعليمي")
            self.assertContains(page, "<h1", count=1)
        self.assertContains(self.client.get("/ar/about/"), "نبذة عن الأكاديمية")

    def test_public_stats(self):
        record = self.register()
        self.assertNotContains(self.client.get("/ar/"), "المتعلمون المسجلون")
        record.status = "accepted"
        record.save()
        self.assertContains(self.client.get("/ar/"), 'data-count="2"')
        Settings.objects.update(stat_students=0, stat_lessons=1234)
        page = self.client.get("/ar/")
        self.assertContains(page, 'data-count="1234"')
        self.assertNotContains(page, "المتعلمون المسجلون")

    def test_public_query_counts(self):
        for path, count in [("", 7), ("contact/", 3), ("register/", 4), ("faq/", 4)]:
            with self.assertNumQueries(count):
                self.assertEqual(self.client.get("/ar/" + path).status_code, 200)
        self.assertEqual(self.client.get("/ar/programs/0/").status_code, 404)

    def test_search_metadata(self):
        from xml.etree import ElementTree as ET

        from .seo import SITE, SITE_ALIASES, XHTML

        self.assertContains(
            self.client.get("/robots.txt"), f"Sitemap: {SITE}/sitemap.xml"
        )
        root = ET.fromstring(self.client.get("/sitemap.xml").content)
        urls = [node.text for node in root.findall(".//{*}loc")]
        self.assertEqual(
            len(urls), (11 + Program.objects.filter(active=True).count()) * 3
        )
        # Every localized URL lists itself and the same reciprocal language cluster.
        for node in root.findall(".//{*}url"):
            url = node.find("{*}loc").text
            lang, page = url.removeprefix(SITE + "/").split("/", 1)
            links = {link.attrib["hreflang"]: link.attrib["href"]
                     for link in node.findall(f"{{{XHTML}}}link")}
            self.assertEqual(links, {
                code: f"{SITE}/{code}/{page}" for code in ("ar", "fr", "en")
            } | {"x-default": f"{SITE}/ar/{page}"})
            self.assertEqual(links[lang], url)
        titles = set()
        for url in urls:
            path = url.removeprefix(SITE)
            self.assertNotIn("/admin/", path)
            response = self.client.get(path)
            self.assertContains(response, f'rel="canonical" href="{url}"')
            self.assertContains(response, 'rel="alternate" hreflang=', count=4)
            seo = response.context["seo"]
            self.assertTrue(seo["description"])
            self.assertNotIn(seo["title"], titles)
            titles.add(seo["title"])
            graph = json.loads(seo["schema"])["@graph"]
            entry = graph[-1]
            website = next(item for item in graph if item["@type"] == "WebSite")
            self.assertEqual(website["alternateName"], SITE_ALIASES)
            if path in ("/ar/", "/fr/", "/en/"):
                self.assertTrue(seo["title"].startswith("Minaret Class | "))
                self.assertEqual(entry["name"], seo["title"])
                self.assertEqual(website["name"], "Minaret Class")
                self.assertIn("MinaretClass", website["alternateName"])
                self.assertContains(response, 'property="og:site_name" content="Minaret Class"')
                self.assertRegex(response.content.decode(), r'<h1 class="hero-title">\s*<span class="kicker"><span><bdi>Minaret Class</bdi>')
                self.assertIn("Minaret Class", seo["description"])
                self.assertContains(response, "<bdi>Minaret Class</bdi>", html=True)
            self.assertEqual(entry["url"], url)
            if "/programs/" in path and not path.endswith("/programs/"):
                self.assertEqual(entry["mainEntity"]["@type"], "Course")
                self.assertEqual(entry["mainEntity"]["image"], seo["image"])
                self.assertTrue(seo["image"].endswith(response.context["course"].display_image_url))
            if path.count("/") > 2:
                self.assertContains(response, 'class="path-home"')
                self.assertEqual(
                    entry["breadcrumb"]["itemListElement"][-1]["item"], url
                )
            else:
                self.assertNotIn("breadcrumb", entry)
            if "/family-guide/" in path or "mainEntity" in entry:
                self.assertContains(response, f"/{path.split('/')[1]}/family-guide/")
        Program.objects.filter(pk=1).update(active=False)
        self.assertNotContains(self.client.get("/ar/family-guide/"), "/ar/programs/1/")
        self.assertNotContains(self.client.get("/sitemap.xml"), "/programs/1/")

    def test_home_navigation_order(self):
        for lang in ("ar", "fr", "en"):
            page = self.client.get(f"/{lang}/")
            self.assertEqual(
                [slug for slug, label in page.context["nav"]][1:3], ["about/", "faq/"]
            )
            self.assertContains(page, f'class="story-card" href="/{lang}/about/"')

    def test_academy_contacts(self):
        for lang in ("ar", "fr", "en"):
            page = self.client.get(f"/{lang}/contact/")
            for url in (
                "https://wa.me/212777734170",
                "https://www.instagram.com/______minaret_langues2023/",
                "https://www.tiktok.com/@minaretlangues0",
            ):
                self.assertContains(page, f'href="{url}"', count=2)
            self.assertNotContains(page, "mailto:")
        Settings.objects.filter(pk=1).update(email="office@example.org")
        self.assertContains(
            self.client.get("/ar/contact/"), "mailto:office@example.org", count=2
        )

    def test_program_pages(self):
        for lang in ("ar", "fr", "en"):
            overview = self.client.get(f"/{lang}/programs/")
            for duration in ("60", "30"):
                self.assertContains(overview, duration)
            for program, count in zip(
                Program.objects.order_by("pk"), (5, 4, 5, 5), strict=True
            ):
                detail = self.client.get(f"/{lang}/programs/{program.pk}/")
                self.assertContains(detail, "<li>", count=count)
                self.assertContains(detail, f"/{lang}/register/?program={program.pk}")

    def test_faq_topics(self):
        self.assertEqual(FAQ.objects.filter(active=True).count(), 33)
        for lang in ("ar", "fr", "en"):
            response = self.client.get(f"/{lang}/faq/")
            self.assertContains(response, "<details>", count=33)
            self.assertContains(response, 'id="topic-', count=9)
            self.assertNotContains(response, 'href="#topic-')
            self.assertContains(response, "TapTap Send.")
            self.assertContains(self.client.get(f"/{lang}/"), "<details>", count=5)
        FAQ.objects.filter(position=26).update(active=False)
        self.assertNotContains(self.client.get("/ar/faq/"), "Wafacash")

    def test_pages(self):
        self.assertRedirects(self.client.get("/"), "/ar/")
        for lang in ["ar", "fr", "en"]:
            for page in [
                "",
                "programs/",
                "programs/1/",
                "team/",
                "faq/",
                "privacy/",
                "about/",
                "contact/",
                "register/",
            ]:
                response = self.client.get(f"/{lang}/{page}")
                self.assertContains(
                    response, 'dir="rtl"' if lang == "ar" else 'dir="ltr"'
                )
        Program.objects.filter(pk=1).update(active=False)
        self.assertEqual(self.client.get("/ar/programs/1/").status_code, 404)

    def test_registration(self):
        r = self.register()
        self.assertEqual(r.parent.timezone, "Africa/Casablanca")
        self.assertEqual(Trial.objects.count(), 2)
        self.assertEqual(Choice.objects.count(), 4)
        self.assertCountEqual(
            Notification.objects.filter(state="Non configuré").values_list(
                "channel", flat=True
            ),
            ["Administration", "WhatsApp", "Parent"],
        )
        self.assertEqual(self.post().status_code, 400)
        self.assertEqual(Registration.objects.count(), 1)
        self.assertNotContains(self.client.get("/fr/"), r.parent.email)
        response = export(None, None, Registration.objects.all())
        self.assertIn(b"First", response.content)

    def test_unverified_registration_never_links_or_writes_alias(self):
        from .models import Identity
        first = self.register()
        original = first.pupils.get(student__name="First")
        old_student = original.student_id
        old_trial = original.student.trial.pk
        self.assertFalse(Identity.objects.exists())
        self.assertEqual(original.identity_status, "pending")
        self.client.force_login(get_user_model().objects.create_superuser("reviewer"))
        path = f"/admin/school/enrollment/{original.pk}/review-identity/"
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.post(path, {"target": old_student, "confirmed": "on"}).status_code, 302)
        original.refresh_from_db()
        self.assertEqual(original.identity_status, "verified")
        self.assertEqual(Identity.objects.filter(student_id=old_student).count(), 2)
        self.client.logout()
        self.data.update(token=str(uuid.uuid4()), email="new-contact@example.invalid")
        second = self.register()
        pending = second.pupils.get(student__name="First")
        provisional = pending.student_id
        provisional_trial = pending.student.trial.pk
        self.assertNotEqual(provisional, old_student)
        self.assertEqual(pending.identity_status, "pending")
        self.assertEqual(Identity.objects.filter(student_id=old_student).count(), 2)
        self.assertFalse(Identity.objects.filter(student_id=provisional).exists())
        path = f"/admin/school/enrollment/{pending.pk}/review-identity/"
        self.assertEqual(self.client.get(path).status_code, 302)
        clerk = get_user_model().objects.create_user("clerk_review", is_staff=True)
        self.client.force_login(clerk)
        self.assertEqual(self.client.post(path, {"target": old_student, "confirmed": "on"}).status_code, 403)
        self.client.force_login(get_user_model().objects.get(username="reviewer"))
        self.assertEqual(self.client.post(path, {"target": old_student}).status_code, 200)
        pending.refresh_from_db()
        self.assertEqual(pending.student_id, provisional)
        self.assertEqual(self.client.post(path, {"target": old_student, "confirmed": "on"}).status_code, 302)
        pending.refresh_from_db()
        self.assertEqual(pending.student_id, old_student)
        self.assertEqual(pending.identity_status, "verified")
        self.assertEqual(Trial.objects.get(pk=old_trial).status, "none")
        self.assertEqual(Trial.objects.get(pk=provisional_trial).status, "cancelled")
        self.assertTrue(Student.objects.filter(pk=provisional).exists())
        self.assertEqual(Identity.objects.filter(student_id=old_student).count(), 3)

    def test_student_only_permission_does_not_expose_family_or_trial(self):
        record = self.register()
        user = get_user_model().objects.create_user("student_reader", is_staff=True)
        user.user_permissions.add(Permission.objects.get(content_type__app_label="school", codename="view_student"))
        self.client.force_login(user)
        path = "/admin/school/student/"
        page = self.client.get(path)
        self.assertContains(page, "First")
        self.assertNotContains(page, "Parent Test")
        self.assertNotContains(page, "Africa/Casablanca")
        self.assertNotContains(page, "column-families")
        self.assertNotContains(page, "column-eligibility")
        self.assertNotContains(self.client.get(path, {"q": "Parent Test"}), "First")
        self.assertEqual(self.client.get(f"/admin/school/parent/{record.parent_id}/change/").status_code, 403)
        self.assertEqual(self.client.get(path, {"applications__request__parent__name": "Parent Test"}).status_code, 400)

    def test_pending_identity_requires_review_before_trial_confirmation(self):
        record = self.register()
        entry = record.pupils.first()
        trial = entry.student.trial
        trial.verified = True
        with self.assertRaises(ValidationError):
            trial.save()
        verify_identity(entry.pk, entry.student_id)
        trial.save()
        self.assertTrue(Trial.objects.get(pk=trial.pk).verified)

    def test_security_headers_and_oversize_request(self):
        response = self.client.get("/en/register/")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertIn("script-src 'self' 'nonce-", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertIn("camera=()", response["Permissions-Policy"])
        self.assertContains(response, 'nonce="')
        response = self.client.post(self.url, "{}", content_type="application/json", CONTENT_LENGTH="400000")
        self.assertEqual(response.status_code, 413)
        self.assertFalse(Registration.objects.exists())

    def test_unverified_recipient_email_quota(self):
        from .delivery import deliver
        record = self.register()
        with patch.dict("os.environ", {"RESEND_API_KEY": "dummy"}), patch("school.delivery.send_email") as send:
            for _ in range(4):
                event = deliver("Parent", "synthetic-quota@example.invalid", request=record)
            self.assertEqual(send.call_count, 3)
            self.assertEqual(event.state, "Limite d’envoi")

    def test_invalid_communication_language(self):
        self.data["children"][1]["language"] = "unknown"
        self.assertEqual(self.post().status_code, 400)
        self.assertFalse(Registration.objects.exists())

    def test_residence_choices(self):
        from .countries import COUNTRIES

        for lang, label in [("ar", "فلسطين"), ("fr", "Palestine"), ("en", "Palestine")]:
            choices = self.client.get(f"/{lang}/register/").context["data"]["countries"]
            self.assertEqual(choices["PS"]["label"], label)
            self.assertIn("MA", choices)
            self.assertTrue({"EH", "IL", "XK", "ZA"}.isdisjoint(choices))
        for code in ("EH", "IL", "XK", "ZA"):
            with patch.dict(
                self.data, country=code, timezone=COUNTRIES[code]["zones"][0]
            ):
                self.assertEqual(self.post().status_code, 400)

    def test_validation_and_rollback(self):
        for key, val in [
            ("timezone", "Invalid"),
            ("timezone", "Europe/Paris"),
            ("country", "XX"),
            ("consent", False),
            ("days", [-1]),
            ("email", "bad"),
            ("hours", [24]),
        ]:
            with patch.dict(self.data, {key: val}):
                self.assertEqual(self.post().status_code, 400)
        self.data["children"][-1]["birth"] = "3000-01-01"
        self.assertEqual(self.post().status_code, 400)
        self.assertFalse(Student.objects.exists())
        self.assertFalse(Parent.objects.exists())

    def verified_fixture(self, trial):
        entry = Enrollment.objects.get(student=trial.student, request__parent=trial.parent)
        verify_identity(entry.pk, trial.student_id)

    def test_trial(self):
        self.register()
        trial = Trial.objects.first()
        trial.teacher = Teacher.objects.create(fr="Fixture")
        trial.start = timezone.now()
        trial.end = trial.start + timedelta(minutes=45)
        trial.status = "pending"
        with self.assertRaises(ValidationError):
            trial.save()
        trial.end = trial.start + timedelta(hours=1)
        trial.save()
        trial.status = "scheduled"
        trial.meet = "https://meet.google.com/abc-defg-hij"
        with self.assertRaises(ValidationError):
            trial.save()
        self.verified_fixture(trial)
        trial.verified = True
        trial.save()
        trial.status = "completed"
        trial.save()
        self.assertEqual(trial.history.count(), 4)
        with self.assertRaises(DatabaseError), transaction.atomic():
            Trial.objects.filter(pk=trial.pk).update(status="none")
        with self.assertRaises(ValidationError):
            trial.save()
        self.data.update(token=str(uuid.uuid4()), email="changed@example.org")
        self.register()
        self.assertEqual(Trial.objects.count(), 4)
        self.assertEqual(Trial.objects.get(pk=trial.pk).status, "completed")
        self.assertEqual(Student.objects.count(), 4)

    def test_access(self):
        self.assertEqual(
            Client(enforce_csrf_checks=True).post(self.url, {}).status_code, 403
        )
        self.assertRedirects(self.client.get("/admin/"), "/admin/login/?next=/admin/")
        u = get_user_model().objects.create_user("limited", is_staff=True)
        self.client.force_login(u)
        self.assertEqual(self.client.get("/admin/school/student/").status_code, 403)

        self.assertNotContains(self.client.get("/admin/"), "Ajouter une matière")

    def test_admin_language(self):
        self.assertContains(self.client.get("/admin/login/"), "العربية")
        self.client.force_login(get_user_model().objects.create_superuser("manager"))
        for lang, direction, heading, field in [
            ("ar", "rtl", "لوحة التحكم", "اسم المادة"),
            ("fr", "ltr", "Tableau de bord", "nom de la matière"),
        ]:
            self.assertRedirects(
                self.client.post(
                    "/admin/language/", {"language": lang, "next": "/admin/"}
                ),
                "/admin/",
            )
            response = self.client.get("/admin/")
            self.assertContains(response, f'dir="{direction}"')
            self.assertContains(response, heading)
            self.assertContains(response, "/admin/school/contact/")
            self.assertContains(response, "/admin/school/content/")
            self.assertContains(response, "/admin/school/parent/")
            self.assertIn(
                field,
                self.client.get("/admin/school/program/add/").content.decode().lower(),
            )

    def test_add_subject(self):
        self.client.force_login(get_user_model().objects.create_superuser("director"))
        url = "/admin/school/program/add/"
        home = self.client.get("/admin/")
        self.assertNotContains(home, url)
        self.assertNotContains(home, "Bonjour")
        self.assertContains(
            self.client.get("/admin/school/program/"), "Langue néerlandaise"
        )
        for code, name in [("es", "Spanish"), ("nl", "Dutch")]:
            page = self.client.get(url, {"preset": code})
            self.assertEqual(page.context["adminform"].form.initial["en"], name)
            self.assertContains(page, 'type="text" name="ar"')
        self.assertNotContains(self.client.get(url), "standard_levels")
        fields = {
            "ar": "الإسبانية",
            "fr": "Espagnol",
            "en": "Spanish",
            "active": "on",
            "description_fr": "- Lire",
            "description_ar": "- القراءة",
            "description_en": "- Reading",
        }
        self.assertEqual(self.client.post(url, fields).status_code, 302)
        subject = Program.objects.get(fr="Espagnol")
        self.assertEqual((subject.minimum_age, subject.icon), (4, "earth"))
        for path in [url, f"/admin/school/program/{subject.pk}/change/"]:
            page = self.client.get(path)
            self.assertNotContains(page, 'name="minimum_age"')
            self.assertNotContains(page, 'name="icon"')
        self.assertContains(self.client.get("/ar/"), subject.ar)
        self.assertContains(self.client.get(f"/en/programs/{subject.pk}/"), "Reading")
        choices = self.client.get("/fr/register/").context["data"]["programs"]
        item = next(p for p in choices if p["id"] == subject.pk)
        self.assertEqual(
            [l["name"] for l in item["levels"]], ["Débutant", "Intermédiaire", "Avancé"]
        )

    def test_three_registration_levels_for_every_program(self):
        for lang, expected in {
            "ar": ["مبتدئ", "متوسط", "متقدم"],
            "fr": ["Débutant", "Intermédiaire", "Avancé"],
            "en": ["Beginner", "Intermediate", "Advanced"],
        }.items():
            programs = self.client.get(f"/{lang}/register/").context["data"]["programs"]
            self.assertEqual(len(programs), Program.objects.filter(active=True).count())
            for program in programs:
                self.assertEqual([item["name"] for item in program["levels"]], expected)
        self.data["children"][0]["courses"] = [
            {
                "level": str(p["levels"][i % 3]["id"]),
                "experience": "Test",
                "goals": "Learn",
            }
            for i, p in enumerate(programs)
        ]
        self.register()

    def test_admin(self):
        self.register()
        self.client.force_login(get_user_model().objects.create_superuser("operator"))
        self.assertNotContains(self.client.get("/admin/"), "Demandes familiales")
        self.assertContains(self.client.get("/admin/"), "Parents")
        for model in [
            Program,
            Contact,
            Student,
            Parent,
            Registration,
            Trial,
            Notification,
            Enrollment,
            Settings,
            Teacher,
            FAQ,
            Content,
        ]:
            root = "/admin/school/" + model._meta.model_name + "/"
            self.assertEqual(self.client.get(root).status_code, 200)
            if model is Parent:
                self.assertNotContains(self.client.get(root), "Parent Test")
                continue
            if model.objects.exists():
                self.assertEqual(
                    self.client.get(
                        root + str(model.objects.first().pk) + "/change/"
                    ).status_code,
                    200,
                )
        self.assertContains(
            self.client.get("/admin/school/registration/", {"q": "First"}),
            "Parent Test",
        )

    @patch("school.delivery.mail_token", return_value="test")
    @patch("school.delivery.requests.post")
    def test_feedback(self, post, token):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"id": "sent"}
        for lang, kind, word in [
            ("ar", "complaint", "شكايتكم"),
            ("fr", "note", "remarque"),
            ("en", "complaint", "complaint"),
        ]:
            url = f"/{lang}/feedback/"
            page = self.client.get(url)
            self.assertContains(page, 'name="kind"')
            self.assertIn("careers/", dict(page.context["nav"]))
            data = {
                "token": str(page.context["application"]["token"].value()),
                "name": "Test",
                "email": "person@example.org",
                "message": "Private <script>text</script>",
            }
            self.assertContains(self.client.post(url, data), 'role="alert"')
            self.assertFalse(post.called)
            data["kind"] = kind
            self.assertContains(
                self.client.post(url, data, follow=True), 'role="status"'
            )
            self.client.post(url, data)
            admin, receipt = [call.kwargs["json"] for call in post.call_args_list]
            self.assertEqual(admin["to"], ["reclamations@minaretclass.com"])
            self.assertIn(data["message"], admin["text"])
            self.assertNotIn("<script>", admin["html"])
            self.assertEqual(receipt["to"], [data["email"]])
            self.assertIn("administration@minaretclass.com", receipt["from"])
            self.assertIn(word, receipt["html"])
            self.assertNotIn("Private", receipt["text"])
            post.reset_mock()
        self.assertEqual(Contact.objects.count(), 3)

    def test_contact_and_rate(self):
        response = self.client.post(
            "/ar/contact/",
            {"name": "Test", "message": "Hi", "email": "user@example.com"},
        )
        self.assertEqual(response.status_code, 405)
        self.assertEqual(Contact.objects.count(), 0)
        for _ in range(15):
            self.client.post(self.url, "{}", content_type="application/json")
        self.assertEqual(self.post().status_code, 429)
        for path in ("feedback", "careers"):
            page = self.client.post(f"/ar/{path}/", {"name": "Keep me"})
            self.assertContains(page, 'role="alert"', status_code=429)
            self.assertContains(page, "Keep me", status_code=429)

    def test_image(self):
        with tempfile.TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            b = io.BytesIO()
            Image.new("RGB", (64, 64)).save(b, format="PNG")
            t = Teacher.objects.create(image=SimpleUploadedFile("a.png", b.getvalue()))
            self.assertTrue(t.image.name.endswith(".webp"))

    def test_request_removal(self):
        from .models import Candidate

        root = "/admin/school/"
        self.client.force_login(get_user_model().objects.create_superuser("owner"))
        self.client.cookies["minaret_admin_language"] = "ar"
        registration = self.register()
        student = Student.objects.first()
        trial = student.trial
        for record in (
            registration,
            student,
            trial,
            student.applications.first(),
            registration.notification_set.first(),
        ):
            section = record._meta.model_name
            query = "?status__exact=all" if section == "trial" else ""
            url = f"{root}{section}/{record.pk}/delete/"
            self.assertContains(self.client.get(f"{root}{section}/{query}"), url)
            confirmation = self.client.get(url)
            self.assertFalse(confirmation.context["perms_lacking"])
            self.assertFalse(confirmation.context["protected"])
        for model in (Candidate, Contact):
            fields = (
                {"token": uuid.uuid4(), "cv": b"test"} if model == Candidate else {}
            )
            record = model.objects.create(
                name="Test", email="applicant@example.org", **fields
            )
            name = model._meta.model_name
            notification = Notification.objects.create(**{name: record})
            path = f"{root}{name}/{record.pk}/delete/"
            self.assertContains(self.client.get(f"{root}{name}/"), path)
            confirmation = self.client.get(path)
            self.assertFalse(confirmation.context["perms_lacking"])
            self.assertTrue(model.objects.filter(pk=record.pk).exists())
            self.assertEqual(self.client.post(path, {"post": "yes", "proof": confirmation.context["proof"]}).status_code, 302)
            self.assertFalse(model.objects.filter(pk=record.pk).exists())
            self.assertFalse(Notification.objects.filter(pk=notification.pk).exists())
            self.assertTrue(registration.notification_set.exists())

    def test_completed_trial_blocks_related_deletion(self):
        self.client.force_login(get_user_model().objects.create_superuser("owner"))
        self.register()
        trial = Trial.objects.first()
        now = timezone.now()
        Trial.objects.filter(pk=trial.pk).update(
            status="completed", start=now, end=now + timedelta(hours=1)
        )
        self.assertEqual(self.client.post(f"/admin/school/parent/{trial.parent_id}/delete/", {"post": "yes"}).status_code, 403)
        for obj in (trial, trial.student):
            url = f"/admin/school/{obj._meta.model_name}/{obj.pk}/delete/"
            self.assertTrue(self.client.get(url).context["protected"])
            self.client.post(url, {"post": "yes"})
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())

    def test_delete_student_after_registration_removal(self):
        self.client.force_login(get_user_model().objects.create_superuser("owner"))
        registration = self.register()
        student = Student.objects.first()
        trial = student.trial
        parent_id = registration.parent_id
        registration.delete()
        self.assertEqual(self.client.get(f"/admin/school/parent/{parent_id}/change/").status_code, 302)
        for path in (f"student/{student.pk}",):
            details = self.client.get(f"/admin/school/{path}/change/")
            self.assertContains(details, "Parent Test")
            self.assertContains(details, student.name)
        url = f"/admin/school/student/{student.pk}/delete/"
        self.assertContains(self.client.get("/admin/school/student/"), url)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertTrue(Student.objects.filter(pk=student.pk).exists())
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 302)
        self.assertFalse(Trial.objects.filter(pk=trial.pk).exists())
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(Parent.objects.count(), 1)

    def test_request_removal_permissions(self):
        from .models import Candidate

        staff = get_user_model().objects.create_user("viewer", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="view_candidate"))
        self.client.force_login(staff)
        record = Candidate.objects.create(
            token=uuid.uuid4(),
            cv=b"test",
            name="Applicant",
            email="applicant@example.org",
        )
        Notification.objects.create(candidate=record)
        url = f"/admin/school/candidate/{record.pk}/delete/"
        self.assertNotContains(self.client.get("/admin/school/candidate/"), url)
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
        self.assertTrue(record.notification_set.exists())

    def test_careers_submission(self):
        from .models import Candidate

        url = "/ar/careers/"
        self.assertContains(self.client.get(url), "المادة أو اللغة")
        for lang in ("ar", "fr", "en"):
            self.assertContains(self.client.get(f"/{lang}/"), 'id="careers"')
            self.assertContains(self.client.get(f"/{lang}/careers/"), 'name="resume"')
        data = dict(
            token=str(uuid.uuid4()),
            name="Test",
            email="candidate@example.org",
            subject="English",
            experience="Teaching",
            consent="on",
        )
        pdf = b"%PDF-1.4\n%%EOF"
        with (
            patch.dict(
                "os.environ",
                {
                    "RESEND_API_KEY": "test",
                    "MAIL_FROM": "administration@minaretclass.com",
                },
            ),
            patch("school.delivery.requests.post") as send,
        ):
            send.return_value.status_code = 200
            send.return_value.json.return_value = {"id": "synthetic"}
            data["resume"] = SimpleUploadedFile("cv.pdf", b"wrong")
            self.assertContains(self.client.post(url, data), 'role="alert"')
            send.assert_not_called()
            for _ in range(2):
                data["resume"] = SimpleUploadedFile("cv.pdf", pdf)
                self.assertContains(
                    self.client.post(url, data, follow=True),
                    "تم استلام طلب ترشيحكم بنجاح",
                )
            self.assertEqual(send.call_count, 2)
            self.assertEqual(
                send.call_args_list[0].kwargs["json"]["to"],
                ["careers@minaretclass.com"],
            )
            notice = send.call_args_list[0].kwargs["json"]["html"]
            self.assertIn(data["experience"], notice)
            self.assertIn("/admin/school/candidate/", notice)
            payload = send.call_args.kwargs["json"]
            self.assertEqual(payload["to"], [data["email"]])
            self.assertEqual(payload["reply_to"], "administration@minaretclass.com")
            self.assertIn("طلب الترشيح", payload["subject"])
        candidate = Candidate.objects.get()
        self.assertTrue(candidate.notification_set.filter(channel="Candidate").exists())
        path = f"/admin/school/candidate/{candidate.pk}/"
        self.assertEqual(self.client.get(path + "cv/").status_code, 302)
        self.client.force_login(
            get_user_model().objects.create_user("clerk", is_staff=True)
        )
        self.assertEqual(self.client.get(path + "cv/").status_code, 403)
        self.client.force_login(get_user_model().objects.create_superuser("hr"))
        self.assertContains(self.client.get(path + "change/"), "CV (PDF)")
        self.assertEqual(self.client.get(path + "cv/").content, pdf)

    def test_cloud_mail_direct(self):
        import base64
        import hashlib
        import os
        import time

        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from django.conf import settings
        from django.test import RequestFactory

        from academy.cloud import Edge

        from .delivery import mail_status, send_email

        key = hashlib.sha256(
            ("academy-mail-v1:" + settings.SECRET_KEY).encode()
        ).digest()

        def envelope(timestamp):
            iv = os.urandom(12)
            data = json.dumps([timestamp, "sample"]).encode()
            return base64.b64encode(
                iv + AESGCM(key).encrypt(iv, data, b"POST /admin/compose/")
            ).decode()

        def process(request):
            self.assertNotIn("HTTP_X_ACADEMY_MAIL", request.META)
            if mail_status() == "ready":
                send_email("reader@example.org", ("Test", "Body", "Body"), key="sample")
            return mail_status()

        with (
            patch.dict(os.environ, {"CF_ACADEMY": "1"}),
            patch("school.delivery.requests.post") as send,
        ):
            send.return_value.status_code = 200
            send.return_value.json.return_value = {"id": "synthetic"}
            factory = RequestFactory()
            edge = Edge(process)
            valid = envelope(time.time())
            for payload in ["invalid", envelope(time.time() - 300)]:
                self.assertEqual(
                    edge(factory.post("/admin/compose/", HTTP_X_ACADEMY_MAIL=payload)),
                    "invalid",
                )
            self.assertEqual(
                edge(factory.get("/admin/compose/", HTTP_X_ACADEMY_MAIL=valid)),
                "invalid",
            )
            send.assert_not_called()
            self.assertEqual(
                edge(factory.post("/admin/compose/", HTTP_X_ACADEMY_MAIL=valid)),
                "ready",
            )
            self.assertEqual(mail_status(), "missing")
            send.assert_called_once()
            self.assertEqual(send.call_args.args[0], "https://api.resend.com/emails")
            self.assertEqual(
                send.call_args.kwargs["headers"],
                {"Authorization": "Bearer sample", "Idempotency-Key": "sample"},
            )
            self.assertFalse(send.call_args.kwargs["allow_redirects"])

    def test_manual_message(self):
        url = "/admin/compose/"
        self.client.force_login(
            get_user_model().objects.create_user("helper", is_staff=True)
        )
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(get_user_model().objects.create_superuser("writer"))
        data = dict(
            recipient="reader@example.org",
            subject="سلام",
            body="مرحبا\n<script>test</script>",
            language="ar",
        )
        with (
            patch.dict("os.environ", {"RESEND_API_KEY": "test"}),
            patch("school.delivery.requests.post") as send,
        ):
            send.return_value.status_code = 200
            send.return_value.json.return_value = {"id": "synthetic"}
            self.client.cookies["minaret_admin_language"] = "ar"
            page = self.client.get(url)
            self.assertContains(page, 'value="send"')
            self.assertContains(page, ">إرسال</button>")
            self.assertNotContains(page, "iframe")
            self.assertNotContains(page, "مفتاح الإرسال")
            self.assertNotContains(page, "administration@minaretclass.com")
            self.assertNotContains(page, "تم إرسال الرسالة بنجاح.")
            self.client.post(url, {**data, "action": "preview"})
            data.update(action="send", ticket=page.context["ticket"])
            self.client.post(url, {**data, "recipient": "invalid"})
            send.assert_not_called()
            sent = self.client.post(url, data, follow=True)
            self.assertContains(sent, "تم إرسال الرسالة بنجاح.", count=1)
            self.assertNotContains(self.client.get(url), "تم إرسال الرسالة بنجاح.")
            send.assert_called_once()
            payload = send.call_args.kwargs["json"]
            self.assertEqual(payload["to"], [data["recipient"]])
            self.assertIn("administration@minaretclass.com", payload["from"])
            self.assertIn("&lt;script&gt;", payload["html"])
            self.assertIn("Minaret Langues Academy", payload["html"])
            self.assertIn("prefers-color-scheme:dark", payload["html"])
            self.assertIn('class="brand-difference"', payload["html"])
            key = send.call_args.kwargs["headers"]["Idempotency-Key"]
            self.client.post(url, data)
            self.assertEqual(send.call_args.kwargs["headers"]["Idempotency-Key"], key)

    def test_candidate_receipt(self):
        from .mail_content import message

        subject, plain, html = message("Candidate")
        self.assertIn("تأكيد استلام طلب الترشيح", subject)
        self.assertIn("في حال توافق مؤهلاتكم وخبراتكم", plain)
        self.assertIn("mailto:administration@minaretclass.com", html)
        self.assertNotIn("ولي الأمر", html)
        for paragraph in plain.split("\n\n"):
            self.assertIn(paragraph, html)

    def test_registration_receipt(self):
        with (
            patch.dict(
                "os.environ",
                {
                    "RESEND_API_KEY": "test",
                    "MAIL_FROM": "administration@minaretclass.com",
                },
            ),
            patch("school.delivery.requests.post") as send,
        ):
            send.return_value.status_code = 200
            send.return_value.json.return_value = {"id": "synthetic"}
            record = self.register()
            self.post()  # replay the same submission
        receipts = [
            call.kwargs["json"]
            for call in send.call_args_list
            if call.kwargs["json"]["to"] == [record.parent.email]
        ]
        self.assertEqual(len(receipts), 1)
        mail = receipts[0]
        self.assertIn("administration@minaretclass.com", mail["from"])
        self.assertIn("تأكيد استلام طلب التسجيل", mail["subject"])
        self.assertIn('dir="rtl"', mail["html"])
        for line in mail["text"].splitlines():
            self.assertIn(line, mail["html"])
        self.assertIn("ولي الأمر الكريم،", mail["text"])
        self.assertTrue(mail["text"].endswith("فريق Minaret Langues Academy"))

    def test_delivery_failure_does_not_rollback(self):
        import requests

        with (
            patch.dict(
                "os.environ",
                {"RESEND_API_KEY": "test", "MAIL_FROM": "sender@example.org"},
            ),
            patch("school.delivery.requests.post", side_effect=requests.Timeout),
        ):
            self.register()
        self.assertTrue(Notification.objects.filter(state="Échec").exists())
        self.assertEqual(Registration.objects.count(), 1)

    def test_schedule_email(self):
        self.register()
        trial = Trial.objects.first()
        trial.parent.language = "ar"
        trial.parent.timezone = "Africa/Algiers"
        trial.parent.save()
        self.client.force_login(get_user_model().objects.create_superuser("planner"))
        url = f"/admin/school/trial/{trial.pk}/plan/"
        data = {"date": "2090-01-01", "time": "14:00"}

        def submit():
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(url, data)
            trial.refresh_from_db()

        with (
            patch("school.delivery.mail_token", return_value="test"),
            patch("school.delivery.requests.post") as post,
        ):
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"id": "sent"}
            submit()
            post.assert_called_once()
            page = self.client.get("/admin/school/trial/")
            self.assertContains(page, "https://wa.me/212600000000?text=")
            self.assertContains(page, "14%3A00")
            self.assertContains(page, "GMT%2B01%3A00")
            mail = post.call_args.kwargs["json"]
            self.assertEqual(mail["to"], [trial.parent.email])
            for part in ("html", "text"):
                for value in (
                    "01/01/2090",
                    "14:00 – 15:00",
                    "GMT+01:00",
                    trial.student.name,
                ):
                    self.assertIn(value, mail[part])
                self.assertNotIn("Google Meet", mail[part])
            submit()
            data["previous"] = trial.start.isoformat()
            submit()
            post.assert_called_once()
            data["time"] = "15:00"
            submit()
            self.assertEqual(post.call_count, 2)
            self.assertIn("تغيير", post.call_args.kwargs["json"]["subject"])
            data.update(previous=trial.start.isoformat(), time="16:00")
            post.return_value.status_code = 200
            post.return_value.json.return_value = {}
            submit()
            self.assertEqual(trial.start.hour, 15)
            self.assertTrue(trial.notification_set.filter(state="Échec").exists())

    def test_plan_trial(self):
        record = self.register()
        trial = Trial.objects.first()
        record.parent.timezone = "Asia/Kathmandu"
        record.parent.save()
        self.client.force_login(get_user_model().objects.create_superuser("planner"))
        home = self.client.get("/admin/")
        for item in ["school/notification/", "school/faq/"]:
            self.assertContains(home, item)
        self.assertNotContains(home, "Accès et sécurité")
        self.assertNotContains(home, "/admin/password_change/")
        url = f"/admin/school/trial/{trial.pk}/plan/"
        self.assertContains(self.client.get("/admin/school/student/"), url)
        self.assertContains(self.client.get(url), 'type="time"')
        self.client.post(url, {"date": "2000-01-01", "time": "10:00"})
        trial.refresh_from_db()
        self.assertEqual(trial.status, "none")
        self.assertRedirects(
            self.client.post(url, {"date": "2090-01-01", "time": "10:15"}),
            "/admin/school/trial/",
        )
        trial.refresh_from_db()
        self.assertEqual(trial.status, "pending")
        self.assertEqual(trial.start.strftime("%H:%M"), "04:30")
        self.assertEqual(trial.end - trial.start, timedelta(hours=1))
        self.assertContains(self.client.get("/admin/school/trial/"), "10:15")
        children = self.client.get("/admin/school/student/")
        self.assertContains(children, "GMT+05:45")
        self.assertNotContains(children, "À confirmer")
        for text in ("01/01/2090", "10:15"):
            self.assertContains(children, text)
        self.client.post(url, {"date": "2090-01-01", "time": "11:00"})
        trial.refresh_from_db()
        self.assertEqual(trial.start.strftime("%H:%M"), "04:30")

    def test_child_summary_and_reschedule(self):
        self.register()
        self.client.force_login(
            get_user_model().objects.create_superuser("coordinator")
        )
        trial = Trial.objects.first()
        page_url = f"/admin/school/student/{trial.student_id}/change/"
        plan = f"/admin/school/trial/{trial.pk}/plan/"
        page = self.client.get(page_url)
        self.assertContains(page, plan)
        self.assertNotContains(page, 'id="student_form"')
        self.client.post(plan, {"date": "2090-01-01", "time": "12:00"})
        trial.refresh_from_db()
        self.client.post(
            plan,
            {
                "date": "2090-01-02",
                "time": "15:00",
                "previous": trial.start.isoformat(),
            },
        )
        page = self.client.get(page_url)
        self.assertContains(page, "02/01/2090")
        self.assertContains(page, "15:00")
        self.assertContains(page, trial.parent.gmt_offset())
        self.assertNotContains(page, "À confirmer")

    def test_trial_agenda(self):
        self.register()
        self.client.force_login(get_user_model().objects.create_superuser("agenda"))
        url = "/admin/school/trial/"
        self.assertNotContains(self.client.get(url), "FIRST")
        trial = Trial.objects.get(student__name="First")
        trial.teacher = Teacher.objects.create(fr="Test")
        trial.parent.timezone = "Asia/Kathmandu"
        trial.parent.country = "NP"
        trial.parent.save()
        trial.start = timezone.datetime.fromisoformat("2027-01-01T22:00:00+00:00")
        trial.end = trial.start + timedelta(hours=1)
        trial.meet = "https://meet.google.com/abc-defg-hij"
        self.verified_fixture(trial)
        trial.verified = True
        trial.status = "scheduled"
        trial.save()
        page = self.client.get(url)
        for text in [
            "FIRST",
            "Népal",
            "Anglais",
            "02/01/2027",
            "03:45",
            Program.objects.first().fr,
        ]:
            self.assertContains(page, text)
        self.assertNotContains(page, "SECOND")
        self.assertNotContains(page, "2016-01-01")
        self.assertContains(self.client.get(url, {"status__exact": "none"}), "SECOND")
        self.assertContains(self.client.get(url, {"status__exact": "all"}), "SECOND")
        self.assertNotContains(self.client.get("/admin/school/student/"), "2016-01-01")

    def test_private_meeting(self):
        from .delivery import meeting

        self.register()
        t = Trial.objects.first()
        t.teacher = Teacher.objects.create(
            private_email="teacher@example.org", fr="Teacher"
        )
        t.start = timezone.now()
        t.end = t.start + timedelta(hours=1)
        t.meet = "https://meet.google.com/abc-defg-hij"
        self.verified_fixture(t)
        t.verified = True
        t.status = "scheduled"
        t.save()
        with patch("school.delivery.deliver") as send:
            meeting(t)
            self.assertEqual(send.call_args.args[1], t.parent.email)
            meeting(t, teacher=True)
            self.assertEqual(send.call_args.args[1], t.teacher.private_email)
        self.client.force_login(get_user_model().objects.create_superuser("dispatcher"))
        path = f"/admin/school/trial/{t.pk}/change/"
        self.assertContains(self.client.get(path), 'name="_send_link"', count=2)
        with patch("school.admin.meeting") as send:
            self.assertEqual(
                self.client.post(path, {"_send_link": "parent"}).status_code, 302
            )
            send.assert_called_once_with(t)
            self.client.post(path, {"_send_link": "teacher"})
            send.assert_called_with(t, teacher=True)
        page = self.client.get("/ar/team/")
        self.assertNotContains(page, t.teacher.private_email)
        self.assertNotContains(page, t.meet)
        t.parent.email = "new@example.org"
        t.parent.save()
        t.refresh_from_db()
        self.assertFalse(t.verified)

    def test_admin_edits(self):
        r = self.register()
        self.client.force_login(get_user_model().objects.create_superuser("manager"))
        root = "/admin/school/"
        resp = self.client.post(
            root + "faq/add/",
            {
                "fr": "Question",
                "ar": "سؤال",
                "en": "Question",
                "description_ar": "جواب",
                "description_fr": "Réponse",
                "description_en": "An answer",
                "active": "on",
                "_save": "1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertContains(self.client.get("/en/faq/"), "An answer")
        trial = Trial.objects.first()
        url = root + f"trial/{trial.pk}/change/"
        form = {
            "status": "pending",
            "start_0": "2028-01-01",
            "start_1": "10:00:00",
            "end_0": "2028-01-01",
            "end_1": "11:00:00",
            "_save": "1",
        }
        for status in ["pending", "cancelled"]:
            form["status"] = status
            ids = list(trial.history.values_list("pk", flat=True))
            form.update(
                {"history-TOTAL_FORMS": len(ids), "history-INITIAL_FORMS": len(ids)}
            )
            form.update({f"history-{index}-id": pk for index, pk in enumerate(ids)})
            result = self.client.post(url, form)
            self.assertEqual(result.status_code, 302)
            trial.refresh_from_db()
            self.assertEqual(trial.status, status)
        deletion = root + f"registration/{r.pk}/delete/"
        proof = self.client.get(deletion).context["proof"]
        result = self.client.post(deletion, {"post": "yes", "proof": proof})
        self.assertEqual(result.status_code, 302)
        self.assertFalse(Registration.objects.exists())
        self.assertEqual(Student.objects.count(), 2)

    def test_family_access(self):
        record = self.register()
        user = get_user_model().objects.create_user("parent_reader", is_staff=True)
        user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="school", codename="view_parent"
            )
        )
        self.client.force_login(user)
        self.assertNotContains(self.client.get("/admin/school/parent/"), "Parent Test")
        self.assertEqual(self.client.get(f"/admin/school/parent/{record.parent_id}/change/").status_code, 302)
        self.admit_first(record)
        for path in [
            "/admin/school/parent/",
            f"/admin/school/parent/{record.parent_id}/change/",
        ]:
            response = self.client.get(path)
            self.assertContains(response, "Parent Test")
            self.assertNotContains(response, "First")
            self.assertNotContains(response, 'class="family-summary"')

    def admit_first(self, record):
        from .models import Admission
        entry = record.pupils.get(student__name="First")
        verify_identity(entry.pk, entry.student_id)
        entry.refresh_from_db()
        trial = entry.student.trial
        trial.verified = True
        trial.booked_at = timezone.now()
        trial.save()
        Admission.objects.create(trial=trial, enrollment=entry, accepted=True,
                                 decided_by=get_user_model().objects.create_superuser("decider"))

    def test_country_and_gmt(self):
        record = self.register()
        self.admit_first(record)
        self.client.force_login(get_user_model().objects.create_superuser("locations"))
        for lang, country in [("fr", "Maroc"), ("ar", "المغرب")]:
            self.client.post("/admin/language/", {"language": lang, "next": "/admin/"})
            for page in ("parent/", f"registration/{record.pk}/change/"):
                response = self.client.get("/admin/school/" + page)
                self.assertContains(response, country)
                self.assertContains(response, record.parent.gmt_offset())
                self.assertContains(response, 'data-family-zone="Africa/Casablanca"')
                self.assertContains(response, "family-clocks.js")
        parent = record.parent
        parent.timezone = "Asia/Kathmandu"
        self.assertEqual(parent.gmt_offset(), "GMT+05:45")
        parent.timezone = "America/New_York"
        self.assertEqual(
            parent.gmt_offset(
                timezone.datetime.fromisoformat("2025-01-01T12:00:00+00:00")
            ),
            "GMT-05:00",
        )
        self.assertEqual(
            parent.gmt_offset(
                timezone.datetime.fromisoformat("2025-07-01T12:00:00+00:00")
            ),
            "GMT-04:00",
        )

    def test_parent_summary_only(self):
        record = self.register()
        self.admit_first(record)
        self.client.force_login(get_user_model().objects.create_superuser("reader"))
        path = f"/admin/school/parent/{record.parent_id}/change/"
        page = self.client.get(path)
        self.assertContains(page, 'class="parent-card"', count=2)
        self.assertNotContains(page, "Second")
        self.assertContains(page, record.parent.email)
        self.assertContains(page, "First")
        self.assertNotContains(page, 'id="parent_form"')
        self.assertNotContains(page, "Résidence et langue")
        self.assertNotContains(page, "Coordonnées")
        self.assertEqual(self.client.post(path, {"name": "New"}).status_code, 403)

    def test_registration_summary(self):
        record = self.register()
        record.hours = "08:00, 11:30"
        record.save()
        self.client.force_login(get_user_model().objects.create_superuser("planner"))
        path = f"/admin/school/registration/{record.pk}/change/"
        page = self.client.get(path)
        self.assertContains(page, "11:30", count=1)
        self.assertContains(page, "Lundi")
        self.assertNotContains(page, str(record.reference))
        self.assertNotContains(page, "Disponibilités")
        self.assertNotContains(page, 'id="id_days"')
        self.assertContains(page, 'class="family-course"', count=4)
        response = self.client.post(path, {"status": "review", "notes": "Test"})
        self.assertEqual(response.status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.status, "review")
        self.assertEqual(record.hours, "08:00, 11:30")
        self.assertEqual(record.days, "Lun, Jeu")
        self.assertEqual(record.pupils.count(), 2)

    def test_family_cards(self):
        record = self.register()
        self.client.force_login(
            get_user_model().objects.create_superuser("family_admin")
        )
        root = "/admin/school/"
        for model, obj in [
            ("registration", record),
            ("student", Student.objects.get(name="First")),
        ]:
            response = self.client.get(f"{root}{model}/{obj.pk}/change/")
            self.assertContains(response, 'class="family-summary"')
            self.assertContains(response, "https://wa.me/212600000000")
            self.assertContains(response, "First")
            self.assertContains(response, "Anglais")
            self.assertContains(response, "Second</bdi>")
            self.assertContains(response, "Basic")
            self.assertContains(response, "Read")
        self.assertContains(
            self.client.get(root + "registration/", {"q": record.parent.email}), "First"
        )
        self.client.post("/admin/language/", {"language": "ar", "next": "/admin/"})
        response = self.client.get(f"{root}registration/{record.pk}/change/")
        self.assertContains(response, "الإنجليزية")
        self.assertContains(response, "الاثنين")

    def test_admin_filters_and_export(self):
        r = self.register()
        self.client.force_login(get_user_model().objects.create_superuser("manager"))
        url = "/admin/school/registration/"
        for filters in [
            {"q": str(r.reference)},
            {"status__exact": "new"},
            {"parent__country": "MA"},
            {"pupils__choices__level__program__id__exact": 1},
        ]:
            self.assertContains(self.client.get(url, filters), "Parent Test")
        self.client.post("/admin/language/", {"language": "ar", "next": "/admin/"})
        page = self.client.get(url)
        self.assertContains(page, "عرض الملف")
        for text in (
            'name="action"',
            "_selected_action",
            "column-status",
            "المسارات الدراسية",
        ):
            self.assertNotContains(page, text)
        trials = self.client.get("/admin/school/trial/?status__exact=all")
        self.assertContains(trials, "توقيت الحصة")
        self.assertNotContains(trials, "_selected_action")
        result = self.client.post(url, {"_export_csv": "1"})
        self.assertTrue(result["Content-Type"].startswith("text/csv"))
