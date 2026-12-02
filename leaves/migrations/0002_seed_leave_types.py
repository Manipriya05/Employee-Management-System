from django.db import migrations


def add_default_leave_types(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    defaults = [
        ('Casual Leave', 'CL', '1.0'),
        ('Sick Leave', 'SL', '10.0'),
    ]
    for name, code, days in defaults:
        LeaveType.objects.get_or_create(code=code, defaults={'name': name, 'annual_days': days, 'is_paid': True})


def remove_default_leave_types(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    LeaveType.objects.filter(code__in=['CL', 'SL', 'EL', 'PL']).delete()


class Migration(migrations.Migration):
    dependencies = [('leaves', '0001_initial')]

    operations = [migrations.RunPython(add_default_leave_types, remove_default_leave_types)]