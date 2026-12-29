from django.contrib import admin
from django.templatetags.static import static
from django.urls import reverse

from .office_language import label as localize


def records(request):
    return static("office-records.js")


def clocks(request):
    return static("family-clocks.js")


def stylesheet(request):
    return static("office.css")


def logo(request):
    return static("brand.webp")


SECTIONS = [
    (
        "Gestion",
        [
            ("school.registration", "Inscriptions", "assignment"),
            ("school.candidate", "Candidatures", "work"),
            ("school.contact", "Réclamations et remarques", "feedback"),
            ("school.student", "Élèves", "school"),
            ("school.admission", "Élèves officiels", "verified"),
            ("school.trial", "Cours d’essai", "calendar_month"),
        ],
    ),
    (
        "Familles",
        [
            ("school.parent", "Parents", "family_restroom"),
        ],
    ),
    (
        "Académie",
        [
            ("school.program", "Programmes", "auto_stories"),
            ("school.teacher", "Enseignants", "co_present"),
            ("school.settings", "Paramètres", "settings"),
        ],
    ),
]


def sidebar(request):
    home = reverse("admin:index")
    groups = [
        {
            "items": [
                {
                    "title": localize("Tableau de bord"),
                    "icon": "dashboard",
                    "link": home,
                    "active": request.path == home,
                }
            ]
        }
    ]
    if request.user.is_superuser:
        compose_url = reverse("compose")
        groups[0]["items"].append(
            {
                "title": localize("Nouveau message"),
                "icon": "mail",
                "link": compose_url,
                "active": request.path == compose_url,
            }
        )
    available = {
        item["model"]._meta.label_lower: item["admin_url"]
        for app in admin.site.get_app_list(request)
        for item in app["models"]
        if item.get("admin_url")
    }
    for title, entries in SECTIONS:
        items = [
            {
                "title": localize(label),
                "icon": icon,
                "link": available[key],
                "active": request.path.startswith(available[key]),
            }
            for key, label, icon in entries
            if key in available
        ]
        if items:
            groups.append(
                {
                    "title": localize(title),
                    "items": items,
                    "collapsible": title != "Gestion",
                }
            )
    return groups
