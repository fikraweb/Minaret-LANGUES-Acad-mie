import uuid

import requests
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_http_methods

from .delivery import mail_status, send_email
from .mail_content import ADMIN_EMAIL, letter
from .office_language import bilingual


class LetterForm(forms.Form):
    recipient = forms.EmailField(max_length=254)
    subject = forms.CharField(max_length=160)
    body = forms.CharField(
        max_length=12000, widget=forms.Textarea(attrs={"rows": 8, "dir": "auto"})
    )
    language = forms.ChoiceField(
        choices=[("ar", "العربية"), ("fr", "Français"), ("en", "English")]
    )

    def clean_subject(self):
        subject = self.cleaned_data["subject"]
        if "\n" in subject or "\r" in subject:
            raise forms.ValidationError("Invalid subject")
        return subject


@require_http_methods(["GET", "POST"])
def compose(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    initial = {}
    if request.GET.get("sample") == "trial":
        initial = {
            "language": "ar",
            "subject": "[TEST] تأكيد موعد الحصة التجريبية",
            "body": (
                "السلام عليكم ورحمة الله وبركاته،\n\n"
                "هذه رسالة اختبار لمعاينة تأكيد موعد الحصة التجريبية.\n"
                "موعد توضيحي من الساعة 17:00 إلى 18:00 بتوقيت المغرب.\n\n"
                "لم يتم حجز حصة فعلية، ولا يلزمكم اتخاذ أي إجراء.\n\n"
                "مع خالص التقدير والاحترام،"
            ),
        }
    form = LetterForm(
        request.POST if request.method == "POST" else None, initial=initial
    )
    ticket = uuid.uuid4().hex
    status = mail_status()
    ready = status == "ready"
    if ready and request.POST.get("action") == "send" and form.is_valid():
        data = form.cleaned_data
        recipient = data["recipient"]
        content = letter(data["subject"], data["body"], data["language"])
        ticket = request.POST.get("ticket") or ticket
        key = salted_hmac(
            "admin-letter", repr((request.user.pk, ticket, recipient, content))
        ).hexdigest()
        try:
            send_email(recipient, content, key=key)
        except requests.HTTPError as exc:
            code = exc.response.status_code
            messages.error(
                request,
                bilingual(
                    f"Envoi refusé par Resend (HTTP {code}).",
                    f"رفضت خدمة Resend طلب الإرسال (HTTP {code}).",
                ),
            )
        except (requests.RequestException, ValueError, AttributeError):
            messages.error(
                request,
                bilingual(
                    "Envoi non confirmé. Réessayez ici.",
                    "تعذر تأكيد الإرسال. أعد المحاولة من هنا.",
                ),
            )
        else:
            messages.success(
                request,
                bilingual(
                    "Envoi accepté pour ",
                    "قبل مزود البريد الرسالة الموجهة إلى ",
                )
                + recipient,
            )
            return redirect("compose")
    return render(
        request,
        "admin/compose.html",
        {
            **admin.site.each_context(request),
            "title": bilingual("Nouveau message", "رسالة جديدة"),
            "form": form,
            "sender": ADMIN_EMAIL,
            "ticket": ticket,
            "ready": ready,
            "status": status,
        },
    )
