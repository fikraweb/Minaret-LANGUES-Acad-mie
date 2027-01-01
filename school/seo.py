import json
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from django.http import HttpResponse
from django.utils.text import Truncator
from django.views.decorators.http import require_safe

from .family_guide import GUIDE
from .models import LANG, Program, Settings

SITE = "https://www.minaretclass.com"
BRAND = "Minaret Langues Academy"
SEARCH_BRAND = "Minaret Class"
SITE_ALIASES = ["MinaretClass", BRAND, "minaretclass.com"]
XHTML = "http://www.w3.org/1999/xhtml"
ET.register_namespace("xhtml", XHTML)
PAGES = (
    "",
    "about/",
    "faq/",
    "programs/",
    "team/",
    "contact/",
    "register/",
    "privacy/",
    "careers/",
    "feedback/",
    "family-guide/",
)
HOME = {
    "ar": "تعليم العربية والقرآن والإنجليزية عن بُعد",
    "fr": "Cours d’arabe, de Coran et d’anglais en ligne",
    "en": "Online Arabic, Quran and English classes",
}
HOME_DESCRIPTION = {
    "ar": "Minaret Class أكاديمية لتعليم اللغات: دروس فردية في العربية والقرآن والإنجليزية والتربية الإسلامية للأطفال والكبار عن بُعد. حصة تجريبية مجانية لمدة 60 دقيقة.",
    "fr": "Minaret Class : cours particuliers d’arabe, de Coran, d’anglais et d’éducation islamique en ligne, pour enfants et adultes. Essai gratuit de 60 min.",
    "en": "Minaret Class offers live private Arabic, Quran, Islamic studies and English lessons online for children and adults. Book a free 60-minute trial.",
}
CONTACT = {
    "ar": "تواصلوا مع إدارة أكاديمية Minaret Langues Academy للاستفسار عن الدروس عن بُعد، ومواعيد الحصص التجريبية، وخطوات التسجيل.",
    "fr": "Contactez Minaret Langues Academy pour toute question sur les cours en ligne, les horaires des séances d’essai ou les inscriptions.",
    "en": "Contact Minaret Langues Academy about online courses, trial lesson times and how to register.",
}
TRIAL = {
    "ar": "احجزوا حصة تجريبية مجانية عبر Google Meet لمدة 60 دقيقة. اختاروا البرنامج والمواعيد المناسبة للأسرة بتوقيتكم المحلي.",
    "fr": "Demandez un cours d’essai gratuit de 60 minutes sur Google Meet. Choisissez le programme et indiquez vos disponibilités en heure locale.",
    "en": "Request a free 60-minute trial lesson on Google Meet. Choose a program and share your family’s availability in your local time zone.",
}


@require_safe
def robots(request):
    return HttpResponse(
        f"User-agent: *\nDisallow: /admin/\nSitemap: {SITE}/sitemap.xml\n",
        content_type="text/plain",
    )


@require_safe
def sitemap(request):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    ids = (
        Program.objects.filter(active=True).order_by("pk").values_list("pk", flat=True)
    )
    default_language = Settings.objects.values_list("default_language", flat=True).get(pk=1)
    for page in [*PAGES, *(f"programs/{pk}/" for pk in ids)]:
        urls = language_urls(page, default_language)
        for lang in LANG:
            entry = ET.SubElement(root, "url")
            ET.SubElement(entry, "loc").text = urls[lang]
            for code, href in urls.items():
                ET.SubElement(entry, f"{{{XHTML}}}link", {
                    "rel": "alternate", "hreflang": code, "href": href,
                })
    return HttpResponse(
        ET.tostring(root, encoding="utf-8", xml_declaration=True),
        content_type="application/xml",
    )


def language_urls(page, default_language):
    urls = {key: f"{SITE}/{key}/{page}" for key in LANG}
    urls["x-default"] = urls[default_language]
    return urls


def metadata(
    lang, page, title, t, course, career, feedback_copy, logo, hero, default_language
):
    urls = language_urls(page, default_language)
    canonical = urls[lang]
    image = urljoin(SITE, hero)
    if course:
        title = (
            course.search_title
            or {
                "ar": f"دروس {title} عن بُعد",
                "fr": f"Cours en ligne · {title}",
                "en": f"{title} online classes",
            }[lang]
        )
        description = course.summary or course.description.lstrip("- ")
        image = urljoin(SITE, course.display_image_url)
    else:
        description = {
            "": HOME_DESCRIPTION[lang],
            "about/": t["identity"],
            "faq/": t["faqIntro"],
            "programs/": t["programIntro"],
            "team/": t["staff"],
            "privacy/": t["policy"],
            "careers/": career[10],
            "feedback/": feedback_copy["intro"],
            "family-guide/": GUIDE[lang]["intro"],
            "contact/": CONTACT[lang],
            "register/": TRIAL[lang],
        }[page]
        if not page:
            title = f"{SEARCH_BRAND} | {HOME[lang]}"
        elif page == "contact/":
            title = {
                "ar": "تواصل مع إدارة الأكاديمية",
                "fr": "Contactez notre équipe",
                "en": "Contact our team",
            }[lang]
        elif page == "register/":
            title = t["trial"]
    description = Truncator(" ".join(description.split())).chars(160)
    org = {
        "@type": "EducationalOrganization",
        "@id": SITE + "/#academy",
        "name": BRAND,
        "alternateName": [SEARCH_BRAND, "MinaretClass"],
        "url": SITE + "/",
        "logo": urljoin(SITE, logo),
    }
    graph = [
        org,
        {
            "@type": "WebSite",
            "@id": SITE + "/#website",
            "url": SITE + "/",
            "name": SEARCH_BRAND,
            "alternateName": SITE_ALIASES,
            "inLanguage": list(LANG),
            "publisher": {"@id": org["@id"]},
        },
    ]
    entry = {
        "@type": "WebPage",
        "url": canonical,
        "name": title,
        "description": description,
        "inLanguage": lang,
        "isPartOf": {"@id": SITE + "/#website"},
    }
    if course:
        entry["mainEntity"] = {
            "@type": "Course",
            "name": course.label,
            "description": description,
            "image": image,
            "provider": {"@id": org["@id"]},
        }
    if page == "family-guide/":
        entry.update(
            {
                "@type": ["WebPage", "Article"],
                "headline": title,
                "author": {"@id": org["@id"]},
                "image": image,
            }
        )
    crumbs = []
    if page:
        crumbs = [(t["home"], urls[lang].removesuffix(page))]
        if course:
            crumbs.append((t["programs"], f"{SITE}/{lang}/programs/"))
        label = course.label if course else t[page.strip("/")]
        crumbs.append((GUIDE[lang]["link"] if page == "family-guide/" else label, canonical))
        entry["breadcrumb"] = {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i, "name": label, "item": url}
                for i, (label, url) in enumerate(crumbs, 1)
            ],
        }
    graph.append(entry)
    schema = json.dumps({"@context": "https://schema.org", "@graph": graph}).replace(
        "<", "\\u003c"
    )
    return {
        "title": f"{title} | {BRAND}" if page else title,
        "description": description,
        "search_brand": SEARCH_BRAND,
        "canonical": canonical,
        "crumbs": crumbs,
        "urls": urls,
        "schema": schema,
        "image": image,
    }
