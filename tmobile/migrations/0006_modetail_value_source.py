# 21-Dec-2026 | Sawan Gupta (UST) A02865C DCGK mismatch, Sarfraz A. Raja: MOC sheet column value_source | Changed by: Vinay Gupta
# NOTE: lte-baseline-sheet branch also has a 0006 migration -> rename that one to 0007 (depends on this) when merging main.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tmobile', '0005_modetail_backupflag'),
    ]

    operations = [
        migrations.AddField(
            model_name='modetail',
            name='value_source',
            field=models.CharField(blank=True, default='', max_length=200),
        ),
    ]
