"""Two POSTs: preview the exact visible selection, then recheck it under lock."""
from django.contrib import admin, messages
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from . import roster
from .models import Admission, Candidate, Contact, FAQ, Notification, Program, Registration, Teacher
from .office_language import bilingual

DELETABLE = (Registration, Candidate, Teacher, Program, FAQ, Contact, Notification)
SALT = "office.visible.selection.v1"


def operation(manager, request):
    if not manager.has_view_permission(request):
        return None
    if manager.model is Admission and roster.may_manage(request):
        return "restore" if request.GET.get("roster") == "archived" else "archive"
    if manager.model in DELETABLE and manager.has_delete_permission(request):
        return "delete"


def selection(request, rows):
    keys = request.POST.getlist("selected")
    visible = {str(row.pk) for row in rows}
    if not keys or len(keys) > 100 or len(keys) != len(set(keys)) or not set(keys) <= visible:
        raise PermissionDenied
    return sorted(map(int, keys))


def confirm(request, action, ids, snapshots, related, names):
    signature = salted_hmac(SALT, repr((request.session.session_key, request.user.pk,
        request.get_full_path(), action, ids, snapshots, related))).hexdigest()
    if request.POST.get("_batch") == "confirm":
        try:
            previous = signing.loads(request.POST.get("proof", ""), salt=SALT, max_age=600)
        except signing.BadSignature:
            raise PermissionDenied
        if previous != signature or request.POST.get("confirm") != "yes":
            raise PermissionDenied
        return None
    if request.POST.get("_batch") != "preview":
        raise PermissionDenied
    return TemplateResponse(request, "admin/batch_confirm.html", {
        **admin.site.each_context(request), "ids": ids, "action": action,
        "title": bilingual("Confirmer la sélection", "تأكيد الاختيار"),
        "names": names, "related": related, "proof": signing.dumps(signature, salt=SALT),
    })


def blocked(request):
    messages.error(request, bilingual(
        "Aucun changement. Sélection protégée, partagée ou modifiée. Vérifiez les fiches.",
        "لم يتغيّر أي سجل. الاختيار فيه ملف محمي أو مشترك أو تغيّر. راجع الملفات المحددة.",
    ))
    return redirect(request.get_full_path())


def success(request, ids):
    messages.success(request, bilingual("Opération terminée", "تمت العملية") + f" · {len(ids)}")
    return redirect(request.get_full_path())


@transaction.atomic
def administer(manager, request):
    action = operation(manager, request)
    if not action:
        raise PermissionDenied
    listing = manager.get_changelist_instance(request)
    ids = selection(request, listing.result_list)
    # Lock by primary key, not on a potentially DISTINCT changelist join.
    rows = list(manager.model.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
    if len(rows) != len(ids) or not set(ids) <= {
        obj.pk for obj in manager.get_changelist_instance(request).result_list
    }:
        raise PermissionDenied
    if action == "delete":
        if not all(manager.has_delete_permission(request, row) for row in rows):
            raise PermissionDenied
        snapshots = [manager.removal_proof(request, row) for row in rows]
        _, counts, missing, protected = manager.get_deleted_objects(rows, request)
        if protected:
            return blocked(request)
        if missing:
            raise PermissionDenied
        related = sum(counts.values()) - len(rows)
        names = [f"#{row.pk} · {row}" for row in rows]
    else:
        snapshots = [(row.pk, row.trial_id, row.enrollment_id, row.archived_at,
                      row.decided_at, row.trial.student.updated) for row in rows]
        names = [row.trial.student.name for row in rows]
        related = 0
    response = confirm(request, action, ids, snapshots, related, names)
    if response:
        return response
    if action == "delete":
        manager.log_deletions(request, rows)
        total, _ = manager.model.objects.filter(pk__in=ids).delete()
        if total != len(rows) + related:
            raise PermissionDenied
    else:
        stamp = timezone.now() if action == "archive" else None
        changed = Admission.objects.filter(pk__in=ids, accepted=True,
            archived_at__isnull=action == "archive").update(archived_at=stamp)
        if changed != len(ids):
            raise PermissionDenied
        for row in rows:
            manager.log_change(request, row, action)
    return success(request, ids)
