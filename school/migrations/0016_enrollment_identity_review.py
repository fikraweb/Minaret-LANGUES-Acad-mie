from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("school", "0015_record_deletion")]
    operations = [
        migrations.AddField(
            model_name="enrollment", name="identity_status",
            field=models.CharField(choices={"pending": "Identité à vérifier", "verified": "Identité vérifiée", "legacy": "Dossier antérieur"}, default="legacy", db_default="legacy", editable=False, max_length=12),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="enrollment", name="identity_status",
            field=models.CharField(choices={"pending": "Identité à vérifier", "verified": "Identité vérifiée", "legacy": "Dossier antérieur"}, default="pending", db_default="legacy", editable=False, max_length=12),
        ),
    ]
