import os
from email.utils import formataddr

import requests

from .mail_content import ADMIN_EMAIL, message
from .models import Notification, Settings


MAIL_RELAY = "http://mail.internal"


def mail_status():
    if os.getenv("CF_ACADEMY") != "1":
        return "ready" if os.getenv("RESEND_API_KEY") else "missing"
    try:
        response = requests.get(
            MAIL_RELAY + "/status", timeout=3, allow_redirects=False
        )
    except requests.RequestException:
        return "offline"
    return {204: "ready", 503: "missing"}.get(response.status_code, "offline")


def configured(channel):
    if channel != "WhatsApp":
        return mail_status() == "ready"
    keys = ("WA_TOKEN", "WA_PHONE_ID", "WA_TEMPLATE", "WA_VERSION")
    return all(os.getenv(k) for k in keys)


def send_email(recipient, content, *, key=None):
    subject, text, html = content
    headers = {}
    if os.getenv("CF_ACADEMY") == "1":
        url = MAIL_RELAY + "/emails"
    else:
        url = "https://api.resend.com/emails"
        headers["Authorization"] = "Bearer " + os.environ["RESEND_API_KEY"]
    if key:
        headers["Idempotency-Key"] = key
    response = requests.post(
        url,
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
