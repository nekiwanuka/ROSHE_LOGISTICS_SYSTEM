from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("logistics", "0043_freight_document_terms")]

    operations = [
        # Preserve the legacy billing basis for existing loadings.
        migrations.AddField(
            model_name="loading",
            name="fcl_pvoc_fee",
            field=models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True),
        ),
        migrations.AlterField(
            model_name="loading",
            name="fcl_pvoc_fee",
            field=models.DecimalField(max_digits=12, decimal_places=2, default=0, null=True, blank=True),
        ),
        *[
            migrations.AlterField(
                model_name=model_name,
                name="document_version",
                field=models.CharField(
                    max_length=20,
                    choices=[
                        ("legacy", "Legacy"),
                        ("current", "Current"),
                        ("freight_v2", "LFC/HFC item billing"),
                        ("freight_v3", "Updated freight document terms"),
                        ("freight_v4", "Shipment-level FCL PVOC"),
                    ],
                    default="freight_v4",
                    editable=False,
                ),
            )
            for model_name in ("payment", "quote", "paymenttransaction")
        ],
    ]
