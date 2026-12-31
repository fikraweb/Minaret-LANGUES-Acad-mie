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

from . import batch
from .admissions import can_decide, can_read, confirmed_dossier, eligible
from .booking import (
    CHANNEL,
    appointment_label,
    fingerprint,
    may_book,
    possible,
    whatsapp_notice,
    whatsapp_number,
)
from .models import (
    Admission,
    Enrollment,
    Identity,
    Notification,
    Program,
    RefusalReceipt,
    Trial,
)
from .office_language import bilingual, label
from .review_identity import candidates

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


@require_http_methods(["GET", "POST"])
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
    remove = may_refuse(request)
    for entry in page:
        entry.lesson = matching_trial(entry)
        entry.appointment = appointment_label(entry.lesson)
        entry.wa_notice = whatsapp_notice(entry.lesson)
        entry.removable = (remove and stage == "new" and removable(entry, entry.lesson))
    if request.method == "POST":
        if not remove:
            raise PermissionDenied
        return remove_selected(request, stage, page)
    params = request.GET.copy()
    params.pop("page", None)
    return TemplateResponse(request, "admin/pupil_queue.html", context(
        request, title=label(STAGES[stage]), page=page, q=q, stage=stage,
        decide=can_decide(request), refuse=remove, batch_mode=stage if remove else None,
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
    from .dossier import sections
    groups = sections(entry, trial)
    return TemplateResponse(request, "admin/pupil_profile.html", context(
        request, groups=groups[:3] + [g for g in groups if g.get("programme")],
        details=[g for g in groups[3:] if not g.get("programme")],
        title=entry.student.name, entry=entry, trial=trial, decision=decision,
        waiting=not decision and queue("waiting").filter(pk=pk).exists(),
        check=check, notice=notice, decide=ready, refuse=ready and may_refuse(request),
        appointment=appointment_label(trial), wa_notice=whatsapp_notice(trial),
        wa_number=whatsapp_number(entry.request.parent),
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
    snapshot = [trial.pk, trial.status, trial.verified, entry.identity_status, str(trial.booked_at), str(trial.updated), str(trial.start),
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
    return confirm_removal(request, trial, entry, "waiting")


def removable(entry, trial):
    return (
        trial is not None and trial.parent_id == entry.request.parent_id
        and trial.status in ("none", "pending", "cancelled")
        and trial.booked_at is None
        and entry.identity_status in ("pending", "verified")
        and not entry.student.applications.exclude(pk=entry.pk).exists()
        and (entry.identity_status == "verified" or not candidates(entry))
    )


@require_http_methods(["GET", "POST"])
@transaction.atomic
def remove_new(request, pk):
    if not may_refuse(request):
        raise PermissionDenied
    rows = Trial.objects.select_related("student", "parent")
    entries = Enrollment.objects.select_related("request__parent", "student")
    if request.method == "POST":
        rows = rows.select_for_update()
        entries = entries.select_for_update()
    trial = get_object_or_404(rows, student__applications__pk=pk)
    entry = get_object_or_404(entries, pk=pk, student_id=trial.student_id)
    if (not removable(entry, trial) or Admission.objects.filter(trial=trial).exists()
            or not queue("new").filter(pk=pk).exists()):
        raise PermissionDenied
    return confirm_removal(request, trial, entry, "new")


def confirm_removal(request, trial, entry, stage):
    post = request.method == "POST"
    plan = preview(trial, entry, post)
    if plan is None:
        messages.error(request, bilingual(
            "Dossier partagé ou ambigu. Suppression bloquée.",
            "الملف مرتبط بسجلات أخرى. تم منع الحذف.",
        ))
        return redirect("pupil_profile", entry.pk)
    digest, counts = plan
    scope = [request.user.pk, stage, digest]
    if post:
        try:
            previous = signing.loads(request.POST.get("preview", ""), salt="refusal", max_age=600)
        except signing.BadSignature:
            previous = None
        if (previous != scope or request.POST.get("confirm") != "yes"
                or request.POST.get("number") != str(trial.pk)):
            raise PermissionDenied
        purge(request, trial, counts)
        messages.success(request, bilingual("Dossier individuel supprimé.", "تم حذف ملف التلميذ."))
        return redirect("pupil_queue", stage)
    return TemplateResponse(request, "admin/pupil_refuse.html", context(
        request, stage=stage,
        title=(bilingual("Refuser et supprimer", "رفض وحذف الملف") if stage == "waiting"
               else bilingual("Supprimer le dossier", "حذف ملف التلميذ")),
        trial=trial, entry=entry, preview=signing.dumps(scope, salt="refusal"),
        choices=counts.get("school.Choice", 0), alerts=counts.get("school.Notification", 0),
        events=counts.get("school.History", 0), aliases=counts.get("school.Identity", 0),
    ))

def purge(request, trial, counts):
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

@transaction.atomic
def remove_selected(request, stage, page):
    ids = batch.selection(request, page)
    plans = []
    for pk in ids:
        trial = get_object_or_404(Trial.objects.select_for_update().select_related(
            "student", "parent"), student__applications__pk=pk)
        entry = get_object_or_404(Enrollment.objects.select_for_update().select_related(
            "student", "request__parent"), pk=pk, student_id=trial.student_id)
        if Admission.objects.filter(trial=trial).exists():
            return batch.blocked(request)
        if stage == "new":
            if not removable(entry, trial):
                return batch.blocked(request)
        elif eligible(trial, lock=True) != entry:
            return batch.blocked(request)
        plan = preview(trial, entry, True)
        if plan is None:
            return batch.blocked(request)
        plans.append((trial, *plan))
    response = batch.confirm(request, stage, ids, [digest for _, digest, _ in plans],
        sum(2 + sum(counts.values()) for _, _, counts in plans),
        [trial.student.name for trial, _, _ in plans])
    if response:
        return response
    for trial, _, counts in plans:
        purge(request, trial, counts)
    return batch.success(request, ids)
