from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('departments', '0004_global_role_choices'),
        ('employees', '0005_remove_legacy_plaintext_password'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='designation',
            name='unique_designation_name',
        ),
        migrations.AlterField(
            model_name='designation',
            name='name',
            field=models.CharField(max_length=100),
        ),
        migrations.AddConstraint(
            model_name='designation',
            constraint=models.UniqueConstraint(
                fields=('department', 'name'),
                name='unique_department_designation',
            ),
        ),
    ]
