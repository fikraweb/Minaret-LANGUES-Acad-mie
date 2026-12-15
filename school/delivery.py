import os
from zoneinfo import ZoneInfo

import requests

from .models import Notification, Settings


def configured(channel):
    keys = (
        ("WA_TOKEN", "WA_PHONE_ID", "WA_TEMPLATE", "WA_VERSION")
        if channel == "WhatsApp"
        else ("RESEND_API_KEY", "MAIL_FROM")
    )
    return all(os.getenv(k) for k in keys)


def deliver(channel, recipient, subject, text, **links):
    event = Notification.objects.create(channel=channel, state="Envoi", **links)
    if not configured(channel) or not recipient:
        event.state = "Non configuré"
    else:
        try:
            if channel == "WhatsApp":
                url = f"https://graph.facebook.com/{os.environ['WA_VERSION']}/{os.environ['WA_PHONE_ID']}/messages"
                token = os.environ["WA_TOKEN"]
                payload = {
                    "messaging_product": "whatsapp",
                    "to": recipient.lstrip("+"),
                    "type": "template",
                    "template": {
                        "name": os.environ["WA_TEMPLATE"],
                        "language": {"code": "fr"},
                        "components": [
                            {
                                "type": "body",
                                "parameters": [{"type": "text", "text": text}],
                            }
                        ],
                    },
                }
            else:
                url = "https://api.resend.com/emails"
                token = os.environ["RESEND_API_KEY"]
                payload = {
                    "from": os.environ["MAIL_FROM"],
                    "to": [recipient],
                    "subject": subject,
                    "text": text,
                }
            response = requests.post(
                url,
                json=payload,
                headers={"Authorization": "Bearer " + token},
                timeout=5,
                allow_redirects=False,
            )
            response.raise_for_status()
            if not response.json().get("messages" if channel == "WhatsApp" else "id"):
                raise ValueError()
            event.state = "Accepté par le fournisseur"
        except (requests.RequestException, ValueError, AttributeError):
            event.state = "Échec"
    event.save()


def notify(r):
    config = Settings.objects.get(pk=1)
    if config.notify_email:
        deliver(
            "Administration",
            config.email,
            "Nouvelle inscription",
            str(r.reference),
            request=r,
        )
    if config.notify_whatsapp:
        deliver("WhatsApp", config.whatsapp, "", str(r.reference), request=r)
    if config.confirm_parents:
        title = {
            "ar": "استلمنا طلب التسجيل",
            "en": "Registration received",
            "fr": "Inscription reçue",
        }[r.parent.language]
        deliver(
            "Parent", r.parent.email, title, title + " · " + str(r.reference), request=r
        )


def meeting(trial, teacher=False):
    p = trial.parent
    zone = ZoneInfo("UTC" if teacher else p.timezone)
    title = {"ar": "الحصة التجريبية", "en": "Trial lesson", "fr": "Cours d’essai"}[
        "fr" if teacher else p.language
    ]
    details = f"{title} · {trial.start.astimezone(zone):%Y-%m-%d %H:%M} – {trial.end.astimezone(zone):%H:%M} ({zone})\n{trial.meet}"
    deliver(
        "Meet enseignant" if teacher else "Meet",
        trial.teacher.private_email if teacher else p.email,
        title,
        details,
        trial=trial,
    )
