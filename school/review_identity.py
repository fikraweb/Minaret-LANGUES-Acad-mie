"""Explicit, auditable student identity review; never called by public forms."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .identity import identity
from .models import Enrollment, Identity, Student, Trial, normalize


def candidates(entry):
    pupil, parent = entry.student, entry.request.parent
    keys = list(identity(pupil, parent))
    # Only matching existing dossiers are suggested, not arbitrary students.
    # Legacy aliases are clues for a human review, never proof of identity.
    rows = Student.objects.filter(
        Q(birth=pupil.birth) | Q(identity__key__in=keys)
    ).exclude(pk=pupil.pk).distinct()
    matching = set(Identity.objects.filter(key__in=keys).values_list("student_id", flat=True))
    return [row for row in rows if row.pk in matching or (
        row.birth == pupil.birth and normalize(row.name) == normalize(pupil.name)
    )]


@transaction.atomic
def verify_identity(enrollment_pk, target_pk, *, allow_legacy=False):
    entry = Enrollment.objects.select_for_update().get(pk=enrollment_pk)
    if entry.identity_status != "pending" and not (allow_legacy and entry.identity_status == "legacy" and int(target_pk) == entry.student_id and not candidates(entry)):
        raise ValidationError("Ce dossier a déjà été vérifié.")
    source = entry.student
    target_pk = int(target_pk)
    allowed = {source.pk, *[row.pk for row in candidates(entry)]}
    if target_pk not in allowed:
        raise ValidationError("Dossier non admissible à cette vérification.")
    # Lock both student rows in a deterministic order; uniqueness is also
    # guaranteed by Identity.key and the Enrollment database constraint.
    locked = {row.pk: row for row in Student.objects.select_for_update().filter(pk__in=[source.pk, target_pk]).order_by("pk")}
    source, target = locked[source.pk], locked.get(target_pk)
    if not target:
        raise ValidationError("Dossier introuvable.")
    keys = list(identity(source, entry.request.parent))
    if Identity.objects.filter(key__in=keys).exclude(student=target).exists():
        raise ValidationError("Un autre dossier possède déjà une identité correspondante. Vérifiez avant de continuer.")
    if source.pk != target.pk:
        if Enrollment.objects.filter(request=entry.request, student=target).exists():
            raise ValidationError("Ce dossier est déjà associé à cette inscription.")
        trial = Trial.objects.select_for_update().filter(student=source).first()
        if trial and (trial.status != "none" or trial.verified or trial.start):
            raise ValidationError("Le dossier provisoire a une activité de cours. Aucune fusion automatique; contactez le responsable.")
        # Preserve the provisional student, enrollment history and prior trial.
        # Only the explicitly chosen enrollment moves, and its unused trial is
        # cancelled rather than deleted. Never overwrite an existing trial.
        if trial:
            trial.status = "cancelled"
            trial.save()
        Trial.objects.get_or_create(student=target, defaults={"parent": entry.request.parent})
        entry.student = target
    for key in keys:
        alias, _ = Identity.objects.get_or_create(key=key, defaults={"student": target})
        if alias.student_id != target.pk:
            raise ValidationError("Une identité a été associée pendant la vérification. Réessayez.")
    entry.identity_status = "verified"
    entry.save(update_fields=["student", "identity_status", "updated"])
    return entry, source.pk, target.pk
