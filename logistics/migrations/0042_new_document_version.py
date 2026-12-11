from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("logistics", "0041_mixed_lcl_lines")]

    # Alter defaults only. Existing legacy/current rows must keep their version.
    operations = [
        migrations.AlterField(
            model_name=model_name,
            name="document_version",
            field=models.CharField(
                max_length=20,
                choices=[("legacy", "Legacy"), ("current", "Current"), ("freight_v2", "LFC/HFC item billing")],
                default="freight_v2",
                editable=False,
            ),
        )
        for model_name in ("payment", "quote", "paymenttransaction")
    ]
