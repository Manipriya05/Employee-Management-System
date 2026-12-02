from django.db import migrations, models


ALLOWED_NAMES = (
    'Web Developer',
    'Software Developer',
    'Software Engineer',
    'Business Analyst',
    'Software Testing',
)


def normalize_designations(apps, schema_editor):
    Department = apps.get_model('departments', 'Department')
    Designation = apps.get_model('departments', 'Designation')
    Employee = apps.get_model('employees', 'Employee')
    database = schema_editor.connection.alias

    def normalized_name(name):
        value = (name or '').lower()
        if 'web' in value:
            return 'Web Developer'
        if 'engineer' in value:
            return 'Software Engineer'
        if 'test' in value or 'qa' in value:
            return 'Software Testing'
        if 'business' in value or 'analyst' in value:
            return 'Business Analyst'
        if 'developer' in value or 'software' in value:
            return 'Software Developer'
        return 'Business Analyst'

    for designation in Designation.objects.using(database).all():
        target_name = normalized_name(designation.name)
        if target_name not in ALLOWED_NAMES:
            target_name = 'Business Analyst'
        target, _ = Designation.objects.using(database).get_or_create(
            department=designation.department,
            name=target_name,
        )
        Employee.objects.using(database).filter(designation=designation).update(designation=target)
        if designation.pk != target.pk:
            designation.delete()


class Migration(migrations.Migration):
    dependencies = [
        ('departments', '0002_seed_default_departments'),
        ('employees', '0004_employee_login_password'),
    ]

    operations = [
        migrations.AlterField(
            model_name='designation',
            name='name',
            field=models.CharField(
                choices=[
                    ('Web Developer', 'Web Developer'),
                    ('Software Developer', 'Software Developer'),
                    ('Software Engineer', 'Software Engineer'),
                    ('Business Analyst', 'Business Analyst'),
                    ('Software Testing', 'Software Testing'),
                ],
                max_length=100,
            ),
        ),
        migrations.RunPython(normalize_designations, migrations.RunPython.noop),
    ]
