from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Admission
from .test_admissions import LIST, family


class Exports(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser("export-test")
        self.client.force_login(self.user)
        self.url = reverse("admin:school_admission_pdf")

    def test_access(self):
        self.assertEqual(Client().post(self.url).status_code, 302)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(csrf.post(self.url).status_code, 403)
        self.client.force_login(
            get_user_model().objects.create_user("limited", is_staff=True)
        )
        self.assertEqual(self.client.post(self.url).status_code, 403)

    def test_empty(self):
        response = self.client.post(self.url)
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(Admission.objects.exists())

    def test_scope(self):
        from django.utils import timezone

        for t in family():
            last = Admission.objects.create(
                trial=t,
                enrollment=t.student.applications.get(),
                accepted=True,
                decided_by=self.user,
            )
        self.assertContains(self.client.get(LIST + "?q=unknown"), self.url)
        with patch(
            "school.dossier.render_to_string", return_value="<p>Test</p>"
        ) as render:
            self.client.post(self.url + "?q=unknown&p=2")
            self.assertEqual(len(render.call_args.args[1]["records"]), 2)
            Admission.objects.filter(pk=last.pk).update(archived_at=timezone.now())
            self.client.post(self.url)
            self.assertEqual(len(render.call_args.args[1]["records"]), 1)
        self.assertEqual(Admission.objects.count(), 2)

    def test_no_export_for_preview_staff_or_inconsistent_parent(self):
        from django.contrib.auth.models import Permission

        from .models import Parent, Registration

        first, rejected = family()
        for t in (first, rejected):
            Admission.objects.create(
                trial=t,
                enrollment=t.student.applications.get(),
                accepted=t == first,
                decided_by=self.user,
            )
        viewer = get_user_model().objects.create_user("reader", is_staff=True)
        viewer.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="school", codename__startswith="view_"
            )
        )
        self.client.force_login(viewer)
        page = self.client.get(LIST)
        self.assertContains(page, "Nour Demo")
        self.assertNotContains(page, self.url)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.client.force_login(self.user)
        with patch(
            "school.dossier.render_to_string", return_value="<p>Test</p>"
        ) as render:
            self.client.post(self.url)
            self.assertEqual(len(render.call_args.args[1]["records"]), 1)
        Registration.objects.filter(parent=first.parent).update(
            parent=Parent.objects.create(name="Other", timezone="UTC")
        )
        self.assertEqual(self.client.post(self.url).status_code, 403)

    def test_beyond_first_page(self):
        for _ in range(16):
            for t in family(status="scheduled"):
                Admission.objects.create(
                    trial=t,
                    enrollment=t.student.applications.get(),
                    accepted=True,
                    decided_by=self.user,
                )
        with patch(
            "school.dossier.render_to_string", return_value="<p>Test</p>"
        ) as render:
            self.client.post(self.url + "?p=2&q=absent")
            self.assertEqual(len(render.call_args.args[1]["records"]), 32)
