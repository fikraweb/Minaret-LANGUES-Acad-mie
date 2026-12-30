"""Reversible roster membership. Admissions and lesson slots stay intact."""

from django.contrib import admin, messages
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .admissions import can_decide
from .models import Admission
from .office_language import bilingual, translated


class RosterFilter(admin.SimpleListFilter):
    title = translated("Élève")
    parameter_name = "roster"

    def lookups(self, request, model_admin):
        return (("archived", bilingual("Archives", "الأرشيف")),)

    def choices(self, changelist):
        yield {
            "selected": self.value() != "archived",
            "query_string": changelist.get_query_string(remove=[self.parameter_name]),
            "display": bilingual("Élèves actifs", "التلاميذ النشطون"),
        }
        yield from list(super().choices(changelist))[1:]

    def queryset(self, request, queryset):
        return queryset.filter(archived_at__isnull=self.value() != "archived")


def may_manage(request):
    return can_decide(request) and request.user.has_perms(
        ["school.change_admission", "school.archive_admission"]
    )


def action_label(archived):
    return (
        bilingual("Restaurer", "استرجاع")
        if archived
        else bilingual("Archiver", "أرشفة")
    )


@require_http_methods(["GET", "POST"])
@transaction.atomic
def membership(request, pk):
    if not may_manage(request):
        raise PermissionDenied
    rows = Admission.objects.filter(accepted=True).select_related("trial__student")
    post = request.method == "POST"
    obj = get_object_or_404(rows.select_for_update() if post else rows, pk=pk)
    listing = reverse("admin:school_admission_changelist")
    origin = listing + ("?roster=archived" if obj.archived_at else "")
    scope = [
        request.user.pk,
        obj.pk,
        str(obj.archived_at),
        obj.trial.student_id,
        str(obj.trial.student.updated),
        str(obj.decided_at),
    ]
    salt = "school.roster"
    if post:
        try:
            proof = signing.loads(request.POST.get("proof", ""), salt=salt, max_age=600)
        except signing.BadSignature:
            raise PermissionDenied
        if proof != scope or request.POST.get("confirm") != "yes":
            raise PermissionDenied
        stamp = None if obj.archived_at else timezone.now()
        Admission.objects.filter(pk=pk).update(archived_at=stamp)
        admin.site._registry[Admission].log_change(
            request, obj, "Archived" if stamp else "Restored"
        )
        messages.success(
            request,
            bilingual("Élève archivé.", "تمت الأرشفة.")
            if stamp
            else bilingual("Élève restauré.", "تم الاسترجاع."),
        )
        return redirect(origin)
    return TemplateResponse(
        request,
        "admin/roster.html",
        {
            **admin.site.each_context(request),
            "object": obj,
            "origin": origin,
            "title": action_label(obj.archived_at),
            "proof": signing.dumps(scope, salt=salt),
        },
    )
