from django.db import migrations
from decimal import Decimal


def configure_casual_leave_only(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    LeaveBalance = apps.get_model('leaves', 'LeaveBalance')
    LeaveRequest = apps.get_model('leaves', 'LeaveRequest')
    database = schema_editor.connection.alias

    casual_leave, _ = LeaveType.objects.using(database).get_or_create(
        code='CL',
        defaults={'name': 'Casual Leave', 'annual_days': Decimal('1.0'), 'is_paid': True},
    )
    LeaveType.objects.using(database).filter(pk=casual_leave.pk).update(
        name='Casual Leave',
        annual_days=Decimal('1.0'),
        is_paid=True,
    )

    for balance in LeaveBalance.objects.using(database).filter(leave_type=casual_leave):
        used = sum(
            (
                Decimal((request.end_date - request.start_date).days + 1)
                for request in LeaveRequest.objects.using(database).filter(
                    employee_id=balance.employee_id,
                    leave_type=casual_leave,
                    status='APPROVED',
                    start_date__year=balance.year,
                )
            ),
            Decimal('0'),
        )
        balance.remaining_days = max(Decimal('0'), Decimal('1.0') - used)
        balance.save(update_fields=['remaining_days'])

    for excess_code in ('SL', 'EL', 'PL'):
        excess = LeaveType.objects.using(database).filter(code=excess_code).first()
        if excess is None:
            continue
        if (
            not LeaveBalance.objects.using(database).filter(leave_type_id=excess.pk).exists()
            and not LeaveRequest.objects.using(database).filter(leave_type_id=excess.pk).exists()
        ):
            excess.delete()


class Migration(migrations.Migration):
    dependencies = [
        ('leaves', '0004_remove_paid_leave'),
    ]

    operations = [
        migrations.RunPython(configure_casual_leave_only, migrations.RunPython.noop),
    ]
