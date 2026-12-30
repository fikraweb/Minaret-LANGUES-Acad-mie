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


def sidebar(request):
    from .admissions import can_read

    available = {
        item["model"]._meta.model_name: item["admin_url"]
        for app in admin.site.get_app_list(request) if app["app_label"] == "school"
        for item in app["models"] if item.get("admin_url")
    }
    groups = []

    def item(title, icon, url, active=None):
        if active is None:
            active = request.path.startswith(url)
        return {"title": localize(title), "icon": icon, "link": url, "active": active}

    def model(key, title, icon, query=""):
        if key in available:
            return item(title, icon, available[key] + query, request.path.startswith(available[key]))

    def section(title, *links):
        items = [link for link in links if link]
        if items:
            groups.append({"title": localize(title), "items": items,
                           "expanded": title == "Suivi des élèves" or any(i["active"] for i in items)})

    home = reverse("admin:index")
    section("Gestion",
            item("Tableau de bord", "dashboard", home, request.path == home),
            item("Nouveau message", "edit_square", reverse("compose")) if request.user.is_superuser else None,
            model("notification", "Notifications", "notifications"),
            model("registration", "Dossiers familiaux", "folder_shared"),
            model("parent", "Parents", "family_restroom"))
    access = can_read(request)
    section("Suivi des élèves",
            item("Nouvelles inscriptions", "person_add", reverse("pupil_queue", args=["new"])) if access else None,
            item("En attente", "hourglass_top", reverse("pupil_queue", args=["waiting"])) if access else None,
            model("admission", "Élèves officiels", "verified"),
            model("trial", "Cours d’essai", "calendar_month"),
            model("student", "Répertoire", "contacts"))
    section("Enseignants",
            model("candidate", "Candidatures", "work"),
            model("teacher", "Enseignants actifs", "co_present", "?active__exact=1"))
    if "contact" in available:
        inbox = available["contact"]
        kind = request.GET.get("kind__exact") if request.path == inbox else None
        section("Réclamations et remarques",
                item("Boîte de réception", "inbox", inbox, request.path.startswith(inbox) and not kind),
                item("Réclamation", "report", inbox + "?kind__exact=complaint", kind == "complaint"),
                item("Remarque", "comment", inbox + "?kind__exact=note", kind == "note"))
    section("Paramètres",
            model("program", "Programmes", "auto_stories"),
            model("faq", "Questions fréquentes", "help"),
            model("content", "Contenu du site", "article"),
            model("settings", "Académie", "settings"),
            item("Changer mon mot de passe", "lock", reverse("admin:password_change"))
            if request.user.has_usable_password() else None)
    return groups
