from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("logistics", "0044_shipment_level_fcl_pvoc")]

    operations = [
        migrations.AddField(
            model_name="loading",
            name="fcl_freight_includes_pvoc",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name="loading",
            name="fcl_freight_includes_pvoc",
            field=models.BooleanField(default=True),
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
                        ("freight_v5", "PVOC-inclusive FCL freight"),
                    ],
                    default="freight_v5",
                    editable=False,
                ),
            )
            for model_name in ("payment", "quote", "paymenttransaction")
        ],
    ]
