from django.db import migrations
from decimal import Decimal


def add_sick_leave(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    database = schema_editor.connection.alias

    LeaveType.objects.using(database).filter(code='CL').update(
        name='Casual Leave',
        annual_days=Decimal('1.0'),
    )
    LeaveType.objects.using(database).update_or_create(
        code='SL',
        defaults={
            'name': 'Sick Leave',
            'annual_days': Decimal('10.0'),
            'is_paid': True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ('leaves', '0005_casual_leave_only'),
    ]

    operations = [
        migrations.RunPython(add_sick_leave, migrations.RunPython.noop),
    ]
