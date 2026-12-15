"""Keep verified administrative corrections associated with the original trial."""

import hashlib

from django.core.exceptions import ValidationError

from .models import Identity, normalize


def identity(student, parent):
    for contact in sorted([parent.email.lower(), parent.whatsapp]):
        yield hashlib.sha256(
            f"{contact}|{normalize(student.name)}|{student.birth}".encode()
        ).hexdigest()


def pairs(instance):
    from .models import Enrollment, Parent

    if not instance.pk:
        return
    if isinstance(instance, Parent):
        for e in Enrollment.objects.filter(request__parent=instance).select_related(
            "student"
        ):
            yield e.student, instance
    else:
        for e in instance.applications.select_related("request__parent"):
            yield instance, e.request.parent


def aliases(instance, save=False):
    for student, parent in pairs(instance):
        for key in identity(student, parent):
            if save:
                Identity.objects.get_or_create(key=key, student=student)
            elif Identity.objects.filter(key=key).exclude(student=student).exists():
                raise ValidationError(
                    "Une autre fiche existe pour cette identité. Vérifiez le dossier avant toute correction."
                )
