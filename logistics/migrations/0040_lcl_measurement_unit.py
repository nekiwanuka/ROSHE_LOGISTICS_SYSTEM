from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("logistics", "0039_paymenttransaction_received_by")]

    operations = [
        migrations.AddField(model_name="loading", name="lcl_unit", field=models.CharField(max_length=3, default="cbm", blank=True, choices=[("cbm", "CBM - Light Freight Cargo (LFC)"), ("kg", "KGS - Heavy Freight Cargo (HFC)"), ("ton", "Metric tonnes - Heavy Freight Cargo (HFC)")])),
        migrations.AddField(model_name="quote", name="lcl_unit", field=models.CharField(max_length=3, default="cbm", blank=True, choices=[("cbm", "CBM - Light Freight Cargo (LFC)"), ("kg", "KGS - Heavy Freight Cargo (HFC)"), ("ton", "Metric tonnes - Heavy Freight Cargo (HFC)")])),
    ]
