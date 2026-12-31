from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.utils import timezone

from .models import Admission, Contact, Notification, Parent, Registration, Student, Trial
from .test_admissions import ACCEPT, LIST, family, url
from .test_booking import setup_case
from .test_removal import new_pair

DIRECTORY = "/admin/school/parent/"
INBOX = "/admin/school/contact/"
NEW = "/admin/pupils/new/"
WAIT = "/admin/pupils/waiting/"
REQUESTS = "/admin/school/registration/"


class Selections(TestCase):
    def test_account_protection(self):
        second = get_user_model().objects.create_superuser("other")
        for user in (second, self.actor):
            response = self.client.post(f"/admin/auth/user/{user.pk}/delete/", {"post": "yes"})
            self.assertEqual(response.status_code, 403)
            self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())

    def setUp(self):
        self.actor = get_user_model().objects.create_superuser("owner")
        self.client.force_login(self.actor)

    def plan(self, path, *ids):
        data = {"_batch": "preview", "selected": ids}
        reply = self.client.post(path, data)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(len(reply.context["ids"]), len(ids))
        return dict(data, _batch="confirm", proof=reply.context["proof"], confirm="yes")

    def apply(self, path, *ids):
        self.assertEqual(self.client.post(path, self.plan(path, *ids)).status_code, 302)

    def test_guardian_follows_active_siblings_only(self):
        a, b = family("scheduled")
        home = self.client.get("/admin/")
        self.assertNotContains(home, "Dossiers familiaux")
        self.assertNotContains(home, "Demandes familiales")
        self.assertNotContains(self.client.get(DIRECTORY), a.parent.name)
        for _ in range(2):
            self.client.post(url(a), ACCEPT)
        self.assertEqual(Admission.objects.count(), 1)
        page = self.client.get(DIRECTORY)
        self.assertContains(page, a.student.name)
        self.assertNotContains(page, b.student.name)
        self.client.post(url(b), ACCEPT)
        self.assertEqual(self.client.get(DIRECTORY).context["cl"].result_count, 1)
        self.apply(LIST, a.admission.pk)
        page = self.client.get(DIRECTORY)
        self.assertNotContains(page, a.student.name)
        self.assertContains(page, b.student.name)
        self.apply(LIST, b.admission.pk)
        self.assertNotContains(self.client.get(DIRECTORY), a.parent.name)
        self.assertEqual(Parent.objects.count(), 1)
        self.apply(LIST+"?roster=archived", a.admission.pk, b.admission.pk)
        self.assertEqual(self.client.get(DIRECTORY).context["cl"].result_count, 1)

    def test_distinct_contacts_with_shared_phone(self):
        a, _ = family()
        b, _ = family()
        for t in (a, b):
            self.client.post(url(t), ACCEPT)
        self.assertEqual(self.client.get(DIRECTORY).context["cl"].result_count, 1)
        Parent.objects.filter(pk=b.parent_id).update(email="other@example.org")
        self.assertEqual(self.client.get(DIRECTORY).context["cl"].result_count, 2)

    def test_registration_protected_not_permission_error(self):
        a, b = family()
        self.client.post(url(a), ACCEPT)
        path = REQUESTS + str(a.parent.registration.pk) + "/delete/"
        self.client.cookies["minaret_admin_language"] = "ar"
        preview = self.client.get(path)
        self.assertContains(preview, "ملف محمي")
        self.assertNotContains(preview, "لا تملك صلاحية")
        self.assertEqual(self.client.post(REQUESTS, {"_batch":"preview", "selected":a.parent.registration.pk}).status_code, 302)
        self.assertEqual(Trial.objects.count(), 2)
        self.assertEqual(Admission.objects.count(), 1)
        self.assertTrue(b.student.applications.exists())

    def test_registration_scoped_permissions(self):
        reg = new_pair().request
        Notification.objects.create(request=reg)
        staff = get_user_model().objects.create_user("assistant", is_staff=True)
        staff.user_permissions.add(*Permission.objects.filter(codename__in=[
            "view_registration","delete_registration","delete_enrollment"]))
        self.client.force_login(staff)
        path = REQUESTS + str(reg.pk) + "/delete/"
        self.assertTrue(self.client.get(path).context["perms_lacking"])
        self.assertEqual(self.client.post(REQUESTS,{"_batch":"preview","selected":reg.pk}).status_code,403)
        staff.user_permissions.add(Permission.objects.get(codename="delete_notification"))
        self.apply(REQUESTS, reg.pk)
        self.assertFalse(Registration.objects.exists())
        self.assertTrue(Parent.objects.exists())
        self.assertEqual(Student.objects.count(), 2)

    def test_shared_refusal_and_active_sibling(self):
        a, b = family()
        self.client.post(url(a), ACCEPT)
        reg = a.parent.registration
        notice = Notification.objects.create(request=reg)
        self.apply(WAIT, b.student.applications.get().pk)
        self.assertTrue(Trial.objects.filter(pk=a.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=notice.pk).exists())
        self.assertEqual(Admission.objects.count(), 1)
        self.assertContains(self.client.get(DIRECTORY), a.student.name)
        self.assertNotContains(self.client.get(DIRECTORY), b.student.name)

    def test_new_multi_cancel_stale_and_repeat(self):
        entry = new_pair()
        ids = list(entry.request.pupils.values_list("pk",flat=True))
        body = self.plan(NEW, *ids)
        self.client.get(NEW)
        self.assertEqual(Student.objects.count(), 2)
        self.assertEqual(self.client.post(NEW,dict(body,confirm="no")).status_code,403)
        Notification.objects.create(trial=entry.student.trial)
        self.assertEqual(self.client.post(NEW,body).status_code,403)
        self.assertEqual(Student.objects.count(),2)
        body = self.plan(NEW,*ids)
        self.assertEqual(self.client.post(NEW,body).status_code,302)
        self.assertEqual(self.client.post(NEW,body).status_code,403)
        self.assertEqual(Student.objects.count(),0)
        self.assertEqual(Registration.objects.count(),1)

    def test_filter_csrf_and_session(self):
        one,two = (Contact.objects.create(name=n,kind="note") for n in ("Rim","Adam"))
        other = Contact.objects.create(name="Jad",kind="complaint")
        path = INBOX+"?kind__exact=note"
        body = self.plan(path,one.pk,two.pk)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.actor)
        self.assertEqual(csrf.post(path,body).status_code,403)
        self.assertEqual(self.client.post(INBOX,body).status_code,403)
        self.assertEqual(self.client.post(path,dict(body,selected=[one.pk,other.pk])).status_code,403)
        self.assertEqual(self.client.post(path,dict(body,selected=[one.pk])).status_code,403)
        self.assertEqual(Contact.objects.count(),3)
        self.assertEqual(self.client.post(path,body).status_code,302)
        self.assertEqual(Contact.objects.get(),other)

    def test_protected_and_restricted(self):
        employee = get_user_model().objects.create_user("reader",is_staff=True)
        employee.user_permissions.add(Permission.objects.get(codename="view_contact"))
        item=Contact.objects.create(name="Demo")
        for path in (DIRECTORY, "/admin/school/settings/", "/admin/school/content/"):
            self.assertEqual(self.client.post(path,{"_batch":"preview","selected":"1"}).status_code,403)
        self.client.force_login(employee)
        self.assertNotContains(self.client.get(INBOX),'id="office-selection"')
        self.assertEqual(self.client.post(INBOX,{"_batch":"preview","selected":item.pk}).status_code,403)


class Journey(TestCase):
    def test_book_then_accept(self):
        setup_case(self)
        self.assertNotContains(self.client.get(DIRECTORY),self.a.parent.name)
        self.client.post(self.path,self.data)
        self.assertContains(self.client.get(WAIT),self.entry.student.name)
        self.assertNotContains(self.client.get(NEW),self.entry.student.name)
        self.assertNotContains(self.client.get(DIRECTORY),self.a.parent.name)
        self.client.post(url(self.trial),ACCEPT)
        self.assertContains(self.client.get(DIRECTORY),self.entry.student.name)
        self.assertContains(self.client.get(LIST),self.entry.student.name)
