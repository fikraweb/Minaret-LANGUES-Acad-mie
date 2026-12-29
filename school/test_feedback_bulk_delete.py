"""Only isolated synthetic Contact records; never exercise production."""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Candidate, Contact, Notification


class FeedbackBulkDeleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_superuser('bulk-owner')
        cls.reader = get_user_model().objects.create_user('bulk-reader', is_staff=True)
        cls.reader.user_permissions.add(Permission.objects.get(codename='view_contact', content_type__app_label='school'))
        cls.deleter = get_user_model().objects.create_user('bulk-deleter', is_staff=True)
        cls.deleter.user_permissions.add(*Permission.objects.filter(codename__in=['view_contact', 'delete_contact'], content_type__app_label='school'))

    def contact(self, name='Synthetic feedback', kind='complaint'):
        return Contact.objects.create(name=name, email='synthetic@example.invalid', message='Fixture only', kind=kind)

    @property
    def listing(self):
        return reverse('admin:school_contact_changelist')

    @property
    def all_url(self):
        return reverse('admin:school_contact_delete_all')

    def snapshot(self, client=None):
        response = (client or self.client).get(self.all_url)
        self.assertEqual(response.status_code, 200)
        return response.context['snapshot']

    def test_list_permissions_and_arabic_label(self):
        self.contact()
        self.assertEqual(self.client.get(self.all_url).status_code, 302)
        self.client.force_login(self.reader)
        self.assertNotContains(self.client.get(self.listing), self.all_url)
        self.assertEqual(self.client.get(self.all_url).status_code, 403)
        self.assertEqual(self.client.post(self.all_url, {'confirm': 'yes'}).status_code, 403)
        self.client.force_login(self.owner)
        self.client.cookies['minaret_admin_language'] = 'ar'
        page = self.client.get(self.listing)
        self.assertContains(page, 'حذف الكل')
        self.assertContains(page, self.all_url)
        self.assertContains(page, 'delete_selected')

    def test_delete_all_explicit_snapshot_preserves_new_and_unrelated(self):
        a = self.contact('Old complaint')
        b = self.contact('Old note', kind='note')
        old_notification = Notification.objects.create(contact=a)
        candidate = Candidate.objects.create(name='Unrelated candidate', email='candidate@example.invalid', token=uuid.uuid4(), cv=b'fixture')
        unrelated_notification = Notification.objects.create(candidate=candidate)
        self.client.force_login(self.owner)
        response = self.client.get(self.all_url)
        self.assertEqual(response.context['count'], 2)
        self.assertEqual(response.context['related_count'], 1)
        self.assertEqual(Contact.objects.count(), 2)
        self.assertContains(response, 'Cette action est définitive')
        token = response.context['snapshot']
        self.assertTrue(token)
        late = self.contact('New feedback arriving after preview')
        late_notification = Notification.objects.create(contact=late)
        response = self.client.post(self.all_url, {'snapshot': token, 'confirm': 'yes'})
        self.assertRedirects(response, self.listing)
        self.assertEqual(list(Contact.objects.values_list('pk', flat=True)), [late.pk])
        self.assertFalse(Notification.objects.filter(pk=old_notification.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=late_notification.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=unrelated_notification.pk).exists())
        self.assertTrue(Candidate.objects.filter(pk=candidate.pk).exists())
        self.assertEqual(LogEntry.objects.filter(user=self.owner, action_flag=DELETION, object_id__in=[str(a.pk), str(b.pk)]).count(), 2)
        # Replaying the confirmation cannot delete new or remaining records.
        self.assertRedirects(self.client.post(self.all_url, {'snapshot': token, 'confirm': 'yes'}), self.all_url)
        self.assertTrue(Contact.objects.filter(pk=late.pk).exists())

    def test_missing_tampered_expired_or_wrong_session_snapshot(self):
        record = self.contact()
        self.client.force_login(self.owner)
        token = self.snapshot()
        for data in ({'confirm':'yes'}, {'snapshot':token}, {'snapshot':token+'x', 'confirm':'yes'}):
            self.assertEqual(self.client.post(self.all_url, data).status_code, 400)
        other_session = Client()
        other_session.force_login(self.owner)
        self.assertEqual(other_session.post(self.all_url, {'snapshot':token, 'confirm':'yes'}).status_code, 400)
        future = (timezone.now() + timedelta(minutes=6)).timestamp()
        with patch('django.core.signing.time.time', return_value=future):
            self.assertEqual(self.client.post(self.all_url, {'snapshot':token, 'confirm':'yes'}).status_code, 400)
        self.assertTrue(Contact.objects.filter(pk=record.pk).exists())

    def test_csrf_required(self):
        record = self.contact()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        token = self.snapshot(client)
        self.assertEqual(client.post(self.all_url, {'snapshot':token, 'confirm':'yes'}).status_code, 403)
        self.assertTrue(Contact.objects.filter(pk=record.pk).exists())

    def test_permission_rechecked_for_related_records(self):
        record = self.contact()
        self.client.force_login(self.deleter)
        token = self.snapshot()
        self.assertTrue(token)
        notification = Notification.objects.create(contact=record)
        # A related object that arrives after preview must still be authorized.
        result = self.client.post(self.all_url, {'snapshot':token, 'confirm':'yes'})
        self.assertEqual(result.status_code, 403)
        self.assertTrue(Contact.objects.filter(pk=record.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=notification.pk).exists())
        response = self.client.get(self.all_url)
        self.assertTrue(response.context['perms_lacking'])
        self.assertFalse(response.context['snapshot'])

    def test_delete_selected_standard_confirmation_only_selected(self):
        record = self.contact('Selected')
        other = self.contact('Not selected', kind='note')
        self.client.force_login(self.owner)
        initial = {'action':'delete_selected', '_selected_action':[str(record.pk)], 'select_across':'0', 'index':'0'}
        result = self.client.post(self.listing, initial)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(Contact.objects.filter(pk=record.pk).exists())
        result = self.client.post(self.listing, {'action':'delete_selected', '_selected_action':[str(record.pk)], 'select_across':'0', 'post':'yes'})
        self.assertEqual(result.status_code, 302)
        self.assertFalse(Contact.objects.filter(pk=record.pk).exists())
        self.assertTrue(Contact.objects.filter(pk=other.pk).exists())

    def test_empty_snapshot_no_confirm(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.all_url)
        self.assertEqual(response.context['count'], 0)
        self.assertFalse(response.context['snapshot'])
