import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee


class Command(BaseCommand):
    help = 'Restore missing accounts and employee profiles from the existing fixture.'

    def handle(self, *args, **options):
        fixture_path = Path(__file__).resolve().parents[3] / 'data_backup.json'
        fixture = json.loads(fixture_path.read_text(encoding='utf-8'))

        fixture_users = {
            entry['pk']: entry['fields']
            for entry in fixture
            if entry['model'] == 'accounts.user'
        }
        fixture_departments = {
            entry['pk']: entry['fields']
            for entry in fixture
            if entry['model'] == 'departments.department'
        }
        fixture_designations = {
            entry['pk']: entry['fields']
            for entry in fixture
            if entry['model'] == 'departments.designation'
        }

        restored_users = 0
        restored_employees = 0

        with transaction.atomic():
            for fixture_user in fixture_users.values():
                username = fixture_user['username']
                if User.objects.filter(username__iexact=username).exists():
                    continue

                user = User(
                    username=username,
                    password=fixture_user['password'],
                    first_name=fixture_user.get('first_name', ''),
                    last_name=fixture_user.get('last_name', ''),
                    email=fixture_user.get('email', ''),
                    is_superuser=fixture_user.get('is_superuser', False),
                    is_staff=fixture_user.get('is_staff', False),
                    is_active=fixture_user.get('is_active', True),
                    role=fixture_user.get('role', User.Role.EMPLOYEE),
                )
                user.save()
                restored_users += 1

            for entry in fixture:
                if entry['model'] != 'employees.employee':
                    continue

                fields = entry['fields']
                employee_id = fields['employee_id']
                if Employee.objects.filter(employee_id__iexact=employee_id).exists():
                    continue

                username_ref = fields['user']
                username = username_ref[0] if isinstance(username_ref, list) else fixture_users[username_ref]['username']
                user = User.objects.filter(username__iexact=username).first()
                if user is None:
                    continue

                department_fields = fixture_departments.get(fields['department'])
                department = None
                if department_fields:
                    department = Department.objects.filter(code=department_fields['code']).first()
                    if department is None:
                        department = Department.objects.filter(name=department_fields['name']).first()

                designation_fields = fixture_designations.get(fields['designation'])
                designation = None
                if designation_fields:
                    designation = Designation.objects.filter(
                        name=designation_fields['name'],
                        department=department,
                    ).first()
                    if designation is None:
                        designation = Designation.objects.filter(
                            name=designation_fields['name'],
                        ).first()

                if department is None or designation is None:
                    continue

                joined_on = fields.get('joined_on')
                Employee.objects.create(
                    user=user,
                    employee_id=employee_id,
                    department=department,
                    designation=designation,
                    joined_on=date.fromisoformat(joined_on) if joined_on else None,
                    status=fields.get('status', Employee.Status.ACTIVE),
                    phone=fields.get('phone', ''),
                    address=fields.get('address', ''),
                    emergency_contact=fields.get('emergency_contact', ''),
                    login_password=fields.get('login_password', ''),
                )
                restored_employees += 1

        self.stdout.write(
            f'Restored {restored_users} missing fixture account(s) and '
            f'{restored_employees} missing employee profile(s); existing records were unchanged.'
        )
