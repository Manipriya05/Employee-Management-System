from django.db import migrations


def clear_legacy_passwords(apps, schema_editor):
    Employee = apps.get_model('employees', 'Employee')
    Employee.objects.using(schema_editor.connection.alias).update(login_password='')


class Migration(migrations.Migration):

    dependencies = [
        ('employees', '0004_employee_login_password'),
    ]

    operations = [
        migrations.RunPython(clear_legacy_passwords, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='employee',
            name='login_password',
        ),
    ]
