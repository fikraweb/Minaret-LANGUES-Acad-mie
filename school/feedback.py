import uuid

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
        "success": "Thank you for reaching out. We’ve received your message and will respond as soon as possible.",
    },
}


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
