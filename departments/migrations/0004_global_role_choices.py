from django.db import migrations, models


ALLOWED_NAMES = (
    'Web Developer',
    'Software Developer',
    'Software Engineer',
    'Business Analyst',
    'Software Testing',
)


def consolidate_roles(apps, schema_editor):
    Department = apps.get_model('departments', 'Department')
    Designation = apps.get_model('departments', 'Designation')
    Employee = apps.get_model('employees', 'Employee')
    database = schema_editor.connection.alias

    department = Department.objects.using(database).first()
    if department is None:
        department = Department.objects.using(database).create(
            name='General',
            code='GEN',
            description='',
        )

    target_roles = {}
    for name in ALLOWED_NAMES:
        target_roles[name], _ = Designation.objects.using(database).get_or_create(
            department=department,
            name=name,
        )

    for designation in Designation.objects.using(database).exclude(name__in=ALLOWED_NAMES):
        target = target_roles['Business Analyst']
        Employee.objects.using(database).filter(designation=designation).update(designation=target)

    for name in ALLOWED_NAMES:
        roles = list(Designation.objects.using(database).filter(name=name).order_by('pk'))
        target = roles[0]
        target_roles[name] = target
        for duplicate in roles[1:]:
            Employee.objects.using(database).filter(designation=duplicate).update(designation=target)
            duplicate.delete()

    for designation in list(Designation.objects.using(database).exclude(name__in=ALLOWED_NAMES)):
        designation.delete()

    if schema_editor.connection.vendor == 'postgresql':
        with schema_editor.connection.cursor() as cursor:
            cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')


class Migration(migrations.Migration):
    dependencies = [
        ('departments', '0003_limit_designation_names'),
        ('employees', '0004_employee_login_password'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='designation',
            name='unique_department_designation',
        ),
        migrations.RunPython(consolidate_roles, migrations.RunPython.noop),
        migrations.AlterModelOptions(
            name='designation',
            options={'ordering': ['name']},
        ),
        migrations.AddConstraint(
            model_name='designation',
            constraint=models.UniqueConstraint(fields=('name',), name='unique_designation_name'),
        ),
    ]
