"""One structured record for the staff card and the in-memory PDF."""

import re
from base64 import b64encode
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import django_countries
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import get_language
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .admissions import can_decide
from .countries import COUNTRIES
from .family import allowed
from .models import LANG, Admission, LessonSlot, Level
from .office_language import bilingual as tr
from .office_language import label

ASSETS = settings.BASE_DIR / "assets"


@lru_cache(maxsize=320)
def inline(path, mime):
    return "data:" + mime + ";base64," + b64encode(path.read_bytes()).decode()


def country_flag(country):
    code = country.strip().upper()
    if code in COUNTRIES and re.fullmatch("[A-Z]{2}", code):
        path = (
            Path(django_countries.__file__).parent
            / "static/flags"
            / (code.lower() + ".gif")
        )
        if path.is_file():
            return inline(path, "image/gif")
    return ""


def stamp(value, zone):
    if not value:
        return ""
    try:
        local = value.astimezone(ZoneInfo(zone))
    except (ValueError, ZoneInfoNotFoundError, TypeError):
        local = value.astimezone(ZoneInfo("UTC"))
    offset = local.strftime("%z")
    return local.strftime("%d/%m/%Y · %H:%M") + (
        f" UTC{offset[:3]}:{offset[3:]}" if offset != "+0000" else " UTC"
    )


def sections(entry, trial=None, admission=None, printing=False):
    reg, child = entry.request, entry.student
    parent = reg.parent
    zone = parent.timezone
    groups = []
    ar = get_language() == "ar"
    days = (
        "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد"
        if ar
        else "Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche"
    ).split()
    names = dict(zip(["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"], days))

    def group(fr, arabic):
        groups.append({"title": tr(fr, arabic), "items": []})

    def field(icon, fr, arabic, value, kind="", optional=False):
        if optional and not value:
            return
        groups[-1]["items"].append(
            {
                "icon": inline(ASSETS / "icons" / (icon + ".svg"), "image/svg+xml"),
                "label": tr(fr, arabic),
                "value": str(value) if value or value == 0 else "—",
                "kind": kind + (" long" if not kind and len(str(value)) > 44 else ""),
                "ltr": kind in ("mail", "phone", "time"),
                "flag": country_flag(parent.country) if kind == "country" else "",
            }
        )

    group("Identité de l’élève", "هوية التلميذ")
    field("graduation-cap", "Nom complet", "الاسم الكامل", child.name)
    field(
        "calendar-days",
        "Naissance",
        "تاريخ الميلاد",
        child.birth.strftime("%d/%m/%Y"),
        "time",
    )
    field("star", "Âge", "العمر", f"{child.age} " + tr("ans", "سنة"))
    field(
        "languages",
        "Langue de communication",
        "لغة التواصل",
        LANG.get(entry.language, entry.language),
    )
    field("users", "Genre", "الجنس", entry.gender, optional=True)
    field(
        "message-circle",
        "Précisions",
        "معلومات إضافية",
        entry.information,
        optional=True,
    )
    field(
        "book-open-text",
        "Notes sur l’élève",
        "ملاحظات التلميذ",
        child.notes,
        optional=True,
    )

    group("Responsable légal", "ولي الأمر")
    field("users", "Nom du responsable", "اسم ولي الأمر", parent.name)
    field("earth", "Pays de résidence", "بلد الإقامة", parent.place, "country")
    field(
        "languages", "Langue préférée", "اللغة المفضلة", parent.get_language_display()
    )
    field("clock", "Fuseau horaire", "المنطقة الزمنية", zone, "time")
    group("Coordonnées", "معلومات التواصل")
    field("mail", "E-mail", "البريد الإلكتروني", parent.email, "mail")
    field("whatsapp", "WhatsApp", "واتساب", parent.whatsapp, "phone")

    group("Inscription et disponibilités", "التسجيل والأوقات المتاحة")
    field(
        "calendar-days",
        "Inscription",
        "تاريخ التسجيل",
        stamp(reg.created, zone),
        "time",
    )
    field(
        "shield-check",
        "Consentement",
        "تاريخ الموافقة",
        stamp(reg.consent_at, zone),
        "time",
    )
    field(
        "calendar-days",
        "Jours souhaités",
        "الأيام المفضلة",
        " · ".join(names.get(d.strip(), d.strip()) for d in reg.days.split(",")),
    )
    field("clock", "Heures souhaitées", "الساعات المفضلة", reg.hours, "time")
    field(
        "message-circle",
        "Précisions horaires",
        "ملاحظات التوقيت",
        reg.schedule_notes,
        optional=True,
    )
    field(
        "book-open-text",
        "Notes d’inscription",
        "ملاحظات التسجيل",
        reg.notes,
        optional=True,
    )
    choices = list(entry.choices.all())
    if not choices:
        group("Programme et niveau", "المادة والمستوى")
        groups[-1]["programme"] = True
        field("book-open", "Programme", "المادة", tr("À définir", "لم يحدد بعد"))
    for choice in choices:
        group("Programme et niveau", "المادة والمستوى")
        groups[-1]["programme"] = True
        field("book-open", "Programme", "المادة", choice.level.program)
        field(
            "graduation-cap",
            "Niveau",
            "المستوى",
            choice.level.ar if ar else choice.level.fr,
        )
        field("star", "Expérience", "الخبرة", choice.experience, optional=True)
        field("check", "Objectifs", "الأهداف", choice.goals, optional=True)

    if admission:
        group("Admission", "القبول")
        field(
            "calendar-days",
            "Admis le",
            "تاريخ القبول",
            stamp(admission.decided_at, zone),
            "time",
        )
        field(
            "shield-check",
            "Statut",
            "الحالة",
            tr("Archivé", "مؤرشف") if admission.archived_at else tr("Actif", "نشط"),
        )
        field("users", "Décision par", "صاحب القرار", admission.decided_by)
        field("book-open-text", "Motif", "سبب القرار", admission.reason, optional=True)
        if printing:
            field(
                "message-circle",
                "Notes de suivi",
                "ملاحظات المتابعة",
                admission.notes,
                optional=True,
            )
        slots = list(admission.slots.all())
        if not slots:
            group("Cours confirmés", "الحصص المؤكدة")
            field("clock", "Horaire", "التوقيت", tr("À définir", "لم يحدد بعد"))
        for slot in slots:
            group("Cours confirmé", "حصة مؤكدة")
            field("book-open", "Matière", "المادة", slot.program)
            field("users", "Enseignant", "الأستاذ", slot.teacher)
            field("calendar-days", "Jour", "اليوم", days[slot.day])
            field(
                "clock",
                "Heure locale",
                "التوقيت المحلي",
                slot.start.strftime("%H:%M") + " · " + slot.timezone,
                "time",
            )

    if trial:
        group("Cours d’essai", "الحصة التجريبية")
        tz = trial.booking_timezone or zone
        field(
            "check",
            "Statut",
            "الحالة",
            tr("Programmé", "مبرمجة")
            if trial.booked_at and trial.status in ("none", "pending")
            else label(trial.get_status_display()),
        )
        field("users", "Enseignant", "الأستاذ", trial.teacher, optional=True)
        field("calendar-days", "Début", "البداية", stamp(trial.start, tz), "time", True)
        field("clock", "Fin", "النهاية", stamp(trial.end, tz), "time", True)
        field(
            "globe",
            "Fuseau de réservation",
            "توقيت الحجز",
            trial.booking_timezone,
            "time",
            True,
        )
        field(
            "calendar-days",
            "Programmé le",
            "تاريخ البرمجة",
            stamp(trial.booked_at, zone),
            "time",
            True,
        )
        if admission:
            # Latest history entry repeats the current appointment. Keep its timestamp.
            events = sorted(trial.history.all(), key=lambda h: h.pk, reverse=True)
            current = (
                "booked"
                if trial.booked_at and trial.status in ("none", "pending")
                else trial.status
            )
            if events and (
                events[0].status,
                events[0].start,
                events[0].end,
                events[0].teacher_id,
            ) == (current, trial.start, trial.end, trial.teacher_id):
                last = events.pop(0)
                if not trial.booked_at:
                    field(
                        "calendar-days",
                        "Mise à jour",
                        "آخر تحديث",
                        stamp(last.created, zone),
                        "time",
                    )
            for event in events:
                group("Historique de l’essai", "سجل الحصة التجريبية")
                field(
                    "check",
                    "État enregistré",
                    "الحالة المسجلة",
                    label(event.get_status_display()),
                )
                field(
                    "calendar-days",
                    "Enregistré le",
                    "تاريخ التحديث",
                    stamp(event.created, zone),
                    "time",
                )
                field(
                    "clock",
                    "Début prévu",
                    "البداية المقررة",
                    stamp(event.start, zone),
                    "time",
                    True,
                )
                field(
                    "clock",
                    "Fin prévue",
                    "النهاية المقررة",
                    stamp(event.end, zone),
                    "time",
                    True,
                )
                field("users", "Enseignant", "الأستاذ", event.teacher, optional=True)
    return groups


def can_export(request):
    return (
        request.user.is_active
        and request.user.is_staff
        and can_decide(request)
        and allowed(request, LessonSlot)
        and allowed(request, Level)
        and request.user.has_perm("school.change_admission")
    )


@never_cache
@require_POST
def export(request):
    if not can_export(request):
        raise PermissionDenied
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher

    rows = (
        Admission.objects.filter(accepted=True, archived_at__isnull=True)
        .select_related(
            "trial__teacher",
            "enrollment__student",
            "enrollment__request__parent",
            "decided_by",
        )
        .prefetch_related(
            "slots__teacher",
            "slots__program",
            "enrollment__choices__level__program",
            "trial__history__teacher",
        )
        .order_by("enrollment__student__name", "pk")
    )
    records = []
    for a in rows.iterator(chunk_size=100):
        e = a.enrollment
        if (
            a.trial.student_id != e.student_id
            or a.trial.parent_id != e.request.parent_id
            or e.identity_status != "verified"
        ):
            raise PermissionDenied
        records.append(sections(e, a.trial, a, printing=True))
    html = render_to_string(
        "admin/official_pdf.html",
        {
            "records": records,
            "printing": True,
            "issued": timezone.now().strftime("%d/%m/%Y · %H:%M UTC"),
            "logo": inline(ASSETS / "brand.webp", "image/webp"),
            "latin": inline(ASSETS / "dm-sans-latin-wght-normal.woff2", "font/woff2"),
            "arabic": inline(
                ASSETS / "noto-sans-arabic-arabic-wght-normal.woff2", "font/woff2"
            ),
        },
    )
    pdf = HTML(
        string=html,
        url_fetcher=URLFetcher(allowed_protocols=["data"], allow_redirects=False),
    ).write_pdf()
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="Minaret-eleves.pdf"'
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, noarchive"
    return response
