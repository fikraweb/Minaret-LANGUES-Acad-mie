import csv
from datetime import UTC, datetime, timedelta
from typing import ClassVar

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.forms.utils import from_current_timezone
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.utils.translation import get_language
from unfold.admin import ModelAdmin as UnfoldModelAdmin
from unfold.admin import StackedInline, TabularInline
from unfold.widgets import UnfoldAdminTextInputWidget

from .countries import country_name
from .delivery import deliver, meeting, missing_whatsapp
from .family import FamilyOverview
from .models import (
    FAQ,
    Candidate,
    Choice,
    Contact,
    Content,
    Credential,
    Enrollment,
    History,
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
from .templatetags.appointment import whatsapp

localize_models(Program._meta.app_config)


def link(obj):
    return format_html(
        '<a style="text-decoration:underline" href="{}">{}</a>',
        reverse("admin:school_" + obj._meta.model_name + "_change", args=[obj.pk]),
        obj,
    )


def dashboard(request, context):
    cards, plots = [], []
    for model, title, icon in [
        (Registration, "Demandes", "assignment"),
        (Student, "Élèves", "school"),
        (Trial, "Cours d’essai", "calendar_month"),
    ]:
        title = localize(title)
        name = model._meta.model_name
        if not request.user.has_perm(f"school.view_{name}"):
            continue
        url = reverse(f"admin:school_{name}_changelist")
        if model in (Registration, Trial):
            counts = dict(
                model.objects.values_list("status").annotate(n=Count("id")).order_by()
            )
            total = sum(counts.values())
            plots.append(
                (
                    title,
                    [
                        (
                            localize("Programmée" if key == "pending" else label),
                            counts.get(key, 0),
                            max(1, total),
                            f"{url}?status__exact={key}",
                        )
                        for key, label in model.STATES.items()
                    ],
                )
            )
        else:
            total = model.objects.count()
        if model is Trial:
            title = localize("Essais programmés")
            total = counts.get("scheduled", 0) + counts.get("pending", 0)
        cards.append((title, total, icon, url))
    context.update(title=localize("Tableau de bord"), cards=cards, plots=plots)
    return context


class ModelAdmin(UnfoldModelAdmin):
    actions = None


class Existing(ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class RequestChild(Existing):
    def has_delete_permission(self, request, obj=None):
        # A dependent row can only be removed with its owning request.
        match = request.resolver_match
        if not match or not obj:
            return False
        owners = {"registration": "request_id"}
        if self.model is Notification:
            owners.update(candidate="candidate_id", contact="contact_id")
        for model, field in owners.items():
            if match.url_name == f"school_{model}_delete":
                owner = getattr(obj, field)
                return bool(
                    owner
                    and str(owner) == match.kwargs.get("object_id")
                    and request.user.has_perm(f"school.delete_{model}")
                    and request.user.has_perm(
                        f"school.delete_{self.model._meta.model_name}"
                    )
                )
        return False


class RequestRemoval:
    """Link to Django's permission-checked confirmation for a single request."""

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        owner = self.model if self.model in (Candidate, Contact) else Registration
        target = self.admin_site.get_model_admin(owner)
        if not target.has_delete_permission(request) or not target.has_view_permission(
            request
        ):
            return columns
        if self.model is Student and not request.user.has_perm(
            "school.view_enrollment"
        ):
            return columns
        return (*columns, "remove_request")

    @admin.display(description=translated("Suppression"))
    def remove_request(self, obj):
        if isinstance(obj, Student):
            records = [entry.request for entry in obj.applications.all()]
        elif isinstance(obj, (Parent, Trial)):
            parent = obj.parent if isinstance(obj, Trial) else obj
            record = getattr(parent, "registration", None)
            records = [record] if record else []
        else:
            records = [obj]
        if not records:
            return "—"
        return format_html_join(
            " ",
            '<a class="remove-request" href="{}">{}</a>',
            (
                (
                    reverse(
                        f"admin:school_{record._meta.model_name}_delete",
                        args=[record.pk],
                    ),
                    (
                        localize("Supprimer l’inscription")
                        if self.model in (Student, Parent, Trial)
                        else localize("Supprimer")
                    )
                    + (f" #{record.pk}" if len(records) > 1 else ""),
                )
                for record in records
            ),
        )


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


class ConfigForm(forms.ModelForm):
    class Meta:
        model = Settings
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if data.get("notify_whatsapp") and not (
            data.get("alert_phone") or data.get("whatsapp")
        ):
            self.add_error(
                "alert_phone",
                bilingual(
                    "Indiquez un numéro au format international.",
                    "أدخل رقم استقبال الإشعارات بالصيغة الدولية.",
                ),
            )
        return data


@admin.register(Settings)
class Config(Existing):
    form = ConfigForm
    readonly_fields = ("whatsapp_status",)

    @admin.display(description=translated("Connexion WhatsApp"))
    def whatsapp_status(self, obj):
        missing = missing_whatsapp()
        if missing:
            return bilingual(
                "Variables manquantes dans Cloudflare : ",
                "إعدادات ناقصة في Cloudflare: ",
            ) + ", ".join(missing)
        return bilingual(
            "Variables présentes. Vérifiez la réception après la prochaine inscription.",
            "الإعدادات موجودة. تحقّقوا من وصول الإشعار عند التسجيل المقبل.",
        )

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
            translated("Alertes des inscriptions"),
            {
                "fields": ("notify_whatsapp", "alert_phone", "whatsapp_status"),
                "description": translated(
                    "Sans numéro privé, les alertes vont au WhatsApp public. Utilisez un destinataire distinct du numéro expéditeur Meta."
                ),
            },
        ),
        (
            translated("Réseaux sociaux"),
            {"fields": ("instagram", "tiktok", "facebook", "youtube")},
        ),
    )


def family_location(parent):
    return render_to_string("admin/local_clock.html", {"parent": parent})


@admin.register(Parent)
class Parents(RequestRemoval, FamilyOverview, Existing):
    change_form_template = "admin/parent_detail.html"

    def has_change_permission(self, request, obj=None):
        return False

    list_display = ("name", "email", "whatsapp", "residence")

    @admin.display(description=translated("Pays"), ordering="country")
    def residence(self, obj):
        return family_location(obj)

    search_fields = ("name", "email", "whatsapp")

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("registration")
            .prefetch_related("registration__pupils__student")
        )


class Choices(StackedInline):
    model = Choice
    extra = 0


@admin.register(Enrollment)
class Profiles(RequestChild):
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
    list_display = ("student", "request", "language")
    search_fields = ("student__name", "request__parent__name")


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
class Requests(RequestRemoval, FamilyOverview, ModelAdmin):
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
class Students(RequestRemoval, FamilyOverview, Existing):
    change_form_template = "admin/student_detail.html"

    def has_change_permission(self, request, obj=None):
        return False

    list_display = ("name", "age_years", "families", "eligibility")
    search_fields = ("name", "applications__request__parent__name")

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

    @admin.display(description=translated("families"))
    def families(self, obj):
        return format_html_join(
            ", ",
            "{} ({})",
            (
                (e.request.parent, family_location(e.request.parent))
                for e in obj.applications.all()
            ),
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
            return queryset.filter(status__in=("pending", "scheduled"))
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


@admin.register(Trial)
class Trials(RequestRemoval, Existing):
    def formfield_for_choice_field(self, db_field, request, **kwargs):
        field = super().formfield_for_choice_field(db_field, request, **kwargs)
        if db_field.name == "status":
            field.choices = [
                (key, localize("Programmée") if key == "pending" else label)
                for key, label in field.choices
            ]
        return field

    def get_urls(self):
        return [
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
            context = {
                **self.admin_site.each_context(request),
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
        return super().change_view(request, object_id, form_url, extra_context)

    list_before_template = "admin/trial_tabs.html"
    list_display = (
        "child_name",
        "child_age",
        "country",
        "subjects",
        "communication",
        "lesson_date",
        "lesson_time",
    )
    list_filter = (TrialStatus, "teacher", "start")
    ordering = ("start", "pk")

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("student", "parent", "parent__registration")
            .prefetch_related("parent__registration__pupils__choices__level__program")
        )

    @admin.display(description=translated("student"), ordering="student__name")
    def child_name(self, obj):
        return obj.student.name.upper()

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
            else None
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
        return format_html("{}{}", language, self.parent_phone(obj))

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
        return None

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

    def has_change_permission(self, request, obj=None):
        return (not obj or obj.status != "completed") and super().has_change_permission(
            request, obj
        )


@admin.register(Notification)
class Notifications(RequestChild):
    list_display = ("created", "channel", "state", "source", "read")
    list_editable = ("read",)
    list_filter = ("read", "channel", "state")
    readonly_fields = ("created", "channel", "state", "source")
    fields = readonly_fields + ("read",)

    @admin.display(description=translated("source"))
    def source(self, obj):
        return link(obj.request or obj.trial or obj.contact or obj.candidate)


@admin.register(Contact)
class Contacts(RequestRemoval, ModelAdmin):
    list_display = ("name", "kind", "email", "language", "created")
    readonly_fields = ("name", "kind", "email", "language", "message", "created")
    fields = readonly_fields
    ordering = ("-created",)
    list_filter = ("kind",)

    def has_add_permission(self, request):
        return False


@admin.register(Candidate)
class Candidates(RequestRemoval, ModelAdmin):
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
        obj = get_object_or_404(Candidate, pk=pk)
        if not self.has_view_permission(request, obj):
            raise PermissionDenied
        response = HttpResponse(bytes(obj.cv), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="CV-{pk}.pdf"'
        response["Cache-Control"] = "private, no-store"
        return response
