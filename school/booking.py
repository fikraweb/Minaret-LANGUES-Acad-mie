"""Confirm an individual trial, independently of the detailed calendar."""

from datetime import timedelta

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
from .office_language import bilingual
from .review_identity import candidates, verify_identity

CHANNEL = "Invitation essai"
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
    if trial.booked_at or entry.student.applications.exclude(pk=entry.pk).exists():
        return False
    try:
        validate_email(entry.request.parent.email)
    except ValidationError:
        return False
    return entry.identity_status == "verified" or (
        user.is_superuser
        and entry.identity_status == "pending"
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
    if Admission.objects.filter(trial=trial).exists() or trial.confirmed:
        return redirect("pupil_profile", pk)
    if request.POST.get("check") != fingerprint(
        entry, trial, request.user
    ) or not possible(entry, trial, request.user):
        raise PermissionDenied
    if entry.identity_status == "pending":
        try:
            verify_identity(pk, entry.student_id)
        except (ValidationError, IntegrityError):
            raise PermissionDenied
    trial.verified = True
    if trial.status == "cancelled":
        trial.status = "none"
        trial.start = trial.end = trial.teacher = None
        trial.meet = ""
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
        notice.created + timedelta(hours=23) <= timezone.now()
        or parent.updated > notice.created
        or trial.student.updated > notice.created
    ):
        notice.state = "À contrôler"
    elif not delivery.configured("Email"):
        notice.state = "Configuration requise"
    else:
        lang = parent.language if parent.language in COPY else "fr"
        subject, body = COPY[lang]
        content = letter(subject, body.format(name=trial.student.name), lang)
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
