from types import SimpleNamespace

from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.db.models import Prefetch
from django.utils.translation import get_language

from .models import Enrollment, Parent, Registration, Student, Trial
from .office_language import translated
from .registration import COMMUNICATION_LANGUAGES


def family_link(pk, name):
    return format_html(
        '<a class="family-link" href="{}"><bdi>{}</bdi></a>',
        reverse("admin:school_registration_change", args=[pk]),
        name,
    )


def allowed(request, model):
    return any(
        request.user.has_perm(f"school.{action}_{model._meta.model_name}")
        for action in ("view", "change")
    )


def show_children(request):
    return allowed(request, Enrollment) and allowed(request, Student)


def family_cards(request, obj):
    if not obj or not allowed(request, Registration):
        return []
    can_view_parent = allowed(request, Parent)
    if not can_view_parent and not isinstance(obj, Registration):
        return []
    pupils = (
        Enrollment.objects.select_related("student__trial__parent")
        .prefetch_related("choices__level__program")
        .order_by("pk")
    )
    records = Registration.objects.select_related("parent")
    if isinstance(obj, Student):
        if not show_children(request):
            return []
        records = records.filter(pupils__student=obj)

    elif isinstance(obj, Parent):
        records = records.filter(parent=obj)
    else:
        records = records.filter(pk=obj.pk)
    lang = get_language()
    days = dict(
        zip(
            ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"],
            ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
            if lang == "ar"
            else [
                "Lundi",
                "Mardi",
                "Mercredi",
                "Jeudi",
                "Vendredi",
                "Samedi",
                "Dimanche",
            ],
            strict=True,
        )
    )
    cards = []
    for record in records.prefetch_related(
        Prefetch("pupils", queryset=pupils, to_attr="children")
    ):
        parent = record.parent
        record.visible_parent = parent if can_view_parent else None
        record.selected_days = [
            days.get(d.strip(), d.strip()) for d in record.days.split(",") if d.strip()
        ]
        record.selected_hours = [
            h.strip() for h in record.hours.split(",") if h.strip()
        ]
        if not show_children(request):
            record.children = []
        for entry in record.children:
            trial = getattr(entry.student, "trial", None)
            if (
                trial
                and allowed(request, Trial)
                and can_view_parent
                and trial.parent_id == record.parent_id
            ):
                entry.lesson = trial
            languages = COMMUNICATION_LANGUAGES.get(entry.language)
            entry.communication = (
                languages[0 if lang == "ar" else 1] if languages else entry.language
            )
        cards.append(record)
    # A trial may survive the original registration. Show only its own family.
    if (
        isinstance(obj, (Student, Parent))
        and allowed(request, Trial)
        and allowed(request, Student)
        and can_view_parent
    ):
        trials = Trial.objects.select_related("parent", "student")
        if isinstance(obj, Student):
            trials = trials.filter(student=obj)
        else:
            trials = trials.filter(parent=obj)
        by_parent = {card.parent_id: card for card in cards}
        for trial in trials:
            card = by_parent.get(trial.parent_id)
            if card is None:
                card = SimpleNamespace(visible_parent=trial.parent, children=[])
                cards.append(card)
                by_parent[trial.parent_id] = card
            if not any(e.student.pk == trial.student_id for e in card.children):
                card.children.append(
                    SimpleNamespace(student=trial.student, lesson=trial)
                )
    return cards


class FamilyOverview:
    change_form_outer_before_template = "admin/family.html"

    def render_change_form(
        self, request, context, add=False, change=False, form_url="", obj=None
    ):
        context["family_cards"] = family_cards(request, obj)
        context["current_model"] = self.model._meta.model_name
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        if (
            show_children(request)
            and allowed(request, Registration)
            and self.model in (Parent, Registration)
        ):
            return (fields[0], "children", *fields[1:])
        return fields

    @admin.display(description=translated("Élèves"))
    def children(self, obj):
        record = (
            obj if isinstance(obj, Registration) else getattr(obj, "registration", None)
        )
        if not record:
            return "—"
        return (
            format_html_join(
                " · ",
                "{}",
                (
                    (family_link(record.pk, e.student.name),)
                    for e in record.pupils.all()
                ),
            )
            or "—"
        )
