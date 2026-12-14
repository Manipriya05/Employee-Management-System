from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from departments.models import Department, Designation
from employees.models import Employee
from .forms import AssetForm, AssetMaintenanceForm
from .models import Asset, AssetAssignment, AssetCategory, AssetMaintenance


class AssetWorkflowTests(TestCase):
    def setUp(self):
        self.hr = User.objects.create_user(username='assets.hr', role=User.Role.HR)
        self.employee_user = User.objects.create_user(
            username='asset.employee',
            first_name='Asset',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        department = Department.objects.create(name='Asset Test', code='ASSTEST')
        designation = Designation.objects.first()
        self.employee = Employee.objects.create(
            user=self.employee_user,
            department=department,
            designation=designation,
        )
        self.category = AssetCategory.objects.create(name='Test equipment')
        self.client.force_login(self.hr)

    def test_hr_can_create_assign_return_and_maintain_asset(self):
        response = self.client.post(reverse('asset_create'), {
            'name': 'Laptop',
            'description': 'Development device',
            'condition': Asset.Condition.GOOD,
            'employee': self.employee.pk,
            'handover_date': '2026-01-15',
        })
        self.assertRedirects(response, reverse('asset_list'))
        asset = Asset.objects.get(name='Laptop')
        assignment = AssetAssignment.objects.get(asset=asset)
        self.assertEqual(assignment.assigned_by, self.hr)
        self.assertEqual(assignment.handover_date.isoformat(), '2026-01-15')

        response = self.client.get(reverse('asset_list'))
        self.assertContains(response, 'Laptop')
        self.assertContains(response, 'Asset Employee')
        self.assertContains(response, '15 Jan 2026')
        self.assertContains(response, '＋ Add asset')
        self.assertContains(response, 'Maintenance records')
        self.assertNotContains(response, 'Assign asset')
        self.assertNotContains(response, 'Record maintenance')

        self.client.force_login(self.employee_user)
        response = self.client.get(reverse('asset_list'))
        self.assertContains(response, 'Laptop')

        self.client.force_login(self.hr)
        response = self.client.get(reverse('assignment_list'))
        self.assertContains(response, 'Laptop')
        self.assertContains(response, 'Asset Employee')
        self.assertContains(response, '15 Jan 2026')
        self.assertContains(response, 'Assigned')
        self.assertContains(response, 'Development device')
        self.assertContains(response, 'Return')
        self.assertNotContains(response, 'Repair and service history')

        response = self.client.post(reverse('assignment_return', args=[assignment.pk]))
        self.assertRedirects(response, reverse('assignment_list'))
        assignment.refresh_from_db()
        self.assertIsNotNone(assignment.returned_at)

        response = self.client.post(reverse('assignment_create'), {
            'asset': asset.pk,
            'employee': self.employee.pk,
            'handover_date': '2026-02-01',
            'notes': 'Reissued',
        })
        self.assertRedirects(response, reverse('assignment_list'))

        response = self.client.post(reverse('maintenance_create'), {
            'asset': asset.pk,
            'description': 'Keyboard repair',
            'cost': '45.00',
            'completed_at': '',
        })
        self.assertRedirects(response, reverse('maintenance_list'))
        self.assertTrue(AssetMaintenance.objects.filter(asset=asset).exists())
        response = self.client.get(reverse('maintenance_list'))
        self.assertContains(response, 'Laptop')
        self.assertContains(response, 'Keyboard repair')
        self.assertContains(response, '45.00')
        self.assertNotContains(response, 'Asset Employee')

        response = self.client.get(reverse('assignment_list'))
        self.assertContains(response, 'Asset Employee')
        self.assertContains(response, '15 Jan 2026')
        self.assertContains(response, '01 Feb 2026')
        self.assertNotContains(response, 'Keyboard repair')

    def test_assigned_asset_cannot_be_assigned_twice(self):
        asset = Asset.objects.create(name='Assigned laptop', category=self.category)
        AssetAssignment.objects.create(
            asset=asset,
            employee=self.employee,
            assigned_by=self.hr,
        )

        response = self.client.post(reverse('assignment_create'), {
            'asset': asset.pk,
            'employee': self.employee.pk,
            'handover_date': '2026-02-10',
            'notes': '',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'not available for assignment')
        self.assertEqual(AssetAssignment.objects.filter(asset=asset).count(), 1)

    def test_asset_with_assignment_history_cannot_be_deleted(self):
        asset = Asset.objects.create(name='Historical laptop', category=self.category)
        AssetAssignment.objects.create(
            asset=asset,
            employee=self.employee,
            assigned_by=self.hr,
            returned_at=timezone.now(),
        )

        response = self.client.post(reverse('asset_delete', args=[asset.pk]))

        self.assertRedirects(response, reverse('asset_list'))
        self.assertTrue(Asset.objects.filter(pk=asset.pk).exists())

    def test_asset_edit_can_return_assignment_without_deleting_history(self):
        asset = Asset.objects.create(name='Return asset', category=self.category)
        assignment = AssetAssignment.objects.create(
            asset=asset,
            employee=self.employee,
            assigned_by=self.hr,
            handover_date='2026-02-01',
        )

        response = self.client.post(reverse('asset_update', args=[asset.pk]), {
            'name': asset.name,
            'description': '',
            'condition': Asset.Condition.GOOD,
            'employee': '',
            'handover_date': '',
        })

        self.assertRedirects(response, reverse('asset_list'))
        assignment.refresh_from_db()
        self.assertIsNotNone(assignment.returned_at)
        self.assertTrue(AssetAssignment.objects.filter(pk=assignment.pk).exists())

    def test_asset_can_be_updated_and_deleted_without_history(self):
        asset = Asset.objects.create(name='Old name', category=self.category)

        response = self.client.post(
            reverse('asset_update', args=[asset.pk]),
            {
                'name': 'Desktop',
                'description': 'Updated description',
                'condition': Asset.Condition.FAIR,
                'employee': '',
                'handover_date': '',
            },
        )
        self.assertRedirects(response, reverse('asset_list'))
        asset.refresh_from_db()
        self.assertEqual(asset.name, 'Desktop')
        self.assertEqual(asset.condition, Asset.Condition.FAIR)

        response = self.client.post(reverse('asset_delete', args=[asset.pk]))
        self.assertRedirects(response, reverse('asset_list'))
        self.assertFalse(Asset.objects.filter(pk=asset.pk).exists())

    def test_asset_form_exposes_employee_and_handover_fields_but_not_asset_cost(self):
        asset_form = AssetForm(data={
            'name': 'Monitor',
            'description': '',
            'condition': Asset.Condition.GOOD,
            'employee': self.employee.pk,
            'handover_date': '2026-03-01',
        })
        maintenance_form = AssetMaintenanceForm(data={
            'asset': '',
            'description': 'Repair',
            'cost': '-1.00',
            'completed_at': '',
        })

        self.assertTrue(asset_form.is_valid(), asset_form.errors)
        self.assertNotIn('purchase_cost', asset_form.fields)
        self.assertNotIn('purchase_date', asset_form.fields)
        self.assertNotIn('category', asset_form.fields)
        self.assertIn('handover_date', asset_form.fields)
        self.assertEqual(list(asset_form.fields['employee'].queryset), [self.employee])
        self.assertEqual(
            [value for value, _ in asset_form.fields['name'].choices],
            [
                'Laptop', 'Desktop', 'Monitor', 'Mouse', 'Keyboard', 'Headset',
                'Printer', 'Webcam', 'UPS', 'Docking Station', 'Other',
            ],
        )
        self.assertEqual(asset_form.fields['condition'].label, 'Status')
        self.assertFalse(maintenance_form.is_valid())
        self.assertIn('cost', maintenance_form.errors)

    def test_asset_create_saves_employee_assignment_and_handover_date(self):
        response = self.client.post(reverse('asset_create'), {
            'name': 'Monitor',
            'description': '',
            'condition': Asset.Condition.GOOD,
            'employee': self.employee.pk,
            'handover_date': '2026-04-12',
        })

        self.assertRedirects(response, reverse('asset_list'))
        assignment = AssetAssignment.objects.get(asset__name='Monitor')
        self.assertEqual(assignment.employee, self.employee)
        self.assertEqual(assignment.assigned_by, self.hr)
        self.assertEqual(assignment.handover_date.isoformat(), '2026-04-12')

    def test_asset_form_requires_employee_and_preserves_legacy_asset_names(self):
        form = AssetForm(data={
            'name': 'Laptop',
            'description': '',
            'condition': Asset.Condition.GOOD,
            'employee': '',
            'handover_date': '',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('employee', form.errors)

        legacy_asset = Asset.objects.create(name='Legacy workstation', category=self.category)
        edit_form = AssetForm(instance=legacy_asset)
        self.assertIn(
            ('Legacy workstation', 'Legacy workstation'),
            edit_form.fields['name'].choices,
        )

    def test_editing_asset_reassignment_preserves_previous_assignment(self):
        other_user = User.objects.create_user(
            username='asset.employee.two',
            first_name='Second',
            last_name='Employee',
            role=User.Role.EMPLOYEE,
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
        )
        asset = Asset.objects.create(name='Reassigned laptop', category=self.category)
        previous_assignment = AssetAssignment.objects.create(
            asset=asset,
            employee=self.employee,
            assigned_by=self.hr,
            handover_date='2026-01-01',
        )

        response = self.client.post(reverse('asset_update', args=[asset.pk]), {
            'name': asset.name,
            'description': '',
            'condition': Asset.Condition.GOOD,
            'employee': other_employee.pk,
            'handover_date': '2026-05-01',
        })

        self.assertRedirects(response, reverse('asset_list'))
        previous_assignment.refresh_from_db()
        current_assignment = AssetAssignment.objects.get(
            asset=asset,
            returned_at__isnull=True,
        )
        self.assertIsNotNone(previous_assignment.returned_at)
        self.assertEqual(current_assignment.employee, other_employee)
        self.assertEqual(current_assignment.handover_date.isoformat(), '2026-05-01')
