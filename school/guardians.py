"""Read-only directory. Never merge contacts or change enrolment relationships."""
from django.db.models import F, Min, Q
from django.db.models.functions import Lower, Trim

from .models import Parent


def active():
    # Both sides of the accepted admission must agree on child and guardian.
    return Parent.objects.filter(
        trial__admission__accepted=True,
        trial__admission__archived_at__isnull=True,
        trial__admission__enrollment__student_id=F("trial__student_id"),
        trial__admission__enrollment__request__parent_id=F("pk"),
    ).annotate(
        contact=Lower(Trim("email")), person=Lower(Trim("name")), phone=Trim("whatsapp"),
    )


def directory():
    # Each form may create a new contact. Require the entire nonempty tuple,
    # never an email address or a shared phone alone.
    complete = Q(contact__gt="", person__gt="", phone__gt="")
    ids = active().filter(complete).order_by().values("person", "contact", "phone").annotate(
        first_id=Min("pk")
    ).values("first_id")
    return Parent.objects.filter(Q(pk__in=ids) | Q(pk__in=active().exclude(complete).values("pk")))


def children(parent):
    rows = active()
    if all(v.strip() for v in (parent.email, parent.name, parent.whatsapp)):
        rows = rows.filter(contact=parent.email.strip().lower(), person=parent.name.strip().lower(),
                           phone=parent.whatsapp.strip())
    else:
        rows = rows.filter(pk=parent.pk)
    return rows.order_by("trial__student__name", "trial__pk").values_list(
        "trial__admission__pk", "trial__student__name"
    )
