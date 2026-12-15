from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from academy.cloud import Edge, Images, database


class CloudAdapters(SimpleTestCase):
    def test_database(self):
        config = database(
            "postgresql://owner:p%40ss@db.example.org/academy?sslmode=disable"
        )
        self.assertEqual(config["PASSWORD"], "p@ss")
        self.assertEqual(config["OPTIONS"]["sslmode"], "verify-full")
        self.assertEqual(
            config["OPTIONS"]["sslrootcert"], "/etc/ssl/certs/ca-certificates.crt"
        )
        self.assertEqual(
            database("psql 'postgresql://owner:p%40ss@db.example.org/academy'"), config
        )
        with self.assertRaises(ValueError):
            database("sqlite:///app.db")

    @override_settings(
        ALLOWED_HOSTS=["academy.example.org"],
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    )
    def test_proxy(self):
        request = RequestFactory().get(
            "/",
            HTTP_HOST="internal",
            HTTP_X_ACADEMY_HOST="academy.example.org",
            HTTP_X_ACADEMY_IP="192.0.2.1",
        )
        result = Edge(lambda r: (r.build_absolute_uri(), r.META["REMOTE_ADDR"]))(
            request
        )
        self.assertEqual(result, ("https://academy.example.org/", "192.0.2.1"))

    @patch("academy.cloud.requests.put")
    def test_storage(self, put):
        path = "public/" + "a" * 32 + ".webp"
        store = Images()
        put.return_value.status_code = 201
        self.assertEqual(
            store.url(store.save(path, ContentFile(b"image"))), "/media/" + path
        )
        self.assertEqual(put.call_args.args[0], "http://images.internal/" + path)
        put.return_value.status_code = 500
        with self.assertRaises(OSError):
            store.save(path, ContentFile(b"image"))
        with self.assertRaises(ValueError):
            store.save("public/index.html", ContentFile(b"invalid"))


class AdminBootstrap(TestCase):
    def test_validation_and_recovery(self):
        import os
        import secrets
        from cloudflare.start import bootstrap_admin
        from django.contrib.auth import get_user_model

        user = get_user_model()
        password = secrets.token_urlsafe(32)
        with patch.dict(
            os.environ,
            ADMIN_USERNAME="operator",
            ADMIN_EMAIL="operator@example.org",
            ADMIN_PASSWORD=password,
        ):
            for key, value, expected in [
                ("ADMIN_EMAIL", "", "ADMIN-EMAIL-MISSING"),
                ("ADMIN_EMAIL", "bad", "ADMIN-EMAIL-FORMAT"),
                ("ADMIN_USERNAME", "bad name", "ADMIN-USERNAME-FORMAT"),
                ("ADMIN_PASSWORD", "123", "ADMIN-PASSWORD-SHORT"),
                ("ADMIN_PASSWORD", "", "ADMIN-PASSWORD-MISSING"),
            ]:
                with patch.dict(os.environ, {key: value}):
                    self.assertEqual(bootstrap_admin(), expected)
                    self.assertFalse(user.objects.exists())
            self.assertIsNone(bootstrap_admin())
            with patch.dict(os.environ, ADMIN_PASSWORD=secrets.token_urlsafe(32)):
                self.assertIsNone(bootstrap_admin())
            self.assertTrue(
                user.objects.get(is_superuser=True).check_password(password)
            )
