"""Confirm an individual trial, independently of the detailed calendar."""

from datetime import datetime, timedelta, timezone as utc_zone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

import requests
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_POST

from . import delivery
from .admissions import can_read, eligible
from .mail_content import letter
from .models import Admission, Enrollment, Notification, Trial
from .countries import COUNTRIES
from .office_language import bilingual
from .review_identity import candidates, verify_identity

CHANNEL = "Invitation essai"
UTC = utc_zone.utc
COPY = {
    "ar": (
        "برمجة الحصة التجريبية",
        "السلام عليكم،\nتمت برمجة الحصة التجريبية للتلميذ(ة) {name}. سنتواصل معكم لتأكيد التوقيت وتفاصيل الانضمام.\nشكراً لثقتكم.",
    ),
    "fr": (
        "Cours d’essai programmé",
        "Bonjour,\nLe cours d’essai de {name} est programmé. Nous vous contacterons pour confirmer l’horaire et les modalités de connexion.\nMerci pour votre confiance.",
    ),
    "en": (
        "Trial lesson scheduled",
        "Hello,\nWe have scheduled a trial lesson for {name}. We will contact you to confirm the time and how to join.\nThank you.",
    ),
}

DATES = {
    "ar": "الموعد: {date}، الساعة {time} ({zone}).",
    "fr": "Rendez-vous : le {date} à {time} ({zone}).",
    "en": "Appointment: {date} at {time} ({zone}).",
}


def parse_appointment(date_text, time_text, zone_name, now=None):
    """Interpret a single wall time only when it maps to exactly one UTC instant."""
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text) or not re.fullmatch(r"\d{2}:\d{2}", time_text):
            raise ValueError
        naive = datetime.fromisoformat(f"{date_text}T{time_text}")
        zone = ZoneInfo(zone_name)
        candidates = {candidate for fold in (0, 1)
            if (candidate := naive.replace(tzinfo=zone, fold=fold).astimezone(UTC)).astimezone(zone).replace(tzinfo=None) == naive}
        if len(candidates) != 1:
            raise ValueError
        value = candidates.pop()
        if value <= (now or timezone.now()) or value.year > (now or timezone.now()).year + 2:
            raise ValueError
        return value
    except (ValueError, TypeError, OverflowError, ZoneInfoNotFoundError):
        raise ValidationError(bilingual(
            "Choisissez une date et une heure futures et non ambiguës dans le fuseau du parent.",
            "اختر تاريخاً ووقتاً مستقبليين وصالحين دون التباس في توقيت ولي الأمر.",
        ))


def appointment_label(trial):
    if not trial or not trial.start or not trial.booking_timezone:
        return None
    try:
        local = trial.start.astimezone(ZoneInfo(trial.booking_timezone))
    except (ValueError, ZoneInfoNotFoundError):
        return None
    offset = local.strftime("%z")
    return {"date": local.strftime("%d/%m/%Y"), "time": local.strftime("%H:%M"),
            "zone": f"{trial.booking_timezone} · UTC{offset[:3]}:{offset[3:]}"}


def invitation(trial):
    parent = trial.parent
    lang = parent.language if parent.language in COPY else "fr"
    subject, body = COPY[lang]
    details = appointment_label(trial)
    if details:
        body = {
            "ar": "السلام عليكم،\nتمت برمجة الحصة التجريبية للتلميذ(ة) {name}.\n{appointment}\nسنتواصل معكم لتأكيد تفاصيل الانضمام.\nشكراً لثقتكم.",
            "fr": "Bonjour,\nLe cours d’essai de {name} est programmé.\n{appointment}\nNous vous contacterons pour les modalités de connexion.\nMerci pour votre confiance.",
            "en": "Hello,\nWe have scheduled a trial lesson for {name}.\n{appointment}\nWe will contact you with joining details.\nThank you.",
        }[lang]
        body = body.format(name=trial.student.name, appointment=DATES[lang].format(**details))
    else:
        body = body.format(name=trial.student.name)
    return subject, body, lang


def whatsapp_number(parent):
    number = (parent.whatsapp or "").strip()
    return number[1:] if re.fullmatch(r"\+[1-9]\d{6,14}", number) else ""


def whatsapp_notice(trial):
    if not trial or not trial.confirmed or not appointment_label(trial):
        return ""
    number = whatsapp_number(trial.parent)
    if not number:
        return ""
    _, body, _ = invitation(trial)
    return "https://wa.me/" + number + "?" + urlencode({"text": body + "\nMinaret Langues Academy"})


def flag(country):
    code = (country or "").strip().upper()
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in code) if code in COUNTRIES and re.fullmatch("[A-Z]{2}", code) else "🌐"


def fingerprint(entry, trial, user):
    values = (
        user.pk,
        entry.pk,
        entry.updated,
        entry.student_id,
        entry.student.updated,
        entry.request.parent_id,
        entry.request.parent.updated,
        trial.pk,
        trial.updated,
    )
    return salted_hmac("book-trial", repr(values)).hexdigest()


def may_book(request):
    return can_read(request) and request.user.has_perm("school.change_trial")


def possible(entry, trial, user):
    if (
        not trial
        or trial.parent_id != entry.request.parent_id
        or trial.status not in ("none", "pending", "cancelled")
    ):
        return False
    if trial.booking_timezone or entry.student.applications.exclude(pk=entry.pk).exists():
        return False
    try:
        validate_email(entry.request.parent.email)
        ZoneInfo(entry.request.parent.timezone)
    except (ValidationError, ZoneInfoNotFoundError, ValueError):
        return False
    return entry.identity_status == "verified" or (
        user.is_superuser
        and entry.identity_status in ("pending", "legacy")
        and not candidates(entry)
    )


@require_POST
@transaction.atomic
def book(request, pk):
    if not may_book(request):
        raise PermissionDenied
    trial = get_object_or_404(
        Trial.objects.select_for_update(), student__applications__pk=pk
    )
    entry = get_object_or_404(
        Enrollment.objects.select_for_update().select_related(
            "student", "request__parent"
        ),
        pk=pk,
        student_id=trial.student_id,
    )
    if Admission.objects.filter(trial=trial).exists() or (trial.confirmed and (trial.booking_timezone or trial.status in ("scheduled", "completed"))):
        return redirect("pupil_profile", pk)
    if request.POST.get("check") != fingerprint(
        entry, trial, request.user
    ) or not possible(entry, trial, request.user):
        raise PermissionDenied
    if request.POST.get("confirm_identity") != "on":
        raise PermissionDenied
    try:
        start = parse_appointment(request.POST.get("date", ""), request.POST.get("time", ""), entry.request.parent.timezone)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("pupil_profile", pk)
    if entry.identity_status in ("pending", "legacy"):
        try:
            verify_identity(pk, entry.student_id, allow_legacy=True)
        except (ValidationError, IntegrityError):
            raise PermissionDenied
    trial.verified = True
    if trial.status == "cancelled":
        trial.status = "none"
        trial.start = trial.end = trial.teacher = None
        trial.meet = ""
    trial.status = "pending"
    trial.start = start
    trial.end = start + timedelta(hours=1)
    trial.booking_timezone = entry.request.parent.timezone
    trial.booked_at = timezone.now()
    trial.save()
    admin.site._registry[Trial].log_change(
        request, trial, "Identity and guardian confirmed. Trial booked."
    )
    notice = Notification.objects.create(
        trial=trial, channel=CHANNEL, state="En attente"
    )
    transaction.on_commit(lambda: dispatch(request, trial.pk, notice.pk), robust=True)
    return redirect("pupil_queue", "waiting")


@transaction.atomic
def dispatch(request, trial_id, notice_id):
    # Serialize with refusal and retries. Resend deduplicates the same key for
    # 24 hours, including a crash after provider acceptance but before commit.
    trial = Trial.objects.select_for_update().filter(pk=trial_id).first()
    if not trial or not trial.booked_at:
        return
    notice = (
        Notification.objects.select_for_update()
        .filter(
            trial=trial,
            pk=notice_id,
            channel=CHANNEL,
            created__gte=trial.booked_at,
            request=None,
            contact=None,
            candidate=None,
        )
        .first()
    )
    if not notice or notice.state == "Envoyé":
        return
    entry = eligible(trial, lock=True)
    if not entry or entry.student.applications.exclude(pk=entry.pk).exists():
        raise PermissionDenied
    parent = trial.parent
    if (
        trial.status == "completed"
        or (trial.start is not None and trial.start <= timezone.now())
        or Admission.objects.filter(trial=trial).exists()
        or notice.created + timedelta(hours=23) <= timezone.now()
        or parent.updated > notice.created
        or trial.student.updated > notice.created
        or trial.updated > notice.created
    ):
        notice.state = "À contrôler"
    elif not delivery.configured("Email"):
        notice.state = "Configuration requise"
    else:
        subject, body, lang = invitation(trial)
        content = letter(subject, body, lang)
        try:
            delivery.send_email(
                parent.email, content, key=f"trial-booking-{trial.pk}-{notice.pk}"
            )
        except (requests.RequestException, ValueError):
            notice.state = "À réessayer"
        else:
            notice.state = "Envoyé"
    notice.save(update_fields=["state", "updated"])
    if notice.state != "Envoyé":
        messages.warning(
            request,
            bilingual(
                "Cours programmé. Vérifiez l’envoi dans la fiche.",
                "تمت البرمجة. راجع إرسال البريد في الملف.",
            ),
        )


@require_POST
def retry(request, pk):
    if not may_book(request):
        raise PermissionDenied
    notice = get_object_or_404(Notification, pk=pk, channel=CHANNEL)
    entry = get_object_or_404(
        Enrollment,
        student__trial__pk=notice.trial_id,
        request__parent_id=notice.trial.parent_id,
    )
    dispatch(request, notice.trial_id, pk)
    return redirect("pupil_profile", entry.pk)
