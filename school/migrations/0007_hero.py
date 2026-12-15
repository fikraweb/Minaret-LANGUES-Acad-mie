from django.db import migrations


def hero_text(apps, schema_editor):
    content = apps.get_model("school", "Content").objects.using(
        schema_editor.connection.alias
    )
    content.filter(key="eyebrow", ar="أكاديمية للتعليم عن بُعد").update(
        ar="أكاديمية للتعليم عن بُعد — رائدة في تعليم اللغات والقرآن",
        fr="Académie en ligne de langues et de Coran",
        en="Online academy for languages and Quran studies",
    )
    for key, ar, fr, en in [
        ("reserve", "احجز مقعدك الآن", "Réserver ma place", "Reserve your spot"),
        (
            "heroAudience",
            "للأطفال والكبار حول العالم",
            "Enfants et adultes du monde entier",
            "Children and adults worldwide",
        ),
        ("heroLessons", "دروس تفاعلية", "Cours interactifs", "Interactive lessons"),
        ("heroTeachers", "أساتذة مؤهلون", "Équipe qualifiée", "Qualified teachers"),
        ("heroRemote", "تعليم عن بُعد", "À distance", "Online learning"),
    ]:
        content.get_or_create(key=key, defaults=dict(ar=ar, fr=fr, en=en))


class Migration(migrations.Migration):
    dependencies = [("school", "0006_faq_topics")]
    operations = [migrations.RunPython(hero_text)]
