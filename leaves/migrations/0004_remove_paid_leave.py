from django.db import migrations


def remove_unused_paid_leave(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    LeaveBalance = apps.get_model('leaves', 'LeaveBalance')
    LeaveRequest = apps.get_model('leaves', 'LeaveRequest')
    database = schema_editor.connection.alias

    paid_leave = LeaveType.objects.using(database).filter(code='PL').first()
    if paid_leave is None:
        return

    if (
        not LeaveBalance.objects.using(database).filter(leave_type_id=paid_leave.pk).exists()
        and not LeaveRequest.objects.using(database).filter(leave_type_id=paid_leave.pk).exists()
    ):
        paid_leave.delete()


class Migration(migrations.Migration):
    dependencies = [
        ('leaves', '0003_remove_unused_earned_leave'),
    ]

    operations = [
        migrations.RunPython(remove_unused_paid_leave, migrations.RunPython.noop),
    ]
