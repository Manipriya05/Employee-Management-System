from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('employees', '0003_remove_on_leave_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='employee',
            name='login_password',
            field=models.CharField(blank=True, max_length=128),
        ),
    ]
