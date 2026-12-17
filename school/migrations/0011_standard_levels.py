from django.db import migrations


def standardize(apps, schema_editor):
    db = schema_editor.connection.alias
    programs = apps.get_model("school", "Program").objects.using(db)
    levels = apps.get_model("school", "Level").objects.using(db)
    standard = [
        ("مبتدئ", "Débutant", "Beginner"),
        ("متوسط", "Intermédiaire", "Intermediate"),
        ("متقدم", "Avancé", "Advanced"),
    ]
    for program_id in programs.values_list("pk", flat=True):
        current = levels.filter(program_id=program_id, active=True)
        if list(current.order_by("pk").values_list("ar", "fr", "en")) == standard:
            continue
        # Retain historical choices and their original labels for existing families.
        current.update(active=False)
        for ar, fr, en in standard:
            levels.create(program_id=program_id, ar=ar, fr=fr, en=en)


class Migration(migrations.Migration):
    dependencies = [("school", "0010_candidate_notification_candidate")]
    operations = [migrations.RunPython(standardize, migrations.RunPython.noop)]
