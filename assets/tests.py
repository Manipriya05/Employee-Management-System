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
        self.admin = User.objects.create_user(
            username='assets.admin',
            role=User.Role.ADMIN,
        )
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
        self.assertNotContains(response, 'Maintenance records')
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
        self.assertEqual(asset_form.fields['employee'].widget.input_type, 'hidden')
        self.assertEqual(list(asset_form.fields['employee'].queryset), [self.employee])
        self.assertIn(('Monitor', 'Monitor'), asset_form.fields['name'].choices)
        self.assertIn(('Test equipment', 'Test equipment'), asset_form.fields['name'].choices)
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

    def test_asset_filters_can_be_combined_and_keep_selected_values(self):
        matching = Asset.objects.create(
            name='Laptop',
            category=self.category,
            condition=Asset.Condition.GOOD,
        )
        AssetAssignment.objects.create(
            asset=matching,
            employee=self.employee,
            assigned_by=self.hr,
        )
        same_employee_other_status = Asset.objects.create(
            name='Laptop',
            category=self.category,
            condition=Asset.Condition.FAIR,
        )
        AssetAssignment.objects.create(
            asset=same_employee_other_status,
            employee=self.employee,
            assigned_by=self.hr,
        )
        other_user = User.objects.create_user(
            username='asset.filter.other',
            first_name='Another',
            last_name='Person',
        )
        other_employee = Employee.objects.create(
            user=other_user,
            department=self.employee.department,
            designation=self.employee.designation,
        )
        wrong_employee = Asset.objects.create(
            name='Laptop',
            category=self.category,
            condition=Asset.Condition.GOOD,
        )
        AssetAssignment.objects.create(
            asset=wrong_employee,
            employee=other_employee,
            assigned_by=self.hr,
        )

        response = self.client.get(
            reverse('asset_list'),
            {
                'name': 'Laptop',
                'employee': 'sSeT emP',
            },
        )

        self.assertCountEqual(
            response.context['assets'].values_list('pk', flat=True),
            [matching.pk, same_employee_other_status.pk],
        )
        self.assertEqual(response.context['filter_form']['name'].value(), 'Laptop')
        self.assertEqual(
            response.context['filter_form']['employee'].value(),
            'sSeT emP',
        )
        self.assertEqual(
            list(response.context['filter_form'].fields),
            ['name', 'employee'],
        )
        self.assertEqual(
            response.context['filter_form'].fields['employee'].widget.input_type,
            'text',
        )
        self.assertContains(response, 'Filter By')
        self.assertContains(response, 'Clear Filters')
        self.assertContains(response, 'placeholder="Search employee name"')
        self.assertContains(response, 'id="assetFilterModal"')

    def test_asset_list_shows_empty_filter_result(self):
        Asset.objects.create(name='Laptop', category=self.category)
        response = self.client.get(
            reverse('asset_list'),
            {'name': 'Laptop', 'employee': 'No matching employee'},
        )

        self.assertContains(response, 'No assets match these filters.')

    def test_asset_name_filter_includes_available_names_and_clear_resets_results(self):
        laptop = Asset.objects.create(name='Laptop', category=self.category)
        AssetAssignment.objects.create(
            asset=laptop,
            employee=self.employee,
            assigned_by=self.hr,
        )
        Asset.objects.create(name='Desktop', category=self.category)

        filtered_response = self.client.get(
            reverse('asset_list'),
            {'name': 'Laptop', 'employee': 'asset emp'},
        )
        self.assertEqual(
            list(filtered_response.context['assets'].values_list('pk', flat=True)),
            [laptop.pk],
        )
        self.assertIn(
            ('Test equipment', 'Test equipment'),
            filtered_response.context['filter_form'].fields['name'].choices,
        )
        self.assertContains(filtered_response, 'Clear Filters')

        cleared_response = self.client.get(reverse('asset_list'))
        self.assertEqual(cleared_response.context['assets'].count(), 2)
        self.assertFalse(cleared_response.context['filter_form'].has_changed())

    def test_admin_header_orders_add_asset_last_and_hides_maintenance_link(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('asset_list'))
        page = response.content.decode()

        self.assertLess(page.index('Filter By'), page.index('Manage asset names'))
        self.assertLess(page.index('Manage asset names'), page.index('Assignments'))
        self.assertLess(page.index('Assignments'), page.index('＋ Add asset'))
        self.assertNotContains(response, 'Maintenance records')

    def test_asset_employee_search_returns_partial_name_matches(self):
        response = self.client.get(
            reverse('asset_employee_search'),
            {'q': 'ploy'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {'results': [{'id': self.employee.pk, 'name': 'Asset Employee'}]},
        )
        self.assertContains(
            self.client.get(reverse('asset_create')),
            'Search Employee by Name',
        )

    def test_admin_can_create_edit_and_delete_unused_asset_names(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('asset_name_create'),
            {'name': 'Custom Webcam'},
        )
        self.assertRedirects(response, reverse('asset_name_list'))
        category = AssetCategory.objects.get(name='Custom Webcam')
        self.assertIn(
            ('Custom Webcam', 'Custom Webcam'),
            AssetForm().fields['name'].choices,
        )

        asset = Asset.objects.create(
            name=category.name,
            category=category,
        )
        differently_named_asset = Asset.objects.create(
            name='Individual device label',
            category=category,
        )
        response = self.client.post(
            reverse('asset_name_update', args=[category.pk]),
            {'name': 'Office Webcam'},
        )
        self.assertRedirects(response, reverse('asset_name_list'))
        asset.refresh_from_db()
        category.refresh_from_db()
        self.assertEqual(category.name, 'Office Webcam')
        self.assertEqual(asset.name, 'Office Webcam')
        differently_named_asset.refresh_from_db()
        self.assertEqual(differently_named_asset.name, 'Individual device label')

        response = self.client.get(
            reverse('asset_name_delete', args=[category.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse('asset_name_list'))
        self.assertContains(response, 'cannot be deleted because it is used')
        self.assertTrue(AssetCategory.objects.filter(pk=category.pk).exists())
        self.assertTrue(Asset.objects.filter(pk=asset.pk).exists())

        unused_name = AssetCategory.objects.create(name='Unused asset name')
        response = self.client.get(reverse('asset_name_delete', args=[unused_name.pk]))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse('asset_name_delete', args=[unused_name.pk]))
        self.assertRedirects(response, reverse('asset_name_list'))
        self.assertFalse(AssetCategory.objects.filter(pk=unused_name.pk).exists())

    def test_only_admin_can_manage_asset_names(self):
        self.client.force_login(self.hr)
        response = self.client.get(reverse('asset_name_list'))
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            reverse('asset_name_create'),
            {'name': 'HR forbidden name'},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(AssetCategory.objects.filter(name='HR forbidden name').exists())

        self.client.force_login(self.employee_user)
        for route in ['asset_name_list', 'asset_name_create']:
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route)).status_code, 403)

    def test_add_asset_view_contains_searchable_employee_field(self):
        response = self.client.get(reverse('asset_create'))

        self.assertTemplateUsed(response, 'assets/asset_form.html')
        self.assertContains(response, 'Search Employee by Name')
        self.assertContains(response, 'id="id_employee"')
        self.assertContains(response, reverse('asset_employee_search'))
