import json
import time
from datetime import timedelta
from urllib.parse import urlsplit

from django.db import IntegrityError
from django.db.models import F
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from .countries import residence_options
from .delivery import notify
from .models import (
    FAQ,
    LANG,
    Content,
    Level,
    Program,
    RateWindow,
    Settings,
    Teacher,
    ValidationError,
)
from .registration import COMMUNICATION_LANGUAGES, submit


def limited(request):
    now = timezone.now()
    ip = request.META.get("REMOTE_ADDR", "")
    key = salted_hmac(
        "public-forms", ip + ":" + str(int(time.time()) // 600)
    ).hexdigest()
    RateWindow.objects.filter(expires__lt=now).delete()
    RateWindow.objects.get_or_create(
        bucket=key, defaults={"expires": now + timedelta(minutes=11)}
    )
    return not RateWindow.objects.filter(pk=key, count__lt=15).update(
        count=F("count") + 1
    )


@never_cache
@require_POST
def register(request, lang):
    if lang not in LANG:
        raise Http404
    if limited(request):
        return JsonResponse({"error": "limit"}, status=429)
    try:
        data = json.loads(request.body)
        r = submit(data, lang)
    except (
        ValidationError,
        ValueError,
        AttributeError,
        KeyError,
        TypeError,
        IntegrityError,
        Level.DoesNotExist,
        OverflowError,
        RecursionError,
    ):
        return JsonResponse({"error": "error"}, status=400)
    notify(r)
    return JsonResponse({"reference": str(r.reference)}, status=201)


def index(request):
    return redirect("/" + Settings.objects.get(pk=1).default_language + "/")


@require_safe
def site(request, lang, page="", pk=None):
    if lang not in LANG:
        raise Http404
    config = Settings.objects.get(pk=1)
    t = {x.key: getattr(x, lang) for x in Content.objects.all()}
    nav = [
        (k + "/" if k != "home" else "", t[k])
        for k in ("home", "about", "programs", "team", "faq", "contact")
    ]
    if pk:
        page = f"programs/{pk}/"
    elif page not in dict(nav) and page not in ("register/", "privacy/"):
        raise Http404

    def translated(model):
        for item in model.objects.filter(active=True).order_by("pk"):
            item.label = getattr(item, lang)
            item.description = getattr(item, "description_" + lang)
            if model == Teacher:
                item.qualifications = [
                    getattr(row, lang) for row in item.credentials.all()
                ]
                item.specialisms = [
                    getattr(row, lang) for row in item.specialties.filter(active=True)
                ]
            yield item

    programs = list(translated(Program))
    for p in programs:
        p.options = [
            dict(id=l.pk, name=getattr(l, lang))
            for l in p.levels.filter(active=True).order_by("pk")
        ]
    course = next((p for p in programs if p.pk == pk), None)
    if pk and not course:
        raise Http404
    title = course.label if course else t[page.strip("/") or "home"]
    if page == "programs/":
        title = t["programTitle"]
    if course:
        course.lines = [
            (line.startswith("- "), line.removeprefix("- "))
            for line in course.description.splitlines()
            if line.strip()
        ]
    contacts = []
    if config.whatsapp:
        contacts.append(
            (
                "whatsapp",
                "WhatsApp",
                "https://wa.me/" + config.whatsapp[1:],
                config.whatsapp,
            )
        )
    for label in ("Instagram", "TikTok", "Facebook", "YouTube"):
        key = label.lower()
        url = getattr(config, key)
        if url:
            handle = urlsplit(url).path.strip("/")
            if key == "instagram" and handle:
                handle = "@" + handle
            contacts.append((key, label, url, handle))
    if config.email:
        contacts.append(("mail", config.email, "mailto:" + config.email, ""))
    data = {
        "lang": lang,
        "text": t,
        "communication": {
            key: {"ar": ar, "fr": fr, "en": key}[lang]
            for key, (ar, fr) in COMMUNICATION_LANGUAGES.items()
        },
        "countries": residence_options(lang) if page == "register/" else {},
        "programs": [
            dict(id=p.pk, name=p.label, age=p.minimum_age, levels=p.options)
            for p in programs
            if p.options
        ],
    }
    language = LANG[lang]
    languages = LANG
    hero = config.hero.url if config.hero else "/static/academy-hero.webp"
    headline_prefix, _, headline_gold = (
        t["accent"].rpartition(" ") if lang == "ar" else ("", "", t["accent"])
    )
    logo = config.logo.url if config.logo else "/static/logo.jpg"
    goals, benefits, steps = [t[k].split("؛") for k in ("goals", "benefits", "steps")]
    teachers = translated(Teacher)
    faq_groups = {}
    if page in ("", "faq/"):
        questions = sorted(
            translated(FAQ), key=lambda q: (q.topic or 10, q.position or 9999, q.pk)
        )
        for number, q in enumerate(questions, 1):
            q.number = number
            q.blocks = []
            for block in q.description.replace("\r", "").split("\n\n"):
                lines = block.strip().splitlines()
                if lines and all(line.startswith("* ") for line in lines):
                    q.blocks.append({"bullets": [line[2:] for line in lines]})
                elif lines:
                    q.blocks.append({"text": block.strip()})
            key = q.topic or 10
            group = faq_groups.setdefault(
                key, {"title": t.get(f"faqTopic{key}", t["faqOther"]), "questions": []}
            )
            group["questions"].append(q)
    return render(request, "site.html", locals())
