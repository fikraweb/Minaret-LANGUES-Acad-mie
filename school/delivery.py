import os
from email.utils import formataddr

import requests

from .mail_content import ADMIN_EMAIL, message
from .models import Notification, Settings
from .security import consume


def mail_token():
    if os.getenv("CF_ACADEMY") == "1":
        from academy.cloud import mail_credential

        return mail_credential.get()
    return os.getenv("RESEND_API_KEY", "").strip()


def mail_status():
    token = mail_token()
    if token is None:
        return "invalid"
    return "ready" if token else "missing"


def missing_whatsapp():
    keys = ("WA_TOKEN", "WA_PHONE_ID", "WA_TEMPLATE", "WA_VERSION")
    return [key for key in keys if not os.getenv(key, "").strip()]


def configured(channel):
    if channel != "WhatsApp":
        return mail_status() == "ready"
    return not missing_whatsapp()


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
    # raise_for_status permits redirects. Only an accepted response with a
    # provider identifier can close a retryable delivery.
    if not 200 <= response.status_code < 300:
        raise ValueError("Unexpected mail response status")
    payload = response.json()
    identifier = payload.get("id") if isinstance(payload, dict) else None
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError("Missing mail receipt")


def deliver(channel, recipient, text="", **links):
    event = Notification.objects.create(channel=channel, state="Envoi", **links)
    if not configured(channel) or not recipient:
        event.state = "Non configuré"
    elif channel in ("Parent", "Candidate", "Receipt") and (
        not consume("recipient-hour", recipient.strip().casefold(), 3600, 3)
        or not consume("recipient-day", recipient.strip().casefold(), 86400, 12)
    ):
        # Retain the actual submission but do not send repeat messages to an
        # unverified public recipient. The admin can see the delivery state.
        event.state = "Limite d’envoi"
    elif channel in ("Administration", "Recruitment", "Feedback", "WhatsApp") and not consume(
        "notification-hour", channel, 3600, 120
    ):
        event.state = "Limite d’envoi"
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
                        "language": {"code": os.getenv("WA_LANGUAGE") or "fr"},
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
                accepted = response.json().get("messages")
                if not accepted or not accepted[0].get("id"):
                    raise ValueError()
            else:
                send_email(recipient, message(channel, **links))
            event.state = "Accepté par le fournisseur"
        except (requests.RequestException, ValueError, AttributeError):
            event.state = "Échec"
    event.save()
    return event


def notify(r):
    config = Settings.objects.get(pk=1)
    if config.notify_email:
        deliver("Administration", "admissions@minaretclass.com", request=r)
    if config.notify_whatsapp:
        deliver(
            "WhatsApp",
            config.alert_phone or config.whatsapp,
            str(r.reference),
            request=r,
        )
    if config.confirm_parents:
        deliver("Parent", r.parent.email, request=r)


def meeting(trial, teacher=False):
    deliver(
        "Meet enseignant" if teacher else "Meet",
        trial.teacher.private_email if teacher else trial.parent.email,
        trial=trial,
    )
