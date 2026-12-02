from django.db import migrations


def remove_unused_earned_leave(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    LeaveBalance = apps.get_model('leaves', 'LeaveBalance')
    LeaveRequest = apps.get_model('leaves', 'LeaveRequest')
    database = schema_editor.connection.alias

    earned_leave = LeaveType.objects.using(database).filter(code='EL').first()
    if earned_leave is None:
        return

    if (
        not LeaveBalance.objects.using(database).filter(leave_type_id=earned_leave.pk).exists()
        and not LeaveRequest.objects.using(database).filter(leave_type_id=earned_leave.pk).exists()
    ):
        earned_leave.delete()


class Migration(migrations.Migration):
    dependencies = [
        ('leaves', '0002_seed_leave_types'),
    ]

    operations = [
        migrations.RunPython(remove_unused_earned_leave, migrations.RunPython.noop),
    ]
