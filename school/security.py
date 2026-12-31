"""Conservative application guardrails; no dependency on optional external services."""
import re
import secrets
import time
from datetime import timedelta

from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError
from django.db.models import F
from django.http import HttpResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import RateWindow


def consume(scope, value, window_seconds, limit):
    now = timezone.now()
    key = salted_hmac("rate-window:" + scope, value + ":" + str(int(time.time()) // window_seconds)).hexdigest()
    RateWindow.objects.filter(expires__lt=now).delete()
    RateWindow.objects.get_or_create(bucket=key, defaults={"expires": now + timedelta(seconds=window_seconds + 60)})
    return bool(RateWindow.objects.filter(pk=key, count__lt=limit).update(count=F("count") + 1))


class GuardedAdminLogin(AdminAuthenticationForm):
    def clean(self):
        # CSRF validation runs before the form. Keep Axes' failure-specific
        # username/IP protection; independent short rate windows expire and
        # do not change a user's active state or password.
        name = self.cleaned_data.get("username", "").strip().casefold()
        ip = self.request.META.get("REMOTE_ADDR", "unknown") if self.request else "unknown"
        if name and (not consume("login-ip", ip, 600, 30) or not consume("login-account", name, 600, 20)):
            raise ValidationError("Trop de tentatives. Réessayez dans quelques minutes. / محاولات كثيرة، حاول لاحقاً.")
        return super().clean()


def guardrails(get_response):
    def middleware(request):
        nonce = secrets.token_urlsafe(24)
        request.csp_nonce = nonce
        is_admin = request.path_info.startswith("/admin")
        form = re.fullmatch(r"/(ar|fr|en)/(apply|careers|feedback)/", request.path_info)
        if request.method == "POST" and form:
            try:
                limit = 2_300_000 if form.group(2) == "careers" else 300_000
                too_large = int(request.META.get("CONTENT_LENGTH") or 0) > limit
            except (ValueError, TypeError):
                too_large = True
            if too_large:
                response = HttpResponse("Request too large / الطلب كبير جداً", status=413)
            else:
                response = get_response(request)
        else:
            response = get_response(request)
        baseline = "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        public = f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; frame-src 'none'; {baseline}"
        if re.fullmatch(r"/(ar|fr|en)/", request.path_info):
            public = public.replace("frame-src 'none'", "frame-src https://www.instagram.com")
        if form and form.group(2) == "feedback":
            public = public.replace("script-src 'self'", "script-src 'self' https://challenges.cloudflare.com").replace("frame-src 'none'", "frame-src https://challenges.cloudflare.com").replace("connect-src 'self'", "connect-src 'self' https://challenges.cloudflare.com")
        if is_admin:
            # Unfold uses inline framework scripts. Enforce the compatible
            # isolation directives; test stricter script policy in staging
            # before restricting framework script execution.
            response.setdefault("Content-Security-Policy", baseline)
        else:
            response.setdefault("Content-Security-Policy", public)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        return response
    return middleware
