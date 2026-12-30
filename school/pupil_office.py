"""Staff-only, live pupil queues and the destructive refusal boundary."""
from django.contrib import admin, messages
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, OuterRef, Subquery, Value, When
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_GET, require_http_methods

from .admissions import can_decide, can_read, confirmed_dossier, eligible
from .booking import (CHANNEL, fingerprint, may_book, possible, appointment_label, whatsapp_notice, whatsapp_number, flag)
from .models import (
    Admission, Choice, Enrollment, History, Identity, Notification, Program,
    RefusalReceipt, Student, Trial,
)
from .office_language import bilingual, label

STAGES = {"new": "Nouvelles inscriptions", "waiting": "En attente"}


def dossiers():
    # One row per pupil. Prefer the enrollment belonging to the trial's parent.
    primary = Enrollment.objects.filter(student_id=OuterRef("student_id")).annotate(
        matches=Case(When(request__parent_id=OuterRef("student__trial__parent_id"),
                          then=Value(0)), default=Value(1))
    ).order_by("matches", "-pk")
    return Enrollment.objects.filter(pk=Subquery(primary.values("pk")[:1])).select_related(
        "student__trial__teacher", "student__trial__admission", "request__parent"
    ).prefetch_related("choices__level__program")


def queue(stage):
    if stage not in STAGES:
        raise Http404
    return dossiers().filter(student__trial__admission__isnull=True).annotate(
        stage=Case(When(confirmed_dossier(), then=Value("waiting")), default=Value("new"))
    ).filter(stage=stage).order_by("-request__created", "-pk")


def context(request, **values):
    return {**admin.site.each_context(request), **values}


@require_GET
def listing(request, stage):
    if not can_read(request):
        raise PermissionDenied
    rows = queue(stage)
    q = request.GET.get("q", "").strip()[:100]
    program = request.GET.get("program", "")
    if q:
        rows = rows.filter(student__name__icontains=q)
    if program.isascii() and program.isdecimal() and len(program) < 19:
        rows = rows.filter(choices__level__program_id=int(program)).distinct()
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    for entry in page:
        entry.lesson = matching_trial(entry)
        entry.appointment = appointment_label(entry.lesson)
        entry.wa_notice = whatsapp_notice(entry.lesson)
    params = request.GET.copy()
    params.pop("page", None)
    return TemplateResponse(request, "admin/pupil_queue.html", context(
        request, title=label(STAGES[stage]), page=page, q=q, stage=stage,
        decide=can_decide(request), refuse=may_refuse(request),
        programs=Program.objects.all(), selected=program, filters=params.urlencode(),
    ))


def matching_trial(entry):
    trial = getattr(entry.student, "trial", None)
    return trial if trial and trial.parent_id == entry.request.parent_id else None


def may_refuse(request):
    return can_decide(request) and request.user.has_perms((
        "school.purge_refused_pupil", "school.delete_student", "school.delete_trial",
        "school.delete_enrollment", "school.delete_choice", "school.delete_identity",
        "school.delete_history", "school.delete_notification",
    ))


@require_GET
def profile(request, pk):
    if not can_read(request):
        raise PermissionDenied
    entry = get_object_or_404(dossiers(), pk=pk)
    trial = matching_trial(entry)
    decision = getattr(trial, "admission", None)
    ready = (trial is not None and not decision and can_decide(request)
             and Enrollment.objects.filter(confirmed_dossier(), pk=entry.pk).exists())
    check = None
    notice = None
    if not decision and may_book(request) and possible(entry, trial, request.user):
        check = fingerprint(entry, trial, request.user)
    if trial and trial.booked_at and may_book(request):
        notice = trial.notification_set.filter(channel=CHANNEL, created__gte=trial.booked_at).first()
    return TemplateResponse(request, "admin/pupil_profile.html", context(
        request, title=entry.student.name, entry=entry, trial=trial, decision=decision,
        check=check, notice=notice, decide=ready, refuse=ready and may_refuse(request),
        appointment=appointment_label(trial), wa_notice=whatsapp_notice(trial),
        wa_number=whatsapp_number(entry.request.parent), flag=flag(entry.request.parent.country),
    ))


def preview(trial, entry, lock):
    # The same timestamped set must be present at confirmation, including
    # aliases and history. Never follow a second application or shared alert.
    if entry.student.applications.exclude(pk=entry.pk).exists():
        return None
    notices = Notification.objects.filter(trial=trial)
    if notices.exclude(request=None, contact=None, candidate=None).exists():
        return None
    groups = (
        entry.choices.all(), trial.history.all(), notices,
        Identity.objects.filter(student_id=trial.student_id),
    )
    snapshot = [trial.pk, trial.status, str(trial.updated), str(trial.start),
                str(trial.parent.updated), trial.student_id, str(trial.student.updated), entry.pk,
                str(entry.updated), entry.request_id, trial.parent_id]
    counts = {}
    for rows in groups:
        if lock:
            rows = rows.select_for_update()
        fields = ("pk", "key") if rows.model is Identity else ("pk", "updated")
        items = list(rows.order_by("pk").values_list(*fields))
        snapshot.append(items)
        if items:
            counts[rows.model._meta.label] = len(items)
    return salted_hmac("pupil-refusal", repr(snapshot)).hexdigest(), counts


@require_http_methods(["GET", "POST"])
@transaction.atomic
def refuse(request, pk):
    if not may_refuse(request):
        raise PermissionDenied
    post = request.method == "POST"
    rows = Trial.objects.select_related("student", "parent")
    trial = get_object_or_404(rows.select_for_update() if post else rows, pk=pk)
    entry = eligible(trial, lock=post)
    if not entry or Admission.objects.filter(trial=trial).exists():
        raise PermissionDenied
    plan = preview(trial, entry, post)
    if plan is None:
        messages.error(request, bilingual(
            "Dossier partagé ou ambigu. Suppression bloquée.",
            "الملف مرتبط بسجلات أخرى. تم منع الحذف.",
        ))
        return redirect("pupil_profile", entry.pk)
    digest, counts = plan
    scope = [request.user.pk, digest]
    if post:
        try:
            previous = signing.loads(request.POST.get("preview", ""), salt="refusal", max_age=600)
        except signing.BadSignature:
            previous = None
        if (previous != scope or request.POST.get("confirm") != "yes"
                or request.POST.get("number") != str(trial.pk)):
            raise PermissionDenied
        receipt = RefusalReceipt.objects.create(
            trial_number=trial.pk, pupil_number=trial.student_id,
            operator_number=request.user.pk, pending_delete=True,
        )
        expected = {**counts, "school.Student": 1, "school.Trial": 1, "school.Enrollment": 1}
        _, deleted = trial.student.delete()
        if deleted != expected:
            # A changed cascade must roll back the receipt and all records.
            raise PermissionDenied
        # Close the one-use trigger exception before committing the audit row.
        receipt.pending_delete = False
        receipt.save(update_fields=["pending_delete"])
        messages.success(request, bilingual("Dossier individuel supprimé.", "تم حذف ملف التلميذ."))
        return redirect("pupil_queue", "waiting")
    return TemplateResponse(request, "admin/pupil_refuse.html", context(
        request, title=bilingual("Refuser et supprimer", "رفض وحذف الملف"),
        trial=trial, entry=entry, preview=signing.dumps(scope, salt="refusal"),
        choices=counts.get("school.Choice", 0), alerts=counts.get("school.Notification", 0),
        events=counts.get("school.History", 0), aliases=counts.get("school.Identity", 0),
    ))
