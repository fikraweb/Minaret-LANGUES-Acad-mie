from django.db import migrations

from school.initial_content import FAQ, PROGRAMS, TEXT


def seed(apps, schema):
    def table(name):
        return apps.get_model("school", name).objects

    table("Settings").create()
    for row in TEXT.splitlines():
        key, ar, fr, en = row.split("|")
        table("Content").create(key=key, ar=ar, fr=fr, en=en)
    for name, rows in [("Program", PROGRAMS), ("FAQ", FAQ)]:
        for row in rows.splitlines():
            *icons, ar, fr, en, a, f, e = row.split("|")
            item = table(name).create(
                ar=ar,
                fr=fr,
                en=en,
                description_ar=a,
                description_fr=f,
                description_en=e,
            )
            if icons:
                item.icon = icons[0]
                item.minimum_age = 4 if item.icon in ("languages", "earth") else 0
                item.save()
                levels = (
                    [
                        ("مبتدئ", "Débutant", "Beginner"),
                        ("متوسط", "Intermédiaire", "Intermediate"),
                        ("متقدم", "Avancé", "Advanced"),
                    ]
                    if item.minimum_age
                    else [("حسب التقييم", "Selon évaluation", "By assessment")]
                )
                for ar, fr, en in levels:
                    table("Level").create(program=item, ar=ar, fr=fr, en=en)
    if schema.connection.vendor == "sqlite":
        for action in ["UPDATE", "DELETE"]:
            schema.execute(f"""CREATE TRIGGER lock_trial_{action} BEFORE {action} ON school_trial
             WHEN OLD.status='completed' BEGIN SELECT RAISE(ABORT,'Trial used'); END""")
    else:
        schema.execute("""CREATE FUNCTION protect_trial() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN IF OLD.status='completed' THEN RAISE EXCEPTION 'Trial used'; END IF;
        IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$""")
        schema.execute(
            "CREATE TRIGGER lock_trial BEFORE UPDATE OR DELETE ON school_trial FOR EACH ROW EXECUTE FUNCTION protect_trial()"
        )


class Migration(migrations.Migration):
    dependencies = [("school", "0001_initial")]
    operations = [migrations.RunPython(seed)]
