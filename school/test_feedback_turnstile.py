from unittest.mock import patch

import requests
from django.test import TestCase, override_settings

from .models import Contact


@override_settings(
    FEEDBACK_TURNSTILE_REQUIRED=True,
    FEEDBACK_TURNSTILE_SITE_KEY="public-test-key",
    FEEDBACK_TURNSTILE_SECRET_KEY="server-test-key",
)
class FeedbackTurnstile(TestCase):
    def payload(self, lang="en"):
        page = self.client.get(f"/{lang}/feedback/")
        return {
            "token": str(page.context["application"]["token"].value()),
            "name": "Synthetic test",
            "email": "reader@example.invalid",
            "kind": "complaint",
            "message": "Synthetic message",
        }

    def test_widget_available_in_all_languages_and_csp_is_scoped(self):
        for lang in ("ar", "fr", "en"):
            page = self.client.get(f"/{lang}/feedback/")
            self.assertContains(page, 'data-sitekey="public-test-key"')
            self.assertContains(page, 'data-action="feedback"')
            self.assertContains(page, f'data-language="{lang}"')
            self.assertNotContains(page, "server-test-key")
            self.assertContains(page, 'type="submit" disabled')
            self.assertContains(page, 'name="cf-turnstile-response"', count=1)
            self.assertContains(page, "feedback.js")
            self.assertIn("frame-src https://challenges.cloudflare.com", page["Content-Security-Policy"])
        other = self.client.get("/en/")
        self.assertNotIn("challenges.cloudflare.com", other["Content-Security-Policy"])
        self.assertNotContains(other, "cf-turnstile")

    @patch("school.views.deliver")
    @patch("school.feedback.requests.post")
    def test_missing_duplicate_overlong_token_no_write_or_email(self, post, deliver):
        payload = self.payload()
        for token in (None, "", "a" * 2049, ["first", "second"]):
            data = payload.copy()
            if token is not None:
                data["cf-turnstile-response"] = token
            response = self.client.post("/en/feedback/", data)
            self.assertContains(response, "Security verification failed", status_code=400)
            self.assertContains(response, "Synthetic message", status_code=400)
        post.assert_not_called()
        deliver.assert_not_called()
        self.assertEqual(Contact.objects.count(), 0)

    @patch("school.views.deliver")
    @patch("school.feedback.requests.post")
    def test_invalid_action_hostname_response_and_expiry_fail_closed(self, post, deliver):
        payload = {**self.payload(), "cf-turnstile-response": "opaque-token"}
        post.return_value.status_code = 200
        for result in [
            {"success": False, "error-codes": ["timeout-or-duplicate"]},
            {"success": True, "action": "other", "hostname": "testserver"},
            {"success": True, "action": "feedback", "hostname": "fake.example"},
            {"success": "true", "action": "feedback", "hostname": "testserver"},
            ["unexpected"],
        ]:
            post.return_value.json.return_value = result
            self.assertEqual(self.client.post("/en/feedback/", payload).status_code, 400)
        self.assertEqual(Contact.objects.count(), 0)
        deliver.assert_not_called()

    @patch("school.views.deliver")
    @patch("school.feedback.requests.post", side_effect=requests.Timeout)
    def test_verification_network_failure_no_write(self, post, deliver):
        payload = {**self.payload(), "cf-turnstile-response": "opaque-token"}
        self.assertEqual(self.client.post("/en/feedback/", payload).status_code, 400)
        self.assertEqual(Contact.objects.count(), 0)
        deliver.assert_not_called()

    @override_settings(FEEDBACK_TURNSTILE_SECRET_KEY="")
    @patch("school.views.deliver")
    @patch("school.feedback.requests.post")
    def test_missing_production_secret_disables_form_and_prevents_writes(self, post, deliver):
        page = self.client.get("/en/feedback/")
        self.assertContains(page, "Security verification is temporarily unavailable")
        payload = {**self.payload(), "cf-turnstile-response": "opaque-token"}
        self.assertEqual(self.client.post("/en/feedback/", payload).status_code, 503)
        self.assertEqual(Contact.objects.count(), 0)
        post.assert_not_called()
        deliver.assert_not_called()

    @patch("school.views.deliver")
    @patch("school.feedback.requests.post")
    def test_valid_token_accepts_once_and_replay_rejected(self, post, deliver):
        payload = {**self.payload("fr"), "cf-turnstile-response": "opaque-token"}
        post.return_value.status_code = 200
        post.return_value.json.side_effect = [
            {"success": True, "action": "feedback", "hostname": "testserver"},
            {"success": False, "error-codes": ["timeout-or-duplicate"]},
        ]
        self.assertEqual(self.client.post("/fr/feedback/", payload).status_code, 302)
        self.assertEqual(self.client.post("/fr/feedback/", payload).status_code, 400)
        self.assertEqual(Contact.objects.count(), 1)
        self.assertEqual(deliver.call_count, 2)
        self.assertEqual(post.call_args.kwargs["data"], {"secret": "server-test-key", "response": "opaque-token"})
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

class FeedbackEdgeAttestation(TestCase):
    @override_settings(FEEDBACK_TURNSTILE_EDGE=True, SECRET_KEY="synthetic-edge-secret",
                       ALLOWED_HOSTS=["testserver"])
    def test_encrypted_attestation_rejects_missing_tampering_wrong_scope_and_expiry(self):
        import base64
        import hashlib
        import json
        import os
        import time
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from django.conf import settings
        from django.test import RequestFactory
        from academy.cloud import Edge
        from school.feedback import turnstile_status, verify_turnstile

        outcome = {"sitekey": "test-public", "available": True, "verified": True}
        def seal(prefix="feedback ", method="POST", path="/fr/feedback/", age=0):
            key = hashlib.sha256(("academy-mail-v1:"+settings.SECRET_KEY).encode()).digest()
            iv = os.urandom(12)
            payload = json.dumps([int(time.time())-age, json.dumps(outcome)]).encode()
            encrypted = AESGCM(key).encrypt(iv, payload, f"{prefix}{method} {path}".encode())
            return base64.b64encode(iv+encrypted).decode()

        def evaluate(header, values=("opaque",)):
            request = RequestFactory().post("/fr/feedback/", {"cf-turnstile-response": values}, HTTP_X_ACADEMY_HOST="testserver",
                                            HTTP_X_ACADEMY_FEEDBACK=header)
            return Edge(lambda r: (turnstile_status(r), verify_turnstile(r)))(request)

        self.assertEqual(evaluate(seal()), (("test-public", True), True))
        for values in ([], [" "], ["a", "b"], ["x" * 2049]):
            self.assertFalse(evaluate(seal(), values)[1])
        for header in ["", json.dumps(outcome), seal(prefix=""), seal(method="GET"),
                       seal(path="/en/feedback/"), seal(age=121), seal()[:-8]+"aaaaaaaa"]:
            self.assertEqual(evaluate(header), (("", False), False))


class ArabicProgramImage(TestCase):
    def test_shared_photo_on_cards_and_program(self):
        from .models import Program

        arabic = Program.objects.get(icon="languages")
        for lang in ("ar", "fr", "en"):
            for path in ("", "programs/", f"programs/{arabic.pk}/"):
                page = self.client.get(f"/{lang}/{path}")
                self.assertContains(page, arabic.display_image_url)
                self.assertNotContains(page, "programs/languages.webp")
