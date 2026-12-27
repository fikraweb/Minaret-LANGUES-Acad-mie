import uuid
import re
from typing import ClassVar

from django import forms

from .models import Candidate

COPY = {
    "ar": (
        "انضم إلى فريق التدريس",
        "الاسم الكامل",
        "البريد الإلكتروني",
        "المادة أو اللغة",
        "المؤهلات والخبرة في التدريس",
        "السيرة الذاتية (PDF، حتى 2 ميغابايت)",
        "أوافق على استخدام بياناتي لدراسة طلب الترشيح.",
        "إرسال طلب الترشيح",
        "تم استلام طلب ترشيحكم بنجاح.",
        "راجعوا الحقول المحددة وأرفقوا السيرة الذاتية بصيغة PDF.",
        "عرّفنا بخبرتك في التدريس وأرفق سيرتك الذاتية. سنتواصل معك إذا وافق ملفك متطلبات المنصب.",
        "تقديم طلب الترشيح",
        "البيانات الشخصية",
        "المسار المهني",
    ),
    "fr": (
        "Rejoindre l’équipe enseignante",
        "Nom complet",
        "Adresse e-mail",
        "Matière ou langue",
        "Qualifications et expérience pédagogique",
        "CV (PDF, 2 Mo maximum)",
        "J’accepte le traitement de mes données pour étudier ma candidature.",
        "Envoyer ma candidature",
        "Votre candidature a bien été reçue.",
        "Vérifiez les champs indiqués et joignez votre CV au format PDF.",
        "Présentez votre expérience et joignez votre CV. Nous vous contacterons si votre profil correspond au poste.",
        "Postuler",
        "Coordonnées",
        "Parcours professionnel",
    ),
    "en": (
        "Join our teaching team",
        "Full name",
        "Email address",
        "Subject or language",
        "Teaching qualifications and experience",
        "CV (PDF, up to 2 MB)",
        "I agree to the use of my data to review my application.",
        "Submit application",
        "Your application has been received.",
        "Check the marked fields and attach your CV as a PDF.",
        "Tell us about your teaching experience and attach your CV. We’ll contact you if your profile matches the position.",
        "Apply to teach",
        "Contact details",
        "Teaching experience",
    ),
}


class CandidateForm(forms.ModelForm):
    token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)
    resume = forms.FileField(widget=forms.FileInput(attrs={"accept": ".pdf"}))
    consent = forms.BooleanField()

    class Meta:
        model = Candidate
        fields = ("name", "email", "subject", "experience")
        widgets: ClassVar = {"experience": forms.Textarea(attrs={"rows": 5})}

    def clean_resume(self):
        upload = self.cleaned_data["resume"]
        if upload.size > 2_000_000 or not upload.name.lower().endswith(".pdf"):
            raise forms.ValidationError("PDF")
        data = upload.read()
        # Verify a recognised PDF header and terminal marker. This is only
        # format validation, not a malware scan; keep downloads private.
        if not re.match(rb"^%PDF-(?:1\.[0-7]|2\.0)(?:\r|\n)", data) or not data.rstrip(b" \t\r\n\x0c").endswith(b"%%EOF"):
            raise forms.ValidationError("PDF")
        return data
