import secrets

import django.db.models.deletion
import wallet.models
from django.conf import settings
from django.db import migrations, models


def fill_referral_codes(apps, schema_editor):
    User = apps.get_model("wallet", "User")
    used = set(User.objects.exclude(referral_code__isnull=True).values_list("referral_code", flat=True))
    for user in User.objects.filter(referral_code__isnull=True).iterator():
        code = secrets.token_hex(5).upper()
        while code in used:
            code = secrets.token_hex(5).upper()
        used.add(code)
        User.objects.filter(pk=user.pk).update(referral_code=code)


class Migration(migrations.Migration):
    dependencies = [("wallet", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="avatar",
            field=models.ImageField(blank=True, null=True, upload_to=wallet.models.avatar_path, verbose_name="foto de perfil"),
        ),
        migrations.AddField(
            model_name="user",
            name="referred_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="referrals", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="user",
            name="referral_code",
            field=models.CharField(blank=True, max_length=10, null=True, unique=True, verbose_name="código de invitación"),
        ),
        migrations.RunPython(fill_referral_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="referral_code",
            field=models.CharField(default=wallet.models.make_referral_code, editable=False, max_length=10, unique=True, verbose_name="código de invitación"),
        ),
    ]
