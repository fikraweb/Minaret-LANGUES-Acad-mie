import uuid

import requests
from django.conf import settings

from django import forms

from .models import Contact

COPY = {
    "ar": {
        "title": "الشكايات والملاحظات",
        "intro": "نصغي إليكم باهتمام. شاركونا ملاحظاتكم أو أخبرونا بما حدث لنتمكّن من مساعدتكم. سنردّ عليكم عبر البريد الإلكتروني.",
        "kind": "نوع الرسالة",
        "complaint": "شكاية",
        "note": "ملاحظة",
        "message": "نص الرسالة",
        "send": "إرسال الرسالة",
        "error": "يرجى مراجعة الحقول المحددة.",
        "challenge_error": "تعذر التحقق من الأمان. أعد المحاولة بعد إتمام التحقق.",
        "challenge_unavailable": "خدمة التحقق غير متاحة مؤقتًا. حاول لاحقًا.",
        "success": "شكرًا لتواصلكم. استلمنا رسالتكم وسنردّ عليكم في أقرب وقت ممكن.",
    },
    "fr": {
        "title": "Réclamations et remarques",
        "intro": "Votre avis compte. Partagez une remarque ou décrivez la situation pour que nous puissions vous aider. Nous vous répondrons par e-mail.",
        "kind": "Type de message",
        "complaint": "Réclamation",
        "note": "Remarque",
        "message": "Votre message",
        "send": "Envoyer le message",
        "error": "Vérifiez les champs indiqués.",
        "challenge_error": "La vérification de sécurité a échoué. Veuillez réessayer.",
        "challenge_unavailable": "La vérification est temporairement indisponible. Réessayez plus tard.",
        "success": "Merci pour votre message. Nous l’avons bien reçu et vous répondrons dans les meilleurs délais.",
    },
    "en": {
        "title": "Complaints and feedback",
        "intro": "We’re here to listen. Share your feedback or tell us what happened so we can help. We’ll respond by email.",
        "kind": "Message type",
        "complaint": "Complaint",
        "note": "Feedback",
        "message": "Your message",
        "send": "Send message",
        "error": "Please check the highlighted fields.",
        "challenge_error": "Security verification failed. Please complete the check and try again.",
        "challenge_unavailable": "Security verification is temporarily unavailable. Please try again later.",
        "success": "Thank you for reaching out. We’ve received your message and will respond as soon as possible.",
    },
}


def turnstile_required():
    return bool(
        settings.FEEDBACK_TURNSTILE_EDGE
        or settings.FEEDBACK_TURNSTILE_REQUIRED
        or settings.FEEDBACK_TURNSTILE_SITE_KEY
        or settings.FEEDBACK_TURNSTILE_SECRET_KEY
    )


def turnstile_status(request):
    if settings.FEEDBACK_TURNSTILE_EDGE:
        result = getattr(request, "feedback_turnstile", {})
        sitekey = result.get("sitekey", "")
        return sitekey, bool(sitekey and result.get("available") is True)
    sitekey = settings.FEEDBACK_TURNSTILE_SITE_KEY
    return sitekey, bool(sitekey and settings.FEEDBACK_TURNSTILE_SECRET_KEY)


def verify_turnstile(request):
    """Validate only server-side, bind the widget to feedback and the actual host."""
    if settings.FEEDBACK_TURNSTILE_EDGE:
        result = getattr(request, "feedback_turnstile", {})
        return result.get("available") is True and result.get("verified") is True
    if not turnstile_required():
        return True
    secret = settings.FEEDBACK_TURNSTILE_SECRET_KEY
    site = settings.FEEDBACK_TURNSTILE_SITE_KEY
    if not secret or not site:
        return False
    values = request.POST.getlist("cf-turnstile-response")
    if len(values) != 1 or not isinstance(values[0], str) or not 1 <= len(values[0]) <= 2048:
        return False
    try:
        result = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={"secret": secret, "response": values[0]},
            timeout=(3, 5),
            allow_redirects=False,
        )
        result.raise_for_status()
        if result.status_code != 200:
            return False
        data = result.json()
        host = request.get_host().split(":", 1)[0].rstrip(".").lower()
        return (
            isinstance(data, dict)
            and data.get("success") is True
            and data.get("action") == "feedback"
            and data.get("hostname") == host
        )
    except (requests.RequestException, ValueError, TypeError):
        # Avoid exposing or logging tokens, credentials or visitor details.
        return False


class FeedbackForm(forms.ModelForm):
    token = forms.UUIDField(initial=uuid.uuid4, widget=forms.HiddenInput)
    kind = forms.ChoiceField(widget=forms.RadioSelect)

    class Meta:
        model = Contact
        fields = ("name", "email", "kind", "message")
        widgets = {"message": forms.Textarea(attrs={"rows": 6, "dir": "auto"})}

    def __init__(self, lang, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = COPY[lang]
        self.fields["kind"].choices = [
            (key, labels[key]) for key in ("complaint", "note")
        ]


def receipt(contact):
    complaint = contact.kind == "complaint"
    if contact.language == "ar":
        item = "شكايتكم" if complaint else "ملاحظتكم"
        return (
            f"تأكيد استلام {item}",
            f"""السلام عليكم ورحمة الله وبركاته،

نشكركم على تواصلكم مع أكاديمية Minaret Langues Academy، ونقدّر ثقتكم بنا والوقت الذي خصّصتموه لمراسلتنا.

نؤكد لكم أننا استلمنا {item}. سيقرأ فريق الإدارة رسالتكم بعناية، وسنردّ عليكم عبر هذا البريد الإلكتروني في أقرب وقت ممكن.

يساعدنا ما تشاركونه معنا على تحسين تجربتكم وتقديم رعاية أفضل لأبنائنا وبناتنا.

مع خالص التقدير والاحترام،
إدارة Minaret Langues Academy""",
        )
    if contact.language == "fr":
        item = "réclamation" if complaint else "remarque"
        return (
            f"Nous avons reçu votre {item}",
            f"""Bonjour,

Merci de nous avoir écrit et de nous faire confiance. Nous avons bien reçu votre {item}.

L’équipe de direction lira votre message avec attention et vous répondra par e-mail dans les meilleurs délais.

Vos retours nous aident à améliorer l’accompagnement de nos élèves et de leurs familles.

Bien cordialement,
La direction de Minaret Langues Academy""",
        )
    item = "complaint" if complaint else "feedback"
    return (
        f"We’ve received your {item}",
        f"""Hello,

Thank you for taking the time to write to us. We’ve received your {item} and appreciate your trust.

Our administration team will read your message carefully and reply by email as soon as possible.

Your perspective helps us improve the support we offer our students and their families.

Kind regards,
Minaret Langues Academy Administration""",
    )
