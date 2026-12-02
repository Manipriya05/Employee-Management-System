from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('payroll', '0001_initial'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='salarystructure',
            name='hra',
        ),
        migrations.RemoveField(
            model_name='salarystructure',
            name='da',
        ),
        migrations.RemoveField(
            model_name='salarystructure',
            name='other_allowances',
        ),
        migrations.RemoveField(
            model_name='salarystructure',
            name='pf',
        ),
        migrations.RemoveField(
            model_name='salarystructure',
            name='professional_tax',
        ),
        migrations.RemoveField(
            model_name='payroll',
            name='allowances',
        ),
    ]
