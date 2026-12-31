import csv
import re
from datetime import UTC, datetime, timedelta
from typing import ClassVar

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.forms.utils import from_current_timezone
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.html import format_html, format_html_join
from django.utils.translation import get_language
from unfold.admin import ModelAdmin as UnfoldModelAdmin
from unfold.admin import StackedInline, TabularInline
from unfold.widgets import UnfoldAdminTextInputWidget

from . import batch, dossier, guardians, roster
from .admissions import can_decide, can_read, decide, decision_link
from .booking import fingerprint, may_book, possible, whatsapp_number
from .countries import country_name
from .delivery import deliver, meeting
from .family import FamilyOverview, allowed, family_link, show_children
from .models import (
    FAQ,
    Admission,
    Candidate,
    Choice,
    Contact,
    Content,
    Credential,
    Enrollment,
    History,
    LessonSlot,
    Notification,
    Parent,
    Program,
    Registration,
    Settings,
    Student,
    Teacher,
    Trial,
    ZoneInfo,
)
from .office_forms import PathForm
from .office_language import bilingual, localize_models, translated
from .office_language import label as localize
from .registration import COMMUNICATION_LANGUAGES
from .review_identity import candidates, verify_identity
from .templatetags.appointment import whatsapp

localize_models(Program._meta.app_config)


def link(obj):
    return format_html(
        '<a style="text-decoration:underline" href="{}">{}</a>',
        reverse("admin:school_" + obj._meta.model_name + "_change", args=[obj.pk]),
        obj,
    )


def dashboard(request, context):
    from .pupil_office import STAGES, queue

    cards, plots = [], []
    if can_read(request):
        for stage, icon in (("new", "person_add"), ("waiting", "hourglass_top")):
            cards.append((localize(STAGES[stage]), queue(stage).count(), icon,
                          reverse("pupil_queue", args=[stage])))
        cards.append((localize("Élèves officiels"), Admission.objects.filter(accepted=True, archived_at__isnull=True).count(),
                      "verified", reverse("admin:school_admission_changelist")))
    for model, title, icon in [
        (Trial, "Cours d’essai", "calendar_month"),
        (Parent, "Parents", "family_restroom"),
        (Teacher, "Enseignants actifs", "co_present"),
        (Contact, "Boîte de réception", "inbox"),
    ]:
        manager = admin.site._registry[model]
        if not manager.has_view_or_change_permission(request):
            continue
        url = reverse(f"admin:school_{model._meta.model_name}_changelist")
        rows = manager.get_queryset(request)
        if model is Trial:
            counts = dict(rows.values_list("status").annotate(n=Count("id")).order_by())
            if model is Trial:
                booked = rows.filter(status="none", booked_at__isnull=False).count()
                counts["none"] = counts.get("none", 0) - booked
                counts["pending"] = counts.get("pending", 0) + booked
            plots.append((localize(title), [
                (localize("Programmée" if model is Trial and key == "pending" else name), counts.get(key, 0),
                 max(1, sum(counts.values())), f"{url}?status__exact={key}")
                for key, name in model.STATES.items()
            ]))
            continue
        if model is Teacher:
            rows = rows.filter(active=True)
            url += "?active__exact=1"
        cards.append((localize(title), rows.count(), icon, url))
    context.update(title=localize("Tableau de bord"), cards=cards, plots=plots)
    return context


class ModelAdmin(UnfoldModelAdmin):
    list_max_show_all = 100
    search_help_text = translated("Rechercher…")
    actions = None
    change_list_template = "admin/selection_list.html"

    def changelist_view(self, request, extra_context=None):
        if request.method == "POST" and "_batch" in request.POST:
            return batch.administer(self, request)
        return super().changelist_view(request, {
            **(extra_context or {}), "batch_mode": batch.operation(self, request),
        })

    delete_confirmation_template = "admin/school/confirm.html"

    def lookup_allowed(self, lookup, value, request):
        # Reverse relation lookups must not reveal decisions to trial-only staff.
        if ({"admission", "lessonslot", "slots"}.intersection(lookup.split("__"))
                and not can_read(request)):
            return False
        return super().lookup_allowed(lookup, value, request)

    def response_delete(self, request, obj_display, obj_id):
        response = super().response_delete(request, obj_display, obj_id)
        target = request.POST.get("return_to", "")
        origin = target.partition("?")[0]
        listing = reverse(f"admin:school_{self.model._meta.model_name}_changelist")
        family = self.model is Registration and re.fullmatch(
            r"/admin/school/(parent|student)/[0-9]+/change/", origin
        )
        if response.status_code == 302 and (origin == listing or family):
            return redirect(target)
        return response

    def removal_proof(self, request, obj):
        related = []
        for relation in obj._meta.related_objects:
            rows = relation.related_model.objects.filter(**{relation.field.name: obj})
            if request.method == "POST":
                rows = rows.select_for_update()
            related.append((relation.related_model._meta.label,
                            list(rows.order_by("pk").values_list("pk", flat=True))))
        if self.model is Registration:
            choices = Choice.objects.filter(enrollment__request=obj).order_by("pk")
            if request.method == "POST":
                choices = choices.select_for_update()
            related.append(("choices", list(choices.values_list("pk", "updated"))))
        snapshot = (request.session.session_key, request.user.pk, obj._meta.label,
                    obj.pk, obj.updated, related)
        return salted_hmac("single-removal", repr(snapshot)).hexdigest()

    @transaction.atomic
    def delete_view(self, request, object_id, extra_context=None):
        if request.method not in ("GET", "POST"):
            return HttpResponseNotAllowed(["GET", "POST"])
        if not self.has_view_permission(request) or not self.has_delete_permission(request):
            raise PermissionDenied
        if request.method == "POST":
            if request.POST.get("post") != "yes" or not object_id.isdecimal() or "_to_field" in request.POST:
                raise PermissionDenied
            obj = get_object_or_404(self.get_queryset(request).select_for_update(of=("self",)), pk=object_id)
            if self.model in batch.DELETABLE:
                try:
                    proof = signing.loads(request.POST.get("proof", ""), salt="single-removal", max_age=600)
                except signing.BadSignature:
                    raise PermissionDenied
                if proof != self.removal_proof(request, obj):
                    raise PermissionDenied
        response = super().delete_view(request, object_id, extra_context)
        context = getattr(response, "context_data", None)
        if context and "model_count" in context:
            if self.model in batch.DELETABLE:
                context["proof"] = signing.dumps(self.removal_proof(request, context["object"]), salt="single-removal")
            context["related_count"] = sum(n for _, n in context["model_count"]) - 1
        return response

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        if not self.has_delete_permission(request):
            return columns
        return (*columns, "remove_record")

    @admin.display(description=translated("Suppression"))
    def remove_record(self, obj):
        return format_html(
            '<a class="remove-request" href="{}" aria-label="{} · {}">{}</a>',
            reverse(
                f"admin:school_{self.model._meta.model_name}_delete", args=[obj.pk]
            ),
            localize("Supprimer"),
            obj.pk,
            localize("Supprimer"),
        )

    def get_deleted_objects(self, objs, request):
        deleted, counts, missing, protected = super().get_deleted_objects(objs, request)
        # Django only checks related models registered in admin. Levels and
        # credentials are inline records and still require their own grants.
        if self.model in (Program, Teacher):
            relation, permission = (("levels", "school.delete_level") if self.model is Program
                                    else ("credentials", "school.delete_credential"))
            if not request.user.has_perm(permission) and any(
                getattr(obj, relation).exists() for obj in objs
            ):
                missing.add(permission)
        if self.model in (Candidate, Contact):
            # A notification belonging to another dossier must never cascade.
            key = self.model._meta.model_name
            others = {field: None for field in ("candidate", "contact", "request", "trial") if field != key}
            if Notification.objects.filter(**{key + "__in": objs}).exclude(**others).exists():
                protected.append(bilingual("Notification partagée", "إشعار مشترك"))
        if self.model is Registration:
            if Choice.objects.filter(enrollment__request__in=objs).exists() and not request.user.has_perm("school.delete_choice"):
                missing.add("school.delete_choice")
            if (Admission.objects.filter(enrollment__request__in=objs).exists()
                    or Trial.objects.filter(student__applications__request__in=objs).filter(
                        Q(booked_at__isnull=False) | Q(status__in=("scheduled", "completed"))
                    ).exists()
                    or Notification.objects.filter(request__in=objs).exclude(
                        trial=None, candidate=None, contact=None).exists()):
                protected.append(bilingual("Dossier protégé", "ملف محمي"))
        if self.model is Enrollment and Trial.objects.filter(
            student__applications__in=objs
        ).filter(Q(booked_at__isnull=False) | Q(status__in=("scheduled", "completed"))).exists():
            protected.append(bilingual("Essai confirmé", "حصة مؤكدة"))
        # The database locks completed trials, including indirect deletions.
        if self.model in (Student, Parent, Trial):
            field = {Student: "student", Parent: "parent", Trial: "pk"}[self.model]
            ids = [obj.pk for obj in objs]
            if Trial.objects.filter(**{f"{field}__in": ids}).filter(
                Q(status__in=("scheduled", "completed")) | Q(booked_at__isnull=False)
            ).exists():
                protected.append(
                    bilingual(
                        "Utilisez la décision individuelle pour un essai confirmé.",
                        "استعمل القرار الفردي للحصة المؤكدة.",
                    )
                )
        return deleted, counts, missing, protected


class Existing(ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        if self.model in (Settings, Content):
            return False
        return super().has_delete_permission(request, obj)


class EditorialFields:
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        name = db_field.name
        code = name.split("_")[-1]
        if code not in ("ar", "fr", "en"):
            return super().formfield_for_dbfield(db_field, request, **kwargs)
        short = name == code and self.model in (Teacher, Program, Credential)
        if short:
            kwargs["widget"] = UnfoldAdminTextInputWidget
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        field.widget.attrs.update(lang=code, dir="rtl" if code == "ar" else "ltr")
        if not short:
            field.widget.attrs["rows"] = (
                2
                if self.model == FAQ and name == code
                else 6
                if name.startswith("description")
                else 4
            )
        names = {
            Teacher: (
                ("اسم الأستاذ", "Nom de l’enseignant"),
                ("نبذة عن الأستاذ", "Biographie"),
            ),
            Program: (
                ("اسم المادة", "Nom de la matière"),
                ("محتوى البرنامج", "Contenu du programme"),
            ),
            FAQ: (("السؤال", "Question"), ("الإجابة", "Réponse")),
            Credential: (("التفاصيل", "Détails"),),
        }
        if self.model in names:
            title = names[self.model][int(name != code)][
                0 if get_language() == "ar" else 1
            ]
            field.label = f"{title} · { {'ar': 'العربية', 'fr': 'Français', 'en': 'English'}[code] }"
        return field


class LocalizedList(EditorialFields):
    def get_list_display(self, request):
        columns = super().get_list_display(request)
        if get_language() == "ar":
            return tuple("ar" if field == "fr" else field for field in columns)
        return columns


@admin.register(Program)
class Programs(LocalizedList, ModelAdmin):
    list_display = ("fr", "active")
    list_filter = ("active",)
    search_fields = ("ar", "fr", "en")

    change_list_template = "admin/program_list.html"
    languages: ClassVar = {
        "es": ("اللغة الإسبانية", "Langue espagnole", "Spanish"),
        "nl": ("اللغة الهولندية", "Langue néerlandaise", "Dutch"),
        "fr": ("اللغة الفرنسية", "Langue française", "French"),
        "de": ("اللغة الألمانية", "Langue allemande", "German"),
        "it": ("اللغة الإيطالية", "Langue italienne", "Italian"),
        "pt": ("اللغة البرتغالية", "Langue portugaise", "Portuguese"),
        "tr": ("اللغة التركية", "Langue turque", "Turkish"),
        "zh": ("اللغة الصينية", "Langue chinoise", "Chinese"),
        "ar": ("اللغة العربية", "Langue arabe", "Arabic"),
        "en": ("اللغة الإنجليزية", "Langue anglaise", "English"),
    }

    def changelist_view(self, request, extra_context=None):
        index = 0 if get_language() == "ar" else 1
        presets = [(key, names[index]) for key, names in self.languages.items()]
        return super().changelist_view(
            request, {**(extra_context or {}), "presets": presets}
        )

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        preset = self.languages.get(initial.pop("preset", ""))
        if preset:
            initial.update(zip(("ar", "fr", "en"), preset, strict=True))
        return initial

    def save_model(self, request, obj, form, change):
        if not change:
            obj.minimum_age = 4
            obj.icon = "earth"
        super().save_model(request, obj, form, change)

    def get_fieldsets(self, request, obj=None):
        return [
            (
                translated("Matière"),
                {
                    "fields": ("active", "image"),
                    "description": translated(
                        "Activez la matière pour la publier. Les trois niveaux sont automatiques : Débutant, Intermédiaire et Avancé. "
                        "Dans les descriptions, commencez chaque point du programme par « - » suivi d’une espace."
                    ),
                },
            ),
            ("العربية", {"fields": ("ar", "description_ar")}),
            ("Français", {"fields": ("fr", "description_fr")}),
            ("English", {"fields": ("en", "description_en")}),
        ]


class Credentials(EditorialFields, StackedInline):
    model = Credential
    extra = 0


@admin.register(Teacher)
class Teachers(LocalizedList, ModelAdmin):
    inlines = (Credentials,)
    list_display = ("fr", "active")
    list_filter = ("active", "specialties")
    fieldsets = (
        (
            None,
            {
                "fields": ("active", "image", "specialties", "private_email"),
                "description": translated(
                    "Saisissez le nom et la biographie dans chaque langue. Ajoutez les diplômes, spécialités, langues et expériences ci-dessous."
                ),
            },
        ),
        (
            translated("Profil"),
            {
                "fields": (
                    "ar",
                    "description_ar",
                    "fr",
                    "description_fr",
                    "en",
                    "description_en",
                )
            },
        ),
    )


@admin.register(FAQ)
class Questions(LocalizedList, ModelAdmin):
    fieldsets = (
        (translated("Classement"), {"fields": ("topic", "position", "active")}),
        (translated("العربية"), {"fields": ("ar", "description_ar")}),
        (translated("Français"), {"fields": ("fr", "description_fr")}),
        (translated("English"), {"fields": ("en", "description_en")}),
    )
    list_display = ("position", "fr", "topic", "active")
    search_fields = ("ar", "fr", "en")
    list_filter = ("topic", "active")
    ordering = ("topic", "position", "pk")


@admin.register(Content)
class Copy(LocalizedList, Existing):
    list_display = ("key", "fr")
    search_fields = ("key", "fr", "ar", "en")
    readonly_fields = ("key",)


@admin.register(Settings)
class Config(Existing):
    fieldsets = (
        (
            translated("Identité du site"),
            {"fields": ("brand", "logo", "hero", "default_language")},
        ),
        (
            translated("Chiffres de l’académie"),
            {
                "fields": (
                    "stat_students",
                    "stat_countries",
                    "stat_teachers",
                    "stat_lessons",
                ),
                "description": translated(
                    "Vide : calcul automatique (inscriptions acceptées ou terminées, pays, enseignants actifs et cours d’essai effectués). Zéro : masquer. Saisissez un total vérifié pour remplacer le calcul."
                ),
            },
        ),
        (translated("Coordonnées"), {"fields": ("email", "whatsapp")}),
        (
            translated("Réseaux sociaux"),
            {"fields": ("instagram", "tiktok", "facebook", "youtube")},
        ),
    )


def family_location(parent):
    return render_to_string("admin/local_clock.html", {"parent": parent})


@admin.register(Parent)
class Parents(Existing):
    change_form_template = "admin/parent_detail.html"

    def has_change_permission(self, request, obj=None):
        return False

    list_display = ("name", "email", "whatsapp", "residence")

    @admin.display(description=translated("Pays"), ordering="country")
    def residence(self, obj):
        return family_location(obj)

    search_fields = ("name", "email", "whatsapp")

    def has_delete_permission(self, request, obj=None):
        # Membership is derived. Removing a contact would cascade into siblings.
        return False

    def get_queryset(self, request):
        return guardians.directory().order_by("name", "pk")

    def get_list_display(self, request):
        if can_read(request):
            return ("name", "official_children", "email", "whatsapp", "residence")
        return self.list_display

    @admin.display(description=translated("Élèves officiels"))
    def official_children(self, obj):
        return format_html_join(" · ", '<a class="family-link" href="{}"><bdi>{}</bdi></a>', (
            (reverse("admin:school_admission_change", args=[pk]), name)
            for pk, name in guardians.children(obj)
        ))

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        context["current_model"] = "parent"
        if obj and can_read(request):
            context["official_children"] = self.official_children(obj)
        return super().render_change_form(request, context, add, change, form_url, obj)


class Choices(StackedInline):
    model = Choice
    extra = 0


@admin.register(Enrollment)
class Profiles(Existing):
    form = PathForm
    fieldsets = (
        (translated("Dossier"), {"fields": ("student", "request")}),
        (
            translated("Profil de l’enfant"),
            {"fields": ("language", "gender", "information")},
        ),
    )
    readonly_fields = ("request", "student")
    inlines = (Choices,)
    list_display = ("profile_child", "request", "language")
    list_display_links = ("request",)

    @admin.display(description=translated("student"), ordering="student__name")
    def profile_child(self, obj):
        return family_link(obj.request_id, obj.student.name)

    search_fields = ("student__name", "request__parent__name")

    def has_view_permission(self, request, obj=None):
        return (allowed(request, Student) and allowed(request, Registration)
                and super().has_view_permission(request, obj))

    def has_change_permission(self, request, obj=None):
        return (allowed(request, Student) and allowed(request, Registration)
                and super().has_change_permission(request, obj))

    def get_search_fields(self, request):
        return self.search_fields if allowed(request, Parent) else ("student__name",)

    def get_urls(self):
        return [path("<int:pk>/review-identity/", self.admin_site.admin_view(self.review),
                     name="school_enrollment_review_identity"), *super().get_urls()]

    def review(self, request, pk):
        if not request.user.is_superuser:
            raise PermissionDenied
        if request.method not in ("GET", "POST"):
            return HttpResponse(status=405)
        entry = get_object_or_404(Enrollment.objects.select_related("student", "request__parent"), pk=pk)
        if entry.identity_status != "pending":
            return redirect("admin:school_registration_change", entry.request_id)
        options = [entry.student, *candidates(entry)]
        ar = get_language() == "ar"
        form = forms.Form(request.POST if request.method == "POST" else None)
        form.fields["target"] = forms.ChoiceField(
            label=bilingual("Dossier à confirmer", "الملف المراد تأكيده"),
            choices=[(str(student.pk), f"#{student.pk} · {student.name} ({student.birth})" + (
                bilingual(" — nouveau dossier séparé", " — ملف جديد مستقل") if student.pk == entry.student_id else ""
            )) for student in options], widget=forms.RadioSelect,
        )
        form.fields["confirmed"] = forms.BooleanField(label=bilingual(
            "J’ai vérifié l’identité et la qualité du responsable légal hors ligne et je confirme ce rapprochement.",
            "تحققت من الهوية وصفة ولي الأمر خارج الموقع، وأؤكد هذا الاختيار.",
        ))
        if form.is_valid():
            try:
                with transaction.atomic():
                    entry, source_id, target_id = verify_identity(pk, form.cleaned_data["target"])
                    self.log_change(request, entry, f"Identity reviewed: student {source_id} -> {target_id}")
            except (ValidationError, IntegrityError):
                form.add_error(None, bilingual(
                    "Le dossier doit être revu manuellement; aucune modification n’a été faite.",
                    "تجب مراجعة الملف يدوياً؛ لم يتم إجراء أي تعديل.",
                ))
            else:
                self.message_user(request, bilingual("Identité vérifiée.", "تم التحقق من الهوية."))
                return redirect("admin:school_registration_change", entry.request_id)
        return TemplateResponse(request, "admin/review_identity.html", {
            **self.admin_site.each_context(request), "opts": self.model._meta,
            "title": bilingual("Vérification de l’identité", "التحقق من الهوية"),
            "entry": entry, "form": form, "ar": ar,
        })


def safe(value):
    value = str(value)
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@"))
        or value.startswith(("\t", "\r", "\n"))
        else value
    )


@admin.action(
    description=translated("Exporter la sélection (CSV)"), permissions=["export"]
)
def export(modeladmin, request, queryset):
    response = HttpResponse(
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename=inscriptions.csv",
            "Cache-Control": "no-store",
        },
    )
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(
        [
            "Référence",
            "Date",
            "Statut",
            "Parent",
            "Email",
            "WhatsApp",
            "Pays",
            "GMT",
            "Jours",
            "Heures",
            "Remarques",
            "Élève",
            "Naissance",
            "Genre",
            "Langue",
            "Informations",
            "Programme",
            "Niveau",
            "Expérience",
            "Objectifs",
        ]
    )
    for r in queryset.select_related("parent").prefetch_related(
        "pupils__student", "pupils__choices__level__program"
    ):
        p = r.parent
        for e in r.pupils.all():
            for c in e.choices.all():
                writer.writerow(
                    map(
                        safe,
                        [
                            r.reference,
                            r.created,
                            r.status,
                            p.name,
                            p.email,
                            p.whatsapp,
                            p.place,
                            p.gmt_offset(),
                            r.days,
                            r.hours,
                            r.schedule_notes,
                            e.student.name,
                            e.student.birth,
                            e.gender,
                            e.language,
                            e.information,
                            c.level.program,
                            c.level.fr,
                            c.experience,
                            c.goals,
                        ],
                    )
                )
    return response


class ResidenceFilter(admin.SimpleListFilter):
    title = translated("Pays")
    parameter_name = "parent__country"

    def lookups(self, request, model_admin):
        codes = (
            model_admin.get_queryset(request)
            .order_by()
            .values_list("parent__country", flat=True)
            .distinct()
        )
        return sorted(
            ((code, country_name(code)) for code in codes), key=lambda pair: pair[1]
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(parent__country=self.value())
        return queryset


@admin.register(Registration)
class Requests(FamilyOverview, ModelAdmin):
    list_display = ("parent", "country", "registered", "open_file")
    list_before_template = "admin/registration_tools.html"
    search_help_text = translated("Nom, e-mail ou WhatsApp")

    @admin.display(description=translated("Date d’inscription"), ordering="created")
    def registered(self, obj):
        return format_html(
            '<time dir="ltr" datetime="{}">{}</time>',
            obj.created.isoformat(),
            obj.created.strftime("%d/%m/%Y"),
        )

    @admin.display(description=translated("Dossier"))
    def open_file(self, obj):
        return format_html(
            '<a class="open-family" href="{}">{} <span class="material-symbols-outlined" aria-hidden="true">arrow_forward</span></a>',
            reverse("admin:school_registration_change", args=[obj.pk]),
            localize("Voir la fiche"),
        )

    def changelist_view(self, request, extra_context=None):
        if request.method == "POST" and "_export_csv" in request.POST:
            if not self.has_export_permission(request) or not self.has_view_permission(
                request
            ):
                raise PermissionDenied
            return export(self, request, self.get_changelist_instance(request).queryset)
        return super().changelist_view(request, extra_context)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("parent")
            .prefetch_related("pupils__student")
        )

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        if not allowed(request, Parent):
            fields = tuple("reference" if field == "parent" else field for field in fields if field != "country")
        return fields

    def get_search_fields(self, request):
        fields = ["reference"]
        if allowed(request, Parent):
            fields.extend(("parent__name", "parent__email", "parent__whatsapp"))
        if show_children(request):
            fields.append("pupils__student__name")
        return fields

    def get_list_filter(self, request):
        fields = ["status", "created"]
        if allowed(request, Parent):
            fields.append(ResidenceFilter)
        if show_children(request):
            fields.append("pupils__choices__level__program")
        return fields

    search_fields = (
        "reference",
        "parent__name",
        "parent__email",
        "parent__whatsapp",
        "pupils__student__name",
    )
    list_filter = (
        "status",
        ResidenceFilter,
        "pupils__choices__level__program",
        "created",
    )
    fieldsets = ((translated("Suivi de la demande"), {"fields": ("status", "notes")}),)

    def has_add_permission(self, request):
        return False

    def has_export_permission(self, request):
        return request.user.is_superuser

    @admin.display(description=translated("Pays"))
    def country(self, obj):
        return family_location(obj.parent)


@admin.register(Student)
class Students(FamilyOverview, Existing):
    change_form_template = "admin/student_detail.html"

    def has_change_permission(self, request, obj=None):
        return False

    list_display = ("name", "age_years", "families", "eligibility")
    search_fields = ("name", "applications__request__parent__name")

    def get_list_display(self, request):
        fields = list(super().get_list_display(request))
        if not (allowed(request, Parent) and allowed(request, Registration) and allowed(request, Enrollment)):
            fields.remove("families")
        if not (allowed(request, Trial) and allowed(request, Parent)):
            fields.remove("eligibility")
        return fields

    def get_search_fields(self, request):
        if allowed(request, Parent) and allowed(request, Registration) and allowed(request, Enrollment):
            return self.search_fields
        return ("name",)

    def lookup_allowed(self, lookup, value, request):
        if lookup.startswith("applications__") and not (allowed(request, Parent) and allowed(request, Registration) and allowed(request, Enrollment)):
            return False
        if lookup.startswith("trial__") and not (allowed(request, Trial) and allowed(request, Parent)):
            return False
        return super().lookup_allowed(lookup, value, request)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("trial__parent")
            .prefetch_related("applications__request__parent")
        )

    @admin.display(description=translated("Âge"), ordering="-birth")
    def age_years(self, obj):
        return obj.age

    @admin.display(description=translated("Parents"))
    def families(self, obj):
        parents = {
            e.request.parent_id: e.request.parent for e in obj.applications.all()
        }
        trial = getattr(obj, "trial", None)
        if trial:
            parents.setdefault(trial.parent_id, trial.parent)
        return format_html_join(
            ", ",
            "{} ({})",
            ((parent, family_location(parent)) for parent in parents.values()),
        )

    @admin.display(description=translated("eligibility"))
    def eligibility(self, obj):
        trial = getattr(obj, "trial", None)
        if not trial:
            return "—"
        return render_to_string("admin/trial_slot.html", {"trial": trial})


class Log(TabularInline):
    model = History
    fields = readonly_fields = ("created", "status", "start", "end", "teacher")
    can_delete = False
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False


@admin.action(
    description=translated("Envoyer le lien aux parents vérifiés par e-mail"),
    permissions=["change"],
)
def send_meet(modeladmin, request, queryset):
    for trial in queryset:
        if trial.status != "scheduled" or not trial.verified:
            modeladmin.message_user(
                request,
                "Confirmez le rendez-vous et vérifiez le destinataire.",
                messages.ERROR,
            )
            continue
        meeting(trial)
        modeladmin.message_user(request, localize("Demande d’envoi traitée."))


@admin.action(
    description=translated("Envoyer le lien à l’enseignant affecté"),
    permissions=["change"],
)
def send_teacher(modeladmin, request, queryset):
    for trial in queryset:
        if (
            trial.status != "scheduled"
            or not trial.teacher
            or not trial.teacher.active
            or not trial.teacher.private_email
        ):
            modeladmin.message_user(
                request,
                "Cours confirmé et e-mail professionnel vérifié requis.",
                messages.ERROR,
            )
            continue
        meeting(trial, teacher=True)
        modeladmin.message_user(request, localize("Demande d’envoi traitée."))


class TrialStatus(admin.SimpleListFilter):
    title = translated("status")
    parameter_name = "status__exact"

    def lookups(self, request, model_admin):
        return [
            ("planned", localize("Essais programmés")),
            *(
                (key, localize("Programmée" if key == "pending" else label))
                for key, label in Trial.STATES.items()
            ),
        ]

    def queryset(self, request, queryset):
        state = self.value() or "planned"
        if state == "planned":
            return queryset.filter(Q(status__in=("pending", "scheduled")) | Q(status="none", booked_at__isnull=False))
        if state == "none":
            return queryset.filter(status="none", booked_at__isnull=True)
        if state == "pending":
            return queryset.filter(Q(status="pending") | Q(status="none", booked_at__isnull=False))
        return queryset if state == "all" else queryset.filter(status=state)

    def choices(self, changelist):
        for value, label in [
            *self.lookup_choices,
            ("all", localize("Toutes les séances")),
        ]:
            yield {
                "selected": (self.value() or "planned") == value,
                "query_string": changelist.get_query_string(
                    {self.parameter_name: value}
                ),
                "display": label,
            }


def trial_profile(obj):
    # A child can have several registrations. Only use the one linked to this trial's parent.
    record = getattr(obj.parent, "registration", None)
    if record:
        return next(
            (
                entry
                for entry in record.pupils.all()
                if entry.student_id == obj.student_id
            ),
            None,
        )
    return None


class PlanForm(forms.Form):
    date = forms.DateField(
        label=translated("Date"),
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    time = forms.TimeField(
        label=translated("Heure du cours"),
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )

    def clean(self):
        values = super().clean()
        if "date" in values and "time" in values:
            start = from_current_timezone(
                datetime.combine(values["date"], values["time"])
            ).astimezone(UTC)
            if start <= timezone.now():
                raise forms.ValidationError(localize("Choisissez un horaire futur."))
            values["start"] = start
        return values


class TrialForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        if self.instance.pk and self.instance.confirmed and not hasattr(self.instance, "admission"):
            if (not data.get("verified") or data.get("status") in ("cancelled", "none")
                    or (not self.instance.booked_at and data.get("status") == "pending")):
                raise forms.ValidationError(bilingual(
                    "Cet élève reste en attente. Utilisez Accepter ou Refuser depuis sa fiche.",
                    "يبقى التلميذ قيد الانتظار. استعمل القبول أو الرفض من ملفه.",
                ))
        return data


@admin.register(Trial)
class Trials(Existing):
    form = TrialForm

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        field = super().formfield_for_choice_field(db_field, request, **kwargs)
        if db_field.name == "status":
            field.choices = [
                (key, localize("Programmée") if key == "pending" else label)
                for key, label in field.choices
            ]
        return field

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        if not can_read(request) or request.GET.get("status__exact") not in ("all", "completed"):
            return columns

        writable = can_decide(request)

        @admin.display(description=translated("Admission"))
        def outcome(obj):
            return decision_link(obj, writable, trial_profile(obj))

        return (*columns, outcome)

    def get_urls(self):
        return [
            path("<int:pk>/decide/", self.admin_site.admin_view(decide),
                 name="school_trial_decide"),
            path(
                "<int:pk>/plan/",
                self.admin_site.admin_view(self.plan),
                name="school_trial_plan",
            ),
            *super().get_urls(),
        ]

    def notify_schedule(self, request, trial, previous):
        if (
            trial.status not in ("pending", "scheduled")
            or trial.start <= timezone.now()
        ):
            return
        if previous == trial.start:
            return

        def send():
            event = deliver(
                "Replanning" if previous else "Planning",
                trial.parent.email,
                trial=trial,
            )
            if event.state == "Accepté par le fournisseur":
                self.message_user(
                    request,
                    bilingual(
                        "Horaire envoyé au parent.", "تم إرسال الموعد إلى ولي الأمر."
                    ),
                )
            else:
                self.message_user(
                    request,
                    bilingual(
                        "Horaire enregistré, mais l’envoi au parent n’a pas pu être confirmé.",
                        "تم حفظ الموعد، لكن تعذّر تأكيد إرسال البريد إلى ولي الأمر.",
                    ),
                    messages.WARNING,
                )

        transaction.on_commit(send)

    def save_model(self, request, obj, form, change):
        previous = (
            Trial.objects.select_for_update()
            .filter(pk=obj.pk, status__in=("pending", "scheduled"))
            .values_list("start", flat=True)
            .first()
        )
        super().save_model(request, obj, form, change)
        self.notify_schedule(request, obj, previous)

    @transaction.atomic
    def plan(self, request, pk):
        trials = Trial.objects.select_related("parent", "student")
        if request.method == "POST":
            trials = trials.select_for_update()
        trial = get_object_or_404(trials, pk=pk)
        if not self.has_change_permission(request, trial):
            raise PermissionDenied
        if trial.status not in ("none", "pending"):
            return redirect("admin:school_trial_change", trial.pk)
        with timezone.override(ZoneInfo(trial.parent.timezone)):
            initial = {}
            if trial.start:
                local = timezone.localtime(trial.start)
                initial = {"date": local.date(), "time": local.time()}
                if (
                    request.method == "POST"
                    and request.POST.get("previous") != trial.start.isoformat()
                ):
                    self.message_user(
                        request, localize("Horaire déjà modifié."), messages.WARNING
                    )
                    return redirect("admin:school_trial_changelist")
            form = PlanForm(
                request.POST if request.method == "POST" else None, initial=initial
            )
            form.fields["date"].widget.attrs["min"] = timezone.localdate().isoformat()
            if form.is_valid():
                previous = trial.start
                trial.start = form.cleaned_data["start"]
                trial.end = trial.start + timedelta(hours=1)
                trial.status = "pending"
                trial.save()
                self.log_change(request, trial, "Date et heure du cours programmées")
                if previous == trial.start:
                    self.message_user(request, localize("Cours programmé."))
                else:
                    self.notify_schedule(request, trial, previous)
                return redirect("admin:school_trial_changelist")
            entry = trial_profile(trial)
            fresh = entry and not trial.booked_at and not trial.start and may_book(request)
            context = {
                **self.admin_site.each_context(request),
                "entry": entry if fresh else None,
                "booking_check": fingerprint(entry, trial, request.user)
                    if fresh and possible(entry, trial, request.user) else None,
                "title": localize("Programmer le cours d’essai"),
                "opts": self.model._meta,
                "trial": trial,
                "previous": trial.start.isoformat() if trial.start else "",
                "form": form,
            }
        return TemplateResponse(request, "admin/trial_plan.html", context)

    fieldsets = (
        (translated("Participants"), {"fields": ("student", "recipient", "teacher")}),
        (translated("Rendez-vous"), {"fields": ("status", "start", "end", "local")}),
        (translated("Accès au cours"), {"fields": ("meet", "verified")}),
    )

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if request.method == "POST" and "_send_link" in request.POST:
            trial = get_object_or_404(self.get_queryset(request), pk=object_id)
            if not self.has_change_permission(request, trial):
                raise PermissionDenied
            handler = {"parent": send_meet, "teacher": send_teacher}.get(
                request.POST["_send_link"]
            )
            if handler:
                handler(self, request, [trial])
            return redirect("admin:school_trial_change", trial.pk)
        if (
            request.method == "GET"
            and object_id.isdecimal()
            and self.has_change_permission(request)
            and Trial.objects.filter(pk=object_id, status="none").exists()
        ):
            return self.plan(request, int(object_id))
        if request.method == "GET" and object_id.isdecimal() and can_read(request):
            trial = self.get_queryset(request).filter(pk=object_id, status="completed").first()
            if trial:
                extra_context = {
                    **(extra_context or {}),
                    "decision_link": decision_link(trial, can_decide(request), trial_profile(trial)),
                    "decision": getattr(trial, "admission", None),
                    "pupil_entry": trial_profile(trial),
                }
        return super().change_view(request, object_id, form_url, extra_context)

    list_before_template = "admin/trial_tabs.html"
    list_display_links = ("lesson_time",)
    list_display = (
        "child_name",
        "child_age",
        "country",
        "subjects",
        "communication",
        "parent_phone",
        "lesson_date",
        "lesson_time",
    )
    list_filter = (TrialStatus, "teacher", "start")
    ordering = ("start", "pk")

    def get_queryset(self, request):
        rows = super().get_queryset(request)
        if can_read(request):
            rows = rows.select_related("admission")
        return (
            rows.select_related("student", "parent", "parent__registration")
            .prefetch_related("parent__registration__pupils__choices__level__program")
        )

    @admin.display(description=translated("student"), ordering="student__name")
    def child_name(self, obj):
        return format_html(
            '<a class="family-link" href="{}">{}</a>',
            reverse("admin:school_student_change", args=[obj.student_id]),
            obj.student.name.upper(),
        )

    @admin.display(description=translated("Âge"), ordering="-student__birth")
    def child_age(self, obj):
        return obj.student.age

    @admin.display(description=translated("Pays"), ordering="parent__country")
    def country(self, obj):
        return family_location(obj.parent)

    @admin.display(description=translated("Matières choisies"))
    def subjects(self, obj):
        entry = trial_profile(obj)
        return (
            ("، " if get_language() == "ar" else ", ").join(
                str(c.level.program) for c in entry.choices.all()
            )
            if entry
            else bilingual("Non renseigné", "غير متوفر")
        )

    @admin.display(description=translated("Langue de communication"))
    def communication(self, obj):
        entry = trial_profile(obj)
        labels = COMMUNICATION_LANGUAGES.get(entry.language) if entry else None
        language = (
            labels[0 if get_language() == "ar" else 1]
            if labels
            else (entry.language if entry else "")
        )
        return language or bilingual("Non renseignée", "غير متوفرة")

    @admin.display(description="WhatsApp")
    def parent_phone(self, obj):
        return render_to_string("admin/whatsapp.html", whatsapp(obj.parent, obj))

    @admin.display(description=translated("Date"), ordering="start")
    def lesson_date(self, obj):
        if obj.start:
            return format_html(
                '<bdi dir="ltr">{}</bdi>',
                obj.start.astimezone(ZoneInfo(obj.parent.timezone)).strftime(
                    "%d/%m/%Y"
                ),
            )
        return None

    @admin.display(description=translated("Heure du cours"), ordering="start")
    def lesson_time(self, obj):
        if obj.start:
            return format_html(
                '<bdi class="trial-hour" dir="ltr">{}</bdi>',
                obj.start.astimezone(ZoneInfo(obj.parent.timezone)).strftime("%H:%M"),
            )
        return bilingual("Voir le cours", "عرض الحصة")

    search_fields = ("student__name", "parent__name")
    readonly_fields = ("student", "recipient", "local")
    change_form_outer_after_template = "admin/trial_delivery.html"
    inlines = (Log,)

    @admin.display(description=translated("recipient"))
    def recipient(self, obj):
        return format_html(
            "{} · {}{}", obj.parent, obj.parent.email, self.parent_phone(obj)
        )

    @admin.display(description=translated("local"))
    def local(self, obj):
        return (
            obj.start.astimezone(ZoneInfo(obj.parent.timezone)).strftime(
                "%Y-%m-%d %H:%M"
            )
            if obj.start
            else "—"
        )

    def related_permissions(self, request):
        return all(allowed(request, model) for model in (Parent, Student, Enrollment, Registration))

    def has_view_permission(self, request, obj=None):
        return self.related_permissions(request) and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self.related_permissions(request) and (not obj or obj.status != "completed") and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self.related_permissions(request) and super().has_delete_permission(request, obj)


@admin.register(Notification)
class Notifications(Existing):
    list_display = ("created", "channel", "state", "source", "read")
    list_editable = ("read",)
    list_filter = ("read", "channel", "state")
    readonly_fields = ("created", "channel", "state", "source")
    fields = readonly_fields + ("read",)

    @admin.display(description=translated("source"))
    def source(self, obj):
        return link(obj.request or obj.trial or obj.contact or obj.candidate)


@admin.register(Contact)
class Contacts(ModelAdmin):
    list_display = ("name", "kind", "email", "language", "created")
    readonly_fields = ("name", "kind", "email", "language", "message", "created")
    fields = readonly_fields
    ordering = ("-created",)
    list_filter = ("kind",)
    list_before_template = "admin/feedback_tools.html"
    _delete_all_salt = "school.contact.delete-all.v2"

    def has_add_permission(self, request):
        return False

    def get_urls(self):
        return [
            path("delete-all/", self.admin_site.admin_view(self.delete_all),
                 name="school_contact_delete_all"),
            *super().get_urls(),
        ]

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {
            **(extra_context or {}),
            "can_delete_all_feedback": self.has_view_permission(request) and self.has_delete_permission(request),
        })

    def _session_binding(self, request):
        return salted_hmac(self._delete_all_salt, request.session.session_key or "").hexdigest()

    def _feedback_scope(self, records, lock=False):
        ids = [record.pk for record in records]
        notices = Notification.objects.filter(contact_id__in=ids).order_by("pk")
        if lock:
            notices = notices.select_for_update()
        links = list(notices.values_list("pk", "contact_id", "updated"))
        items = [(record.pk, record.updated) for record in records]
        return salted_hmac(self._delete_all_salt, repr((items, links))).hexdigest()

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        # Both the existing selected action and full cleanup stop on shared links.
        if not (self.has_view_permission(request) and self.has_delete_permission(request)):
            raise PermissionDenied
        records = list(queryset.select_for_update().order_by("pk"))
        self._feedback_scope(records, lock=True)
        _, _, missing, protected = self.get_deleted_objects(records, request)
        if missing or protected:
            raise PermissionDenied
        super().delete_queryset(request, Contact.objects.filter(pk__in=[row.pk for row in records]))

    def delete_all(self, request):
        if not (self.has_view_permission(request) and self.has_delete_permission(request)):
            raise PermissionDenied
        if request.method not in ("GET", "POST"):
            return HttpResponseNotAllowed(["GET", "POST"])
        listing = reverse("admin:school_contact_changelist")
        tickets = self.get_queryset(request).order_by("pk")
        if request.method == "POST":
            # The signed, expiring snapshot is bound to this staff session.
            # New feedback arriving after confirmation is never included.
            try:
                snapshot = signing.loads(request.POST.get("snapshot", ""), salt=self._delete_all_salt, max_age=300)
                if (snapshot["user"] != request.user.pk or
                    snapshot["session"] != self._session_binding(request) or
                    request.POST.get("confirm") != "yes" or
                    type(snapshot["last"]) is not int or snapshot["last"] < 1 or
                    type(snapshot["count"]) is not int or snapshot["count"] < 1):
                    raise ValueError
            except (signing.BadSignature, ValueError, TypeError, KeyError):
                return HttpResponseBadRequest(bilingual(
                    "Confirmation invalide ou expirée. Rouvrez la liste.",
                    "التأكيد غير صالح أو انتهت مدته. افتح القائمة من جديد.",
                ))
            with transaction.atomic():
                queryset = tickets.filter(pk__lte=snapshot["last"]).select_for_update()
                # Evaluate the lock before checking the confirmed record count.
                records = list(queryset)
                if len(records) != snapshot["count"]:
                    self.message_user(request, bilingual(
                        "Les dossiers ont changé. Confirmez la nouvelle liste.",
                        "تغيّرت السجلات. يرجى تأكيد القائمة الجديدة.",
                    ), messages.WARNING)
                    return redirect("admin:school_contact_delete_all")
                digest = self._feedback_scope(records, lock=True)
                _, _, perms_lacking, protected = self.get_deleted_objects(records, request)
                if perms_lacking or protected:
                    raise PermissionDenied
                if digest != snapshot.get("digest"):
                    self.message_user(request, bilingual(
                        "Les messages ou notifications ont changé. Vérifiez le nouveau total.",
                        "تغيّرت الرسائل أو الإشعارات. راجع العدد الجديد.",
                    ), messages.WARNING)
                    return redirect("admin:school_contact_delete_all")
                self.log_deletions(request, records)
                super().delete_queryset(request, tickets.filter(pk__in=[row.pk for row in records]))
            self.message_user(request, bilingual(
                f"{snapshot['count']} réclamations et remarques supprimées.",
                f"تم حذف {snapshot['count']} من الشكايات والملاحظات.",
            ), messages.SUCCESS)
            return redirect(listing)

        records = list(tickets)
        count = len(records)
        snapshot = {"count": count, "last": records[-1].pk if records else None,
                    "digest": self._feedback_scope(records)}
        _, counts, perms_lacking, protected = self.get_deleted_objects(records, request)
        token = signing.dumps({
            **snapshot, "user": request.user.pk, "session": self._session_binding(request),
        }, salt=self._delete_all_salt) if count and not perms_lacking and not protected else ""
        return TemplateResponse(request, "admin/feedback_delete_all.html", {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": bilingual("Supprimer toutes les réclamations et remarques", "حذف كل الشكايات والملاحظات"),
            "count": count,
            "related_count": max(0, sum(counts.values()) - count),
            "snapshot": token,
            "perms_lacking": perms_lacking,
            "protected": protected,
            "listing": listing,
        })


@admin.register(Candidate)
class Candidates(ModelAdmin):
    list_display = ("name", "subject", "email", "created", "download")
    readonly_fields = ("name", "email", "subject", "experience", "created", "download")
    fields = readonly_fields
    search_fields = ("name", "email", "subject")

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).defer("cv")

    def get_urls(self):
        return [
            path(
                "<int:pk>/cv/", self.admin_site.admin_view(self.cv), name="candidate_cv"
            )
        ] + super().get_urls()

    @admin.display(description="CV")
    def download(self, obj):
        return format_html(
            '<a href="{}">CV (PDF)</a>', reverse("admin:candidate_cv", args=[obj.pk])
        )

    def cv(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        obj = get_object_or_404(Candidate, pk=pk)
        if not self.has_view_permission(request, obj):
            raise PermissionDenied
        response = HttpResponse(bytes(obj.cv), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="CV-{pk}.pdf"'
        response["Cache-Control"] = "private, no-store"
        return response


class RequestedSubject(admin.RelatedFieldListFilter):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title = localize("Matières demandées")


class ConfirmedLessons(StackedInline):
    model = LessonSlot
    extra = 0
    fields = (("program", "teacher"), ("day", "start", "timezone"))


@admin.register(Admission)
class OfficialStudents(Existing):
    search_help_text = translated("Rechercher un élève…")
    list_before_template = "admin/roster_tabs.html"

    def get_urls(self):
        return [path("export.pdf", self.admin_site.admin_view(dossier.export), name="school_admission_pdf"),
                path("<int:pk>/roster/", self.admin_site.admin_view(roster.membership),
                     name="school_admission_roster"), *super().get_urls()]

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        return (*fields, "roster_action" if roster.may_manage(request) else "open_record")

    @admin.display(description=translated("Actions"))
    def open_record(self, obj):
        return format_html(
            '<a class="folio-open" href="{}" aria-label="{} · {}">{}</a>',
            reverse("admin:school_admission_change", args=[obj.pk]),
            bilingual("Ouvrir", "فتح الملف"), obj, bilingual("Ouvrir", "فتح الملف"),
        )

    @admin.display(description=translated("Actions"))
    def roster_action(self, obj):
        title = roster.action_label(obj.archived_at)
        return format_html(
            '<div class="folio-actions">{}<a class="roster-action" href="{}" aria-label="{} · {}">{}</a></div>',
            self.open_record(obj), reverse("admin:school_admission_roster", args=[obj.pk]), title, obj, title,
        )

    list_display = ("pupil", "subject", "admitted", "standing")

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {
            **(extra_context or {}), "may_export": dossier.can_export(request),
        })

    @admin.display(description=translated("Programme"))
    def subject(self, obj):
        subjects = dict.fromkeys(str(slot.program) for slot in obj.slots.all())
        return " · ".join(subjects) or self.requested(obj)

    @admin.display(description=translated("Statut"))
    def standing(self, obj):
        text = bilingual("Archivé", "مؤرشف") if obj.archived_at else bilingual("Actif", "نشط")
        return format_html('<span class="folio-state">{}</span><details class="slot-hint"><summary>{}</summary>{}</details>',
                           text, bilingual("Horaire", "التوقيت"), self.timetable(obj))
    list_filter = (
        roster.RosterFilter,
        ("enrollment__choices__level__program", RequestedSubject),
        "slots__program", "slots__teacher", "decided_at",
    )
    search_fields = ("trial__student__name",)
    list_per_page = 30
    readonly_fields = ("profile",)
    fields = (*readonly_fields, "notes")
    inlines = (ConfirmedLessons,)

    def has_view_permission(self, request, obj=None):
        return can_read(request) and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return can_read(request) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return (
            super().get_queryset(request).filter(accepted=True)
            .select_related("trial__student", "enrollment__request__parent", "decided_by")
            .prefetch_related("slots__program", "slots__teacher",
                              "enrollment__choices__level__program")
        )

    @admin.display(description=translated("Élève"), ordering="trial__student__name")
    def pupil(self, obj):
        return format_html('<bdi class="family-link">{}</bdi>', obj.trial.student.name)

    @admin.display(description=translated("Date d’inscription"), ordering="enrollment__request__created")
    def registered(self, obj):
        return timezone.localdate(obj.enrollment.request.created).strftime("%d/%m/%Y")

    @admin.display(description=translated("Date d’admission"), ordering="decided_at")
    def admitted(self, obj):
        return timezone.localdate(obj.decided_at).strftime("%d/%m/%Y")

    @admin.display(description=translated("Matières demandées"))
    def requested(self, obj):
        return " · ".join(str(c.level.program) for c in obj.enrollment.choices.all()) or "—"

    @admin.display(description=translated("Horaire confirmé"))
    def timetable(self, obj):
        return format_html_join(
            "", '<div class="official-slot"><strong>{}</strong> · {} <bdi dir="ltr">{} · {}</bdi>'
            '<small>{}</small></div>',
            ((s.program, s.get_day_display(), s.start.strftime("%H:%M"), s.timezone, s.teacher)
             for s in obj.slots.all()),
        ) or bilingual("À définir", "لم يحدد بعد")

    @admin.display(description=translated("Dossier de l’élève"))
    def profile(self, obj):
        return render_to_string("admin/official_profile.html", {
            "entry": obj.enrollment, "trial": obj.trial,
            "groups": dossier.sections(obj.enrollment, obj.trial, obj),
            "wa_number": whatsapp_number(obj.enrollment.request.parent),
        })

    @admin.display(description=translated("Décision"))
    def audit(self, obj):
        return format_html("{} · {} · {}", timezone.localtime(obj.decided_at).strftime(
            "%d/%m/%Y %H:%M %Z"), obj.decided_by, obj.reason or "—")


# Account administration is separate from office record selections.
admin.site.unregister(User)


@admin.register(User)
class AccountAdmin(UserAdmin):
    actions = None

    def has_delete_permission(self, request, obj=None):
        if obj and (obj.pk == request.user.pk or obj.is_superuser or (obj.is_active and obj.is_staff)):
            return False
        return super().has_delete_permission(request, obj)

    @transaction.atomic
    def delete_model(self, request, obj):
        current = User.objects.select_for_update().get(pk=obj.pk)
        if not self.has_delete_permission(request, current):
            raise PermissionDenied
        super().delete_model(request, current)
