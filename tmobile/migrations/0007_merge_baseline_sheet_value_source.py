# 24-Dec-2026 | Asked by: Vinay Gupta (merge main into lte-baseline-sheet) | Changed by: Vinay Gupta
# Merge migration only (no DB change): main has 0006_modetail_value_source, this branch has 0006_baseline_sheet.
# Both stay as they are, so a DB that already has either / both applied keeps working.
# TO REVERT: delete this file (only if one of the two 0006 migrations is removed too).

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('tmobile', '0006_baseline_sheet'),
        ('tmobile', '0006_modetail_value_source'),
    ]

    operations = [
    ]
