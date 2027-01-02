import re
import uuid
from datetime import date

from django.db import transaction

from .countries import COUNTRIES, RESIDENCE_CODES
from .models import (
    Choice,
    Enrollment,
    Level,
    Notification,
    Parent,
    Registration,
    Student,
    Trial,
    normalize,
)


COMMUNICATION_LANGUAGES = {
    "Arabic": ("العربية", "Arabe"),
    "Moroccan Darija": ("الدارجة المغربية", "Darija marocaine"),
    "French": ("الفرنسية", "Français"),
    "English": ("الإنجليزية", "Anglais"),
    "Spanish": ("الإسبانية", "Espagnol"),
    "German": ("الألمانية", "Allemand"),
    "Dutch": ("الهولندية", "Néerlandais"),
    "Italian": ("الإيطالية", "Italien"),
    "Portuguese": ("البرتغالية", "Portugais"),
    "Turkish": ("التركية", "Turc"),
}


def field(data, key, limit=150, optional=False):
    value = data.get(key, "")
    if (
        not isinstance(value, str)
        or "\0" in value
        or len(value) > limit
        or (not optional and not value.strip())
    ):
        raise ValueError(key)
    value.encode("utf-8")
    return value.strip()


def group(data, key, maximum):
    items = data[key]
    if not isinstance(items, list) or not 1 <= len(items) <= maximum:
        raise ValueError(key)
    return items


@transaction.atomic
def submit(data, lang):
    token = uuid.UUID(field(data, "token"))
    if data["consent"] is not True:
        raise ValueError()
    # Never disclose data from an existing submission.
    if Registration.objects.filter(token=token).exists():
        raise ValueError()
    p = Parent(
        **{
            key: field(data, key)
            for key in ["name", "email", "whatsapp", "country", "timezone"]
        },
        language=lang,
    )
    if (
        p.country not in RESIDENCE_CODES
        or p.timezone not in COUNTRIES[p.country]["zones"]
    ):
        raise ValueError()
    # The public API accepts only the single canonical ASCII E.164 field.
    if re.fullmatch(r"\+[1-9][0-9]{6,14}", p.whatsapp) is None:
        raise ValueError("whatsapp")
    p.full_clean()
    p.save()
    days = group(data, "days", 7)
    if any(type(i) != int or not 0 <= i <= 6 for i in days) or len(set(days)) != len(
        days
    ):
        raise ValueError()
    hours = group(data, "hours", 24)
    if any(type(i) != int or not 0 <= i < 24 for i in hours) or len(set(hours)) != len(
        hours
    ):
        raise ValueError()
    r = Registration.objects.create(
        parent=p,
        token=token,
        days=", ".join("Lun Mar Mer Jeu Ven Sam Dim".split()[i] for i in sorted(days)),
        hours=", ".join(f"{h:02}:00" for h in sorted(hours)),
        schedule_notes=field(data, "notes", 1500, True),
    )
    submitted_pupils = set()
    for child in group(data, "children", 12):
        s = Student(
            name=field(child, "name"), birth=date.fromisoformat(field(child, "birth"))
        )
        pupil_key = (normalize(s.name), s.birth)
        if not 0 <= s.age <= 115 or pupil_key in submitted_pupils:
            raise ValueError()
        submitted_pupils.add(pupil_key)
        # Public contact details are claims, not authentication. Never lookup,
        # attach to, or add an alias for an existing child in a public request.
        # The separate provisional record is reviewed by an authorized operator.
        s.save()
        language = field(child, "language", 80)
        if language not in COMMUNICATION_LANGUAGES:
            raise ValueError()
        e = Enrollment.objects.create(
            student=s,
            request=r,
            language=language,
            gender=field(child, "gender", 20, True),
            information=field(child, "information", 1500, True),
        )
        seen = set()
        for choice in group(child, "courses", 50):
            if (
                type(choice["level"]) not in (str, int)
                or not str(choice["level"]).isdigit()
                or len(str(choice["level"])) > 18
            ):
                raise ValueError()
            level = Level.objects.select_related("program").get(
                pk=int(choice["level"]), active=True, program__active=True
            )
            if level.program_id in seen or s.age < level.program.minimum_age:
                raise ValueError()
            seen.add(level.program_id)
            Choice.objects.create(
                enrollment=e,
                level=level,
                experience=field(choice, "experience", 1500, True),
                goals=field(choice, "goals", 1500, True),
            )
        Trial.objects.get_or_create(student=s, defaults={"parent": p})
    Notification.objects.create(request=r)
    return r
