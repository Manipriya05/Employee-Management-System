from django.db import migrations, models


def add_work_from_home(apps, schema_editor):
    LeaveType = apps.get_model('leaves', 'LeaveType')
    LeaveType.objects.using(schema_editor.connection.alias).get_or_create(
        code='WFH',
        defaults={
            'name': 'Work From Home',
            'annual_days': 0,
            'is_paid': True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ('leaves', '0006_add_sick_leave'),
    ]

    operations = [
        migrations.AddField(
            model_name='leaverequest',
            name='duration',
            field=models.CharField(
                blank=True,
                choices=[('FULL', 'Full day'), ('HALF', 'Half day')],
                max_length=4,
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name='leaverequest',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Pending'),
                    ('APPROVED', 'Approved'),
                    ('REJECTED', 'Rejected'),
                    ('CANCELLED', 'Cancelled'),
                ],
                default='PENDING',
                max_length=10,
            ),
        ),
        migrations.RunPython(add_work_from_home, migrations.RunPython.noop),
    ]
