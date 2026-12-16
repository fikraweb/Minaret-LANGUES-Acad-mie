import os
from email.utils import formataddr

import requests

from .mail_content import ADMIN_EMAIL, message
from .models import Notification, Settings


def mail_token():
    name = "ACADEMY_MAIL_TOKEN" if os.getenv("CF_ACADEMY") == "1" else "RESEND_API_KEY"
    return os.getenv(name, "").strip()


def mail_status(request=None):
    if os.getenv("CF_ACADEMY") == "1" and request is not None:
        presence = request.META.get("HTTP_X_ACADEMY_MAIL_CONFIGURED")
        if presence == "0":
            return "missing"
        if presence == "1" and not mail_token():
            return "restart"
    return "ready" if mail_token() else "missing"


def configured(channel):
    if channel != "WhatsApp":
        return mail_status() == "ready"
    keys = ("WA_TOKEN", "WA_PHONE_ID", "WA_TEMPLATE", "WA_VERSION")
    return all(os.getenv(k) for k in keys)


def send_email(recipient, content, *, key=None):
    subject, text, html = content
    token = mail_token()
    if not token:
        raise ValueError("Missing mail configuration")
    headers = {"Authorization": "Bearer " + token}
    if key:
        headers["Idempotency-Key"] = key
    response = requests.post(
        "https://api.resend.com/emails",
        json={
            "from": formataddr(
                ("Administration | Minaret Langues Academy", ADMIN_EMAIL)
            ),
            "reply_to": ADMIN_EMAIL,
            "to": [recipient],
            "subject": subject,
            "text": text,
            "html": html,
        },
        headers=headers,
        timeout=5,
        allow_redirects=False,
    )
    response.raise_for_status()
    if not response.json().get("id"):
        raise ValueError()


def deliver(channel, recipient, text="", **links):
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
                response = requests.post(
                    url,
                    json=payload,
                    headers={"Authorization": "Bearer " + token},
                    timeout=5,
                    allow_redirects=False,
                )
                response.raise_for_status()
                if not response.json().get("messages"):
                    raise ValueError()
            else:
                send_email(recipient, message(channel, **links))
            event.state = "Accepté par le fournisseur"
        except (requests.RequestException, ValueError, AttributeError):
            event.state = "Échec"
    event.save()


def notify(r):
    config = Settings.objects.get(pk=1)
    if config.notify_email:
        deliver("Administration", "admissions@minaretclass.com", request=r)
    if config.notify_whatsapp:
        deliver("WhatsApp", config.whatsapp, str(r.reference), request=r)
    if config.confirm_parents:
        deliver("Parent", r.parent.email, request=r)


def meeting(trial, teacher=False):
    deliver(
        "Meet enseignant" if teacher else "Meet",
        trial.teacher.private_email if teacher else trial.parent.email,
        trial=trial,
    )
