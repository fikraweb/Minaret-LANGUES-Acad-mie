import json
import time
from datetime import timedelta
from urllib.parse import urlsplit

from django.db import IntegrityError
from django.db.models import F, Prefetch
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_http_methods,
    require_POST,
    require_safe,
)

from .careers import COPY, CandidateForm
from .countries import residence_options
from .delivery import deliver, notify
from .family_guide import GUIDE, SUBJECTS
from .feedback import COPY as FEEDBACK
from .feedback import FeedbackForm
from .models import (
    FAQ,
    LANG,
    Candidate,
    Contact,
    Content,
    Level,
    Program,
    RateWindow,
    Settings,
    Teacher,
    ValidationError,
)
from .registration import COMMUNICATION_LANGUAGES, submit
from .seo import PAGES, metadata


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
    return render_site(request, lang, page, pk)


def render_site(
    request, lang, page="", pk=None, application=None, received=False, throttled=False
):
    if lang not in LANG:
        raise Http404
    config = Settings.objects.get(pk=1)
    t = dict(Content.objects.values_list("key", lang))
    career = COPY[lang]
    t["careers"] = career[0]
    feedback_copy = FEEDBACK[lang]
    t["feedback"] = feedback_copy["title"]
    guide = GUIDE[lang]
    t["family-guide"] = guide["title"]
    nav = [
        (k + "/" if k != "home" else "", t[k])
        for k in ("home", "about", "faq", "programs", "team", "contact")
    ]
    nav[-1:-1] = [
        (
            "careers/",
            {"ar": "طلب الترشيح", "fr": "Postuler", "en": "Apply to teach"}[lang],
        ),
        ("feedback/", {"ar": "ملاحظاتكم", "fr": "Vos avis", "en": "Feedback"}[lang]),
    ]
    if pk is not None:
        page = f"programs/{pk}/"
    elif page not in PAGES:
        raise Http404

    def translated(model):
        rows = model.objects.filter(active=True).order_by("pk")
        if model == Teacher:
            rows = rows.prefetch_related(
                "credentials",
                Prefetch("specialties", queryset=Program.objects.filter(active=True)),
            )
        if model == Program and page == "register/":
            rows = rows.prefetch_related(Prefetch("levels", queryset=active_levels))
        for item in rows:
            item.label = getattr(item, lang)
            item.description = getattr(item, "description_" + lang)
            if model == Teacher:
                item.qualifications = [
                    getattr(row, lang) for row in item.credentials.all()
                ]
                item.specialisms = [
                    getattr(row, lang) for row in item.specialties.all()
                ]
            yield item

    active_levels = Level.objects.filter(active=True).order_by("pk")
    programs = list(translated(Program))
    for p in programs:
        p.search_title, p.tip, p.summary = SUBJECTS.get(p.ar.strip(), {}).get(
            lang, ("", "", "")
        )
        p.options = []
        if page == "register/" or p.pk == pk:
            levels = (
                p.levels.all()
                if page == "register/"
                else active_levels.filter(program=p)
            )
            p.options = [dict(id=l.pk, name=getattr(l, lang)) for l in levels]
    course = next((p for p in programs if p.pk == pk), None)
    if pk is not None and not course:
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
        "text": {
            key: t[key]
            for key in (
                "name",
                "email",
                "duration",
                "error",
                "limit",
                "home",
                "none",
                "trial",
                "rule",
                "levels",
                "privacy",
                "send",
            )
        },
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
    hero = config.hero.url if config.hero else static("academy-hero.webp")
    headline_prefix, _, headline_gold = (
        t["accent"].rpartition(" ") if lang == "ar" else ("", "", t["accent"])
    )
    logo = config.logo.url if config.logo else static("brand.webp")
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
    seo = metadata(
        lang,
        page,
        title,
        t,
        course,
        career,
        feedback_copy,
        logo,
        hero,
        config.default_language,
    )
    public_context = {**locals(), "seo": seo}
    return render(
        request, "site.html", public_context, status=429 if throttled else 200
    )


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def careers(request, lang):
    if lang not in LANG:
        raise Http404
    if request.method == "POST":
        throttled = limited(request)
        application = CandidateForm(request.POST, request.FILES)
        if not throttled and application.is_valid():
            data = application.cleaned_data
            candidate, created = Candidate.objects.get_or_create(
                token=data["token"],
                defaults={
                    **{key: data[key] for key in CandidateForm.Meta.fields},
                    "cv": data["resume"],
                },
            )
            if created:
                deliver("Recruitment", "careers@minaretclass.com", candidate=candidate)
                deliver("Candidate", candidate.email, candidate=candidate)
            request.session["candidate_received"] = True
            return redirect(request.path)
    else:
        throttled = False
        application = CandidateForm()
    for field, label in zip(application.visible_fields(), COPY[lang][1:7], strict=True):
        field.label = label
    return render_site(
        request,
        lang,
        "careers/",
        application=application,
        throttled=throttled,
        received=request.method == "GET"
        and request.session.pop("candidate_received", False),
    )


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def feedback(request, lang):
    if lang not in LANG:
        raise Http404
    throttled = request.method == "POST" and limited(request)
    form = FeedbackForm(lang, request.POST if request.method == "POST" else None)
    if not throttled and form.is_valid():
        contact, created = Contact.objects.get_or_create(
            token=form.cleaned_data["token"],
            defaults={
                **{key: form.cleaned_data[key] for key in FeedbackForm.Meta.fields},
                "language": lang,
            },
        )
        if created:
            deliver("Feedback", "reclamations@minaretclass.com", contact=contact)
            deliver("Receipt", contact.email, contact=contact)
        request.session[f"feedback_received_{lang}"] = True
        return redirect(request.path)
    return render_site(
        request,
        lang,
        "feedback/",
        application=form,
        throttled=throttled,
        received=request.method == "GET"
        and request.session.pop(f"feedback_received_{lang}", False),
    )
