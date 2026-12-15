from django.contrib import admin
from django.templatetags.static import static
from django.urls import reverse

from .office_language import label as localize


def stylesheet(request):
    return static("office.css")


def logo(request):
    return static("brand.webp")


SECTIONS = [
    (
        "Gestion",
        [
            ("school.registration", "Inscriptions", "assignment"),
            ("school.student", "Élèves", "school"),
            ("school.trial", "Cours d’essai", "calendar_month"),
            ("school.notification", "Notifications", "notifications"),
        ],
    ),
    (
        "Familles",
        [
            ("school.parent", "Parents", "family_restroom"),
            ("school.enrollment", "Parcours", "menu_book"),
            ("school.contact", "Messages archivés", "inbox"),
        ],
    ),
    (
        "Académie",
        [
            ("school.program", "Programmes", "auto_stories"),
            ("school.teacher", "Enseignants", "co_present"),
            ("school.content", "Contenu du site", "edit_note"),
            ("school.faq", "Questions fréquentes", "help"),
            ("school.settings", "Paramètres", "settings"),
        ],
    ),
    (
        "Accès et sécurité",
        [
            ("auth.user", "Utilisateurs", "manage_accounts"),
            ("auth.group", "Groupes", "groups"),
            ("axes.accessattempt", "Tentatives", "shield"),
            ("axes.accesslog", "Connexions", "history"),
            ("axes.accessfailurelog", "Échecs de connexion", "lock"),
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
