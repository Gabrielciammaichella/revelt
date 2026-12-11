import wallet.models
from django.db import migrations, models


def backfill_deposit_reference_and_status(apps, schema_editor):
    Deposit = apps.get_model("wallet", "Deposit")
    db = schema_editor.connection.alias
    for deposit in Deposit.objects.using(db).all().iterator():
        updates = []
        if not deposit.reference:
            deposit.reference = f"RV-LEGACY-{deposit.pk}"
            updates.append("reference")
        if deposit.status == "pendiente" and deposit.receipt:
            deposit.status = "procesando"
            updates.append("status")
        if updates:
            deposit.save(using=db, update_fields=updates)


class Migration(migrations.Migration):
    dependencies = [("wallet", "0008_user_registration_details")]

    operations = [
        migrations.AddField(
            model_name="deposit",
            name="reference",
            field=models.CharField(blank=True, max_length=24, null=True, unique=True, verbose_name="referencia"),
        ),
        migrations.AddField(
            model_name="deposit",
            name="rejection_reason",
            field=models.TextField(blank=True, default="", verbose_name="motivo de rechazo"),
        ),
        migrations.RunPython(backfill_deposit_reference_and_status, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="deposit",
            name="reference",
            field=models.CharField(default=wallet.models.make_deposit_reference, max_length=24, unique=True, verbose_name="referencia"),
        ),
        migrations.AlterField(
            model_name="deposit",
            name="receipt",
            field=models.ImageField(blank=True, null=True, upload_to=wallet.models.receipt_path, verbose_name="comprobante"),
        ),
        migrations.AlterField(
            model_name="deposit",
            name="status",
            field=models.CharField(choices=[("pendiente", "Pendiente de pago"), ("procesando", "En revisión"), ("aprobado", "Aprobado"), ("rechazado", "Rechazado")], default="pendiente", max_length=12, verbose_name="estado"),
        ),
    ]
