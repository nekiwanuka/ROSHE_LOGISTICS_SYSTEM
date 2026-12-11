from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("logistics", "0040_lcl_measurement_unit")]

    operations = [
        migrations.AddField(model_name="payment", name="lcl_lines", field=models.JSONField(default=list, blank=True)),
        migrations.AddField(model_name="quote", name="lcl_lines", field=models.JSONField(default=list, blank=True)),
    ]
