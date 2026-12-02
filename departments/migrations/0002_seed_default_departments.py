from django.db import migrations


DEFAULT_DEPARTMENTS = [
    {
        'name': 'Customer Support',
        'code': 'CS',
        'description': 'Helps customers resolve questions and get the most from our services.',
        'designations': ['Business Analyst'],
    },
    {
        'name': 'Engineering',
        'code': 'ENG',
        'description': "Builds, tests, and maintains the company's products and technical services.",
        'designations': ['Web Developer', 'Software Developer', 'Software Engineer', 'Software Testing'],
    },
    {
        'name': 'Finance',
        'code': 'FIN',
        'description': 'Manages accounting, budgeting, financial reporting, and payroll.',
        'designations': ['Business Analyst'],
    },
    {
        'name': 'Human Resources',
        'code': 'HR',
        'description': 'Supports recruitment, employee relations, and people operations.',
        'designations': ['Business Analyst'],
    },
    {
        'name': 'Information Technology',
        'code': 'IT',
        'description': 'Maintains internal systems, infrastructure, and employee technical support.',
        'designations': ['Web Developer', 'Software Developer', 'Software Engineer', 'Software Testing'],
    },
    {
        'name': 'Marketing',
        'code': 'MKT',
        'description': "Develops the company's brand, campaigns, and communications.",
        'designations': ['Business Analyst', 'Web Developer'],
    },
    {
        'name': 'Operations',
        'code': 'OPS',
        'description': 'Coordinates daily business processes and continuous improvement.',
        'designations': ['Business Analyst'],
    },
    {
        'name': 'Sales',
        'code': 'SALES',
        'description': 'Builds customer relationships and supports revenue growth.',
        'designations': ['Business Analyst'],
    },
]


def seed_departments(apps, schema_editor):
    Department = apps.get_model('departments', 'Department')
    Designation = apps.get_model('departments', 'Designation')
    database = schema_editor.connection.alias

    for item in DEFAULT_DEPARTMENTS:
        department = Department.objects.using(database).filter(code=item['code']).first()
        if department is None:
            department = Department.objects.using(database).filter(name=item['name']).first()
        if department is None:
            department = Department.objects.using(database).create(
                name=item['name'],
                code=item['code'],
                description=item['description'],
            )

        for designation_name in item['designations']:
            Designation.objects.using(database).get_or_create(
                department=department,
                name=designation_name,
            )


class Migration(migrations.Migration):
    dependencies = [
        ('departments', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_departments, migrations.RunPython.noop),
    ]
