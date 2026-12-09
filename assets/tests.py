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
            'name': 'Test laptop',
            'category': self.category.pk,
            'description': 'Development device',
            'purchase_date': '2026-01-15',
            'purchase_cost': '1200.00',
            'condition': Asset.Condition.GOOD,
        })
        self.assertRedirects(response, reverse('asset_list'))
        asset = Asset.objects.get(name='Test laptop')

        response = self.client.post(reverse('assignment_create'), {
            'asset': asset.pk,
            'employee': self.employee.pk,
            'notes': 'Issued for work',
        })
        self.assertRedirects(response, reverse('assignment_list'))
        assignment = AssetAssignment.objects.get(asset=asset)
        self.assertEqual(assignment.assigned_by, self.hr)

        response = self.client.get(reverse('asset_list'))
        self.assertContains(response, 'Test laptop')

        self.client.force_login(self.employee_user)
        response = self.client.get(reverse('asset_list'))
        self.assertContains(response, 'Test laptop')

        self.client.force_login(self.hr)
        response = self.client.post(reverse('assignment_return', args=[assignment.pk]))
        self.assertRedirects(response, reverse('assignment_list'))
        assignment.refresh_from_db()
        self.assertIsNotNone(assignment.returned_at)

        response = self.client.post(reverse('maintenance_create'), {
            'asset': asset.pk,
            'description': 'Keyboard repair',
            'cost': '45.00',
            'completed_at': '',
        })
        self.assertRedirects(response, reverse('asset_list'))
        self.assertTrue(AssetMaintenance.objects.filter(asset=asset).exists())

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

    def test_asset_can_be_updated_and_deleted_without_history(self):
        asset = Asset.objects.create(name='Old name', category=self.category)

        response = self.client.post(
            reverse('asset_update', args=[asset.pk]),
            {
                'name': 'Updated name',
                'category': self.category.pk,
                'description': 'Updated description',
                'purchase_date': '',
                'purchase_cost': '0',
                'condition': Asset.Condition.FAIR,
            },
        )
        self.assertRedirects(response, reverse('asset_list'))
        asset.refresh_from_db()
        self.assertEqual(asset.name, 'Updated name')
        self.assertEqual(asset.condition, Asset.Condition.FAIR)

        response = self.client.post(reverse('asset_delete', args=[asset.pk]))
        self.assertRedirects(response, reverse('asset_list'))
        self.assertFalse(Asset.objects.filter(pk=asset.pk).exists())

    def test_cost_forms_reject_negative_values(self):
        asset_form = AssetForm(data={
            'name': 'Negative-cost device',
            'category': self.category.pk,
            'description': '',
            'purchase_date': '',
            'purchase_cost': '-1.00',
            'condition': Asset.Condition.GOOD,
        })
        maintenance_form = AssetMaintenanceForm(data={
            'asset': '',
            'description': 'Repair',
            'cost': '-1.00',
            'completed_at': '',
        })

        self.assertFalse(asset_form.is_valid())
        self.assertIn('purchase_cost', asset_form.errors)
        self.assertFalse(maintenance_form.is_valid())
        self.assertIn('cost', maintenance_form.errors)
