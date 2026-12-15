from django.db import migrations


def update_labels(apps, schema_editor):
    content = apps.get_model("school", "Content").objects.using(schema_editor.connection.alias)
    content.filter(key="team").update(ar="فريقنا التربوي")
    content.get_or_create(
        key="readMore",
        defaults={"ar": "اقرأ المزيد", "fr": "En savoir plus", "en": "Read more"},
    )


class Migration(migrations.Migration):
    dependencies = [("school", "0004_academy_profile")]
    operations = [migrations.RunPython(update_labels)]
