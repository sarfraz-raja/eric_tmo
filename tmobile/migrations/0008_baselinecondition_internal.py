# 24-Dec-2026 | Asked by: Sarfraz A. Raja / Sawan Gupta (UST) - condition logic from column D (internal) | Changed by: Vinay Gupta
# Adds BaselineCondition.internal (column D of sheet condition_defination). Existing rows get ''.
# TO REVERT: python manage.py migrate tmobile 0007, then delete this file and the 'internal' field in models.py.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tmobile', '0007_merge_baseline_sheet_value_source'),
    ]

    operations = [
        migrations.AddField(
            model_name='baselinecondition',
            name='internal',
            field=models.CharField(blank=True, default='', max_length=2000),
        ),
    ]
