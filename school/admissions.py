from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from .family import allowed
from .models import (
    Admission, Choice, Enrollment, History, Parent, Program, Registration,
    Student, Teacher, Trial,
)
from .office_language import bilingual, translated


def can_read(request):
    return all(allowed(request, model) for model in (
        Admission, Trial, Student, Parent, Registration, Enrollment,
        Choice, History, Teacher, Program,
    ))


def can_decide(request):
    return can_read(request) and request.user.has_perms(
        ("school.change_trial", "school.decide_admission")
    )


def decision_link(trial, writable, entry):
    if not trial.confirmed:
        return "—"
    decision = getattr(trial, "admission", None)
    if decision:
        if not decision.accepted:
            return bilingual("Refusé", "مرفوض")
        return format_html(
            '<a class="family-link" href="{}">{}</a>',
            reverse("admin:school_admission_change", args=[decision.pk]),
            bilingual("Admis", "مقبول"),
        )
    if not trial.verified or not entry or entry.identity_status != "verified":
        return bilingual("Dossier à vérifier", "الملف في انتظار التحقق")
    if not writable:
        return bilingual("En attente", "في الانتظار")
    return format_html(
        '<a class="trial-state" href="{}">{}</a>',
        reverse("admin:school_trial_decide", args=[trial.pk]),
        bilingual("Décider", "اتخاذ القرار"),
    )


class DecisionForm(forms.Form):
    outcome = forms.ChoiceField(widget=forms.HiddenInput, initial="accept",
                                choices=[("accept", translated("Accepter"))])
    reason = forms.CharField(required=False, max_length=1500, widget=forms.Textarea(attrs={"rows": 3}))
    confirm = forms.BooleanField()


def confirmed_dossier():
    """Enrollment predicate shared by the queue, profile and locked actions."""
    return Q(
        identity_status="verified",
        student__trial__parent_id=F("request__parent_id"),
        student__trial__verified=True,
    ) & (
        Q(student__trial__status__in=("scheduled", "completed"), student__trial__start__isnull=False)
        | Q(student__trial__status__in=("none", "pending"), student__trial__booked_at__isnull=False)
    ) & (Q(request__parent__email__regex=r"\S") | Q(request__parent__whatsapp__regex=r"\S"))


def eligible(trial, lock=False):
    if not trial.confirmed:
        return None
    rows = Enrollment.objects.filter(confirmed_dossier(), student__trial=trial)
    matches = list((rows.select_for_update() if lock else rows)[:2])
    return matches[0] if len(matches) == 1 else None


@require_http_methods(["GET", "POST"])
@transaction.atomic
def decide(request, pk):
    from django.contrib import admin

    if not can_decide(request):
        raise PermissionDenied
    post = request.method == "POST"
    rows = Trial.objects.select_related("student")
    trial = get_object_or_404(rows.select_for_update() if post else rows, pk=pk)
    entry = eligible(trial, lock=post)
    target = "admin:school_trial_change"
    if not entry:
        messages.error(request, bilingual(
            "Essai confirmé et dossier vérifié du même parent requis.",
            "يجب تأكيد الحصة والتحقق من ملف التلميذ لنفس ولي الأمر.",
        ))
        return redirect(target, trial.pk)
    if Admission.objects.filter(trial=trial).exists():
        messages.warning(request, bilingual("Décision déjà enregistrée.", "سبق تسجيل القرار."))
        return redirect(target, trial.pk)
    from .pupil_office import may_refuse

    form = DecisionForm(request.POST if post else None)
    if post and form.is_valid():
        decision = Admission.objects.create(
            trial=trial, enrollment=entry, decided_by=request.user,
            accepted=True,
            reason=form.cleaned_data["reason"],
        )
        messages.success(request, bilingual("Décision enregistrée.", "تم تسجيل القرار."))
        if request.POST.get("queue"):
            return redirect("admin:school_admission_changelist")
        return redirect("admin:school_admission_change", decision.pk)
    return TemplateResponse(request, "admin/admission.html", {
        **admin.site.each_context(request), "trial": trial, "form": form,
        "may_refuse": may_refuse(request),
        "title": bilingual("Décision d’admission", "قرار القبول"),
    })
