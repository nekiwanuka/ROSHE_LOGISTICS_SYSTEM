from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("logistics", "0042_new_document_version")]

    operations = [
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
                ],
                default="freight_v3",
                editable=False,
            ),
        )
        for model_name in ("payment", "quote", "paymenttransaction")
    ]
