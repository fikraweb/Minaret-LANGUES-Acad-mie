from django import template
from django.utils import timezone

register = template.Library()


@register.inclusion_tag("admin/whatsapp.html")
def whatsapp(parent, trial=None):
    draft = ""
    if (
        trial
        and trial.status in ("pending", "scheduled")
        and trial.start > timezone.now()
    ):
        start = parent.local_now(trial.start)
        end = parent.local_now(trial.end)
        name = trial.student.name.split()[0]
        intro = {
            "ar": f"السلام عليكم ورحمة الله وبركاته،\nنخبركم بموعد الحصة التجريبية لـ {name} بتوقيتكم المحلي",
            "fr": f"Bonjour, voici l’horaire du cours d’essai de {name} dans votre fuseau horaire",
            "en": f"Hello, here is the schedule for {name}’s trial lesson in your local time",
        }[parent.language]
        finish = end.strftime(
            "%H:%M" if end.date() == start.date() else "%d/%m/%Y %H:%M"
        )
        draft = f"{intro}\n{start:%d/%m/%Y · %H:%M} – {finish} ({parent.gmt_offset(trial.start)})\nMinaret Langues Academy"
    return {"parent": parent, "draft": draft}
