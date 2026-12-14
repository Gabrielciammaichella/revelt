import decimal

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("wallet", "0009_deposit_reference_and_review_flow"),
    ]

    operations = [
        migrations.CreateModel(
            name="ReferralCommission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14, verbose_name="comisión acreditada")),
                ("rate", models.DecimalField(decimal_places=4, default=decimal.Decimal("0.1000"), max_digits=5, verbose_name="tasa aplicada")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("purchase", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="referral_commission", to="wallet.offerpurchase")),
                ("referred_user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referral_commissions_generated", to=settings.AUTH_USER_MODEL)),
                ("referrer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referral_commissions", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "comisión por referido",
                "verbose_name_plural": "comisiones por referido",
                "ordering": ["-created_at"],
            },
        ),
    ]
