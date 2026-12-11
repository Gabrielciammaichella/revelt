from django.db import migrations, models


def backfill_usernames(apps, schema_editor):
    User = apps.get_model("wallet", "User")
    db = schema_editor.connection.alias
    for user in User.objects.using(db).filter(username__isnull=True).iterator():
        user.username = f"usuario{user.pk}"
        user.save(update_fields=["username"])


class Migration(migrations.Migration):
    dependencies = [("wallet", "0007_pointredemption_reward_code_and_more")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="username",
            field=models.CharField(blank=True, max_length=30, null=True, unique=True, verbose_name="nombre de usuario"),
        ),
        migrations.RunPython(backfill_usernames, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="username",
            field=models.CharField(max_length=30, unique=True, verbose_name="nombre de usuario"),
        ),
        migrations.AlterField(
            model_name="user",
            name="first_name",
            field=models.CharField(blank=True, default="", max_length=80, verbose_name="nombre"),
        ),
        migrations.AlterField(
            model_name="user",
            name="last_name",
            field=models.CharField(blank=True, default="", max_length=80, verbose_name="apellido"),
        ),
        migrations.AddField(
            model_name="user",
            name="phone",
            field=models.CharField(blank=True, default="", max_length=24, verbose_name="teléfono celular"),
        ),
    ]
