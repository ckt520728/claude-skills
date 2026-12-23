from django.db import migrations, models


def mark(apps, schema_editor):
    apps.get_model("core", "Order").objects.exclude(prior_identity=None).update(supplemented=True)


class Migration(migrations.Migration):
    dependencies = [("core", "0005_report_recalled")]
    operations = [
        migrations.AddField("order", "supplemented", models.BooleanField(default=False)),
        migrations.RunPython(mark, migrations.RunPython.noop),
    ]
