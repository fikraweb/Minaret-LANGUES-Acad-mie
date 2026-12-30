from datetime import date, time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse

from .models import (
    FAQ,
    Admission,
    Enrollment,
    LessonSlot,
    Notification,
    Parent,
    Program,
    Registration,
    Student,
    Teacher,
    Trial,
)
from .pupil_office import queue
from .test_admissions import ACCEPT, LIST, family, url


def new_pair():
    parent = Parent.objects.create(
        name="Parent Test",
        email="family@example.org",
        country="MA",
        timezone="Africa/Casablanca",
        language="fr",
    )
    reg = Registration.objects.create(parent=parent)
    for name in ("Lina Demo", "Jad Demo"):
        child = Student.objects.create(name=name, birth=date(2017, 2, 1))
        entry = Enrollment.objects.create(student=child, request=reg)
        Trial.objects.create(student=child, parent=parent)
    return entry


class Remove(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_superuser("owner")
        self.client.force_login(self.actor)
        self.entry = new_pair()
        self.path = reverse("pupil_remove", args=[self.entry.pk])
        self.trial = self.entry.student.trial
        self.sibling = Trial.objects.exclude(pk=self.trial.pk).get()

    def form(self):
        return {
            "preview": self.client.get(self.path).context["preview"],
            "number": self.trial.pk,
            "confirm": "yes",
        }

    def test_new_child_scope(self):
        self.assertContains(self.client.get("/admin/pupils/new/?q=Jad"), self.path)
        form = self.form()
        self.assertEqual(queue("new").count(), 2)
        notice = Notification.objects.create(request=self.entry.request)
        self.assertEqual(self.client.post(self.path, form).status_code, 302)
        self.assertEqual(Parent.objects.get(), self.sibling.parent)
        self.assertEqual(Registration.objects.get(), self.entry.request)
        self.assertEqual(Student.objects.get(), self.sibling.student)
        self.assertEqual(self.sibling.history.count(), 1)
        self.assertEqual(Notification.objects.get(), notice)
        self.assertEqual(self.client.get("/admin/").context["cards"][0][1], 1)
        self.assertEqual(self.client.post(self.path, form).status_code, 404)

    def test_shared_legacy_stale(self):
        form = self.form()
        self.assertEqual(
            self.client.post(self.path, dict(form, confirm="no")).status_code, 403
        )
        Notification.objects.create(trial=self.trial)
        self.assertEqual(self.client.post(self.path, form).status_code, 403)
        Enrollment.objects.filter(pk=self.entry.pk).update(identity_status="legacy")
        self.assertEqual(self.client.get(self.path).status_code, 403)
        Enrollment.objects.filter(pk=self.entry.pk).update(identity_status="pending")
        Enrollment.objects.create(
            student=self.entry.student,
            request=Registration.objects.create(parent=Parent.objects.create()),
        )
        self.assertEqual(self.client.post(self.path, form).status_code, 403)
        self.assertEqual(Student.objects.count(), 2)

    def test_auth(self):
        form = self.form()
        self.assertEqual(Client().get(self.path).status_code, 302)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.actor)
        self.assertEqual(csrf.post(self.path, form).status_code, 403)
        staff = get_user_model().objects.create_user("operator", is_staff=True)
        staff.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="school").exclude(
                codename__in=["purge_refused_pupil", "archive_admission"]
            )
        )
        self.client.force_login(staff)
        self.assertNotContains(self.client.get("/admin/pupils/new/"), self.path)
        self.assertEqual(self.client.post(self.path, form).status_code, 403)
        a, _ = family()
        self.client.post(url(a), ACCEPT)
        path = reverse(
            "admin:school_admission_roster", args=[Admission.objects.get().pk]
        )
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertNotContains(self.client.get(LIST), path)

    def test_roster(self):
        a, b = family()
        self.client.post(url(a), ACCEPT)
        obj = Admission.objects.get()
        slot = LessonSlot.objects.create(
            admission=obj,
            teacher=a.teacher,
            program=Program.objects.first(),
            day=1,
            start=time(11),
            timezone="Europe/Paris",
        )
        path = reverse("admin:school_admission_roster", args=[obj.pk])
        self.assertContains(self.client.get(LIST), path)
        self.assertEqual(
            self.client.post(f"{LIST}{obj.pk}/delete/", {"post": "yes"}).status_code,
            403,
        )
        form = {"proof": self.client.get(path).context["proof"], "confirm": "yes"}
        self.assertIsNone(Admission.objects.get().archived_at)
        for data in ({}, dict(form, confirm="no"), dict(form, proof="invalid")):
            self.assertEqual(self.client.post(path, data).status_code, 403)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.actor)
        self.assertEqual(csrf.post(path, form).status_code, 403)
        self.assertEqual(self.client.post(path, form).status_code, 302)
        self.assertEqual(self.client.post(path, form).status_code, 403)
        self.assertNotContains(self.client.get(LIST), a.student.name)
        self.assertContains(
            self.client.get(LIST + "?roster=archived&q=Nour"), a.student.name
        )
        self.assertEqual(self.client.get("/admin/").context["cards"][2][1], 0)
        self.assertEqual(LessonSlot.objects.get(), slot)
        self.assertEqual(a.history.count(), 1)
        self.assertFalse(queue("new").filter(student=a.student).exists())
        self.assertEqual(queue("waiting").get().student, b.student)
        self.assertEqual(
            self.client.post(
                path,
                {"proof": self.client.get(path).context["proof"], "confirm": "yes"},
            ).status_code,
            302,
        )
        self.assertEqual(self.client.get("/admin/").context["cards"][2][1], 1)
        self.assertEqual(LessonSlot.objects.get(), slot)

    def test_catalogs(self):
        a, _ = family()
        for obj in (a.teacher, Program.objects.first()):
            path = reverse(f"admin:school_{obj._meta.model_name}_delete", args=[obj.pk])
            page = self.client.get(path)
            self.assertTrue(page.context["protected"])
            self.client.post(path, {"proof": page.context["proof"], "post": "yes"})
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
        for cls in (Teacher, Program, FAQ):
            obj = cls.objects.create(fr="Essai", ar="تجربة", en="Test")
            path = reverse(f"admin:school_{obj._meta.model_name}_delete", args=[obj.pk])
            self.client.cookies["minaret_admin_language"] = "ar"
            self.assertContains(
                self.client.get(
                    reverse(f"admin:school_{obj._meta.model_name}_changelist")
                    + "?q=تجربة"
                ),
                path,
            )
            page = self.client.get(path)
            self.assertContains(page, "تجربة")
            result = self.client.post(
                path, {"proof": page.context["proof"], "post": "yes"}
            )
            self.assertEqual(result.status_code, 302)
            self.assertFalse(cls.objects.filter(pk=obj.pk).exists())

    def test_inline_permissions(self):
        staff = get_user_model().objects.create_user("catalogue", is_staff=True)
        staff.user_permissions.add(
            *Permission.objects.filter(
                codename__in=["view_program", "delete_program"],
                content_type__app_label="school",
            )
        )
        self.client.force_login(staff)
        program = Program.objects.create(fr="Demo")
        path = reverse("admin:school_program_delete", args=[program.pk])
        page = self.client.get(path)
        self.assertTrue(page.context["perms_lacking"])
        self.client.post(path, {"proof": page.context["proof"], "post": "yes"})
        self.assertEqual(program.levels.count(), 3)
