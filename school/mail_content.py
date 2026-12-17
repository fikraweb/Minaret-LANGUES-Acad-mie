from zoneinfo import ZoneInfo

from django.template.loader import render_to_string

ADMIN_EMAIL = "administration@minaretclass.com"
SITE = "https://www.minaretclass.com"
RECEIPT = (
    "السلام عليكم ورحمة الله وبركاته،",
    "ولي الأمر الكريم،",
    "نشكر لكم اهتمامكم بأكاديمية Minaret Langues Academy وثقتكم بنا.",
    "يسرّنا إخباركم بأنه تم استلام طلب التسجيل الخاص بطفلكم بنجاح.",
    "سيعمل فريق الأكاديمية على مراجعة طلبكم، وسيتم التواصل معكم في أقرب وقت ممكن لإطلاعكم على الخطوات المقبلة واستكمال إجراءات التسجيل.",
    "نسعد باهتمامكم بالانضمام إلى أسرتنا التعليمية، ونتطلع إلى مرافقة طفلكم في رحلته التعليمية، وتقديم تجربة تعليمية هادفة ومثمرة له.",
    "شاكرين لكم ثقتكم، ونسأل الله التوفيق والسداد.",
    "مع خالص التقدير والاحترام،",
    "فريق Minaret Langues Academy",
)
CANDIDATE_RECEIPT = (
    "السلام عليكم ورحمة الله وبركاته،",
    "تحية طيبة،",
    "نشكر لكم اهتمامكم بالانضمام إلى فريق Minaret Langues Academy، ونقدّر رغبتكم في المساهمة معنا في رسالتنا التعليمية.",
    "نؤكد لكم أنه تم استلام طلب ترشيحكم بنجاح.",
    "سيقوم فريق الأكاديمية بمراجعة المعلومات والوثائق المرسلة، وسيتم التواصل معكم في حال توافق مؤهلاتكم وخبراتكم مع متطلبات المنصب، لإطلاعكم على المراحل المقبلة من عملية الانتقاء.",
    "نشكركم على ثقتكم واهتمامكم، ونتمنى لكم كامل التوفيق والنجاح.",
    "مع خالص التقدير والاحترام،",
    "فريق Minaret Langues Academy",
)
LESSON = {
    "ar": (
        "الحصص التجريبية",
        "تأكيد موعد الحصة التجريبية",
        "تم تأكيد موعد الحصة. للانضمام عبر Google Meet، اضغطوا على الزر أدناه عند حلول الموعد.",
        "موعد الحصة",
        "الانضمام إلى الحصة",
    ),
    "fr": (
        "Cours d’essai",
        "Votre cours d’essai est confirmé",
        "Le cours aura lieu sur Google Meet. À l’heure prévue, cliquez sur le bouton ci-dessous.",
        "Date et heure",
        "Rejoindre le cours",
    ),
    "en": (
        "Trial lessons",
        "Your trial lesson is confirmed",
        "Your lesson will take place on Google Meet. Use the button below at the scheduled time.",
        "Date and time",
        "Join the lesson",
    ),
}


def message(channel, request=None, trial=None, candidate=None, contact=None):
    lang = "fr"
    time = zone = ""
    if channel == "Receipt":
        from .feedback import receipt

        return letter(*receipt(contact), contact.language)
    if channel == "Feedback":
        section = "Réclamations et remarques"
        title = f"{contact.get_kind_display()} · Réf. {contact.pk}"
        intro = f"{contact.name} · {contact.email}"
        label, detail = "Message", contact.message
        action = "Consulter le message"
        url = f"{SITE}/admin/school/contact/{contact.pk}/change/"
    elif channel == "Recruitment":
        section, title = "Recrutement", "Nouvelle candidature"
        intro = f"{candidate.name} · {candidate.email}"
        label, detail = candidate.subject, candidate.experience
        action = "Consulter la candidature"
        url = f"{SITE}/admin/school/candidate/{candidate.pk}/change/"
    elif channel == "Administration":
        section, title = "Admissions", "Nouvelle demande d’inscription"
        intro = f"{request.parent.name} · {request.parent.email}"
        label = "À faire"
        detail = "Consultez les disponibilités et contactez la famille avant de fixer le rendez-vous."
        action = "Voir la demande"
        url = f"{SITE}/admin/school/registration/{request.pk}/change/"
    elif channel in ("Parent", "Candidate"):
        is_candidate = channel == "Candidate"
        title = (
            "تأكيد استلام طلب الترشيح" if is_candidate else "تأكيد استلام طلب التسجيل"
        )
        paragraphs = CANDIDATE_RECEIPT if is_candidate else RECEIPT
        html = render_to_string(
            "mail/message.html",
            {
                "lang": "ar",
                "dir": "rtl",
                "align": "right",
                "section": "التوظيف" if is_candidate else "إدارة الأكاديمية",
                "title": title,
                "intro": paragraphs[3],
                "paragraphs": paragraphs,
            },
        )
        return title + " | Minaret Langues Academy", "\n\n".join(paragraphs), html
    else:
        teacher = channel == "Meet enseignant"
        lang = "fr" if teacher else trial.parent.language
        section, title, intro, label, action = LESSON[lang]
        zone = "UTC" if teacher else trial.parent.timezone
        tz = ZoneInfo(zone)
        start, end = trial.start.astimezone(tz), trial.end.astimezone(tz)
        offset = start.strftime("%z")
        zone = f"UTC{offset[:3]}:{offset[3:]}"
        detail = start.strftime("%d/%m/%Y")
        time = f"{start:%H:%M} – {end:%H:%M}"
        if end.date() != start.date():
            time += f" ({end:%d/%m/%Y})"
        url = trial.meet
        if channel in ("Planning", "Replanning"):
            name = trial.student.name
            first, revised, intro, label = {
                "ar": (
                    "برمجة الحصة التجريبية",
                    "تغيير موعد الحصة التجريبية",
                    f"السلام عليكم ورحمة الله وبركاته، ولي الأمر الكريم، نحيطكم علمًا بأن موعد الحصة التجريبية لـ {name} هو المبيّن أدناه.",
                    "الموعد بتوقيتكم المحلي",
                ),
                "fr": (
                    "Cours d’essai programmé",
                    "Nouvel horaire du cours d’essai",
                    f"Bonjour, voici le rendez-vous pour le cours d’essai de {name}.",
                    "Votre horaire local",
                ),
                "en": (
                    "Trial lesson scheduled",
                    "Trial lesson rescheduled",
                    f"Hello, here are the appointment details for {name}’s trial lesson.",
                    "Your local date and time",
                ),
            }[lang]
            title = revised if channel == "Replanning" else first
            zone = trial.parent.gmt_offset(trial.start)
            action = url = ""
    context = dict(
        lang=lang,
        dir="rtl" if lang == "ar" else "ltr",
        align="right" if lang == "ar" else "left",
        section=section,
        title=title,
        intro=intro,
        label=label,
        detail=detail,
        time=time,
        zone=zone,
        action=action,
        url=url,
    )
    plain = "\n\n".join(
        [
            title,
            intro,
            label,
            f"{detail} {time} {zone}".strip(),
            action,
            url,
            "Minaret LANGUES · administration@minaretclass.com",
        ]
    )
    return title, plain, render_to_string("mail/message.html", context)


def letter(subject, body, language):
    rtl = language == "ar"
    section = "إدارة الأكاديمية" if rtl else "Administration"
    html = render_to_string(
        "mail/message.html",
        {
            "lang": language,
            "dir": "rtl" if rtl else "ltr",
            "align": "right" if rtl else "left",
            "intro": body[:100],
            "section": section,
            "title": subject,
            "body": body,
        },
    )
    return subject, f"{body}\n\nMinaret Langues Academy · {ADMIN_EMAIL}\n{SITE}", html
