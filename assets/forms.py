from decimal import Decimal

from django import forms
from django.db import transaction
from django.utils import timezone

from employees.models import Employee
from .models import Asset, AssetAssignment, AssetCategory, AssetMaintenance


class AssetFilterForm(forms.Form):
    name = forms.ChoiceField(
        required=False,
        choices=[],
        label='Asset name',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.none(),
        required=False,
        empty_label='All employees',
        label='Employee name',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    condition = forms.ChoiceField(
        required=False,
        choices=[('', 'All statuses')] + list(Asset.Condition.choices),
        label='Status',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        names = Asset.objects.order_by('name').values_list('name', flat=True).distinct()
        self.fields['name'].choices = [('', 'All asset names')] + [
            (name, name) for name in names
        ]
        employees = Employee.objects.select_related('user').order_by(
            'user__first_name',
            'user__last_name',
        )
        if user and not user.is_admin_or_hr:
            employees = employees.filter(user=user)
        self.fields['employee'].queryset = employees
        self.fields['employee'].label_from_instance = (
            lambda employee: employee.user.get_full_name() or employee.user.username
        )


class AssetCategoryForm(forms.ModelForm):
    class Meta:
        model = AssetCategory
        fields = ['name']
        labels = {'name': 'Asset name'}
        widgets = {'name': forms.TextInput(attrs={'class': 'form-control'})}

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        duplicates = AssetCategory.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError('An asset name with this spelling already exists.')
        return name

    @transaction.atomic
    def save(self, commit=True):
        previous_name = self.initial.get('name')
        category = super().save(commit=False)
        if commit:
            category.save()
            if previous_name and previous_name != category.name:
                Asset.objects.filter(
                    category=category,
                    name=previous_name,
                ).update(name=category.name)
        return category


class AssetForm(forms.ModelForm):
    name = forms.ChoiceField(
        choices=[],
        label='Asset name',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.select_related('user').all(),
        required=True,
        label='Employee name',
        widget=forms.HiddenInput(attrs={'class': 'd-none'}),
    )
    handover_date = forms.DateField(
        required=True,
        label='Handover date',
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    class Meta:
        model = Asset
        fields = ['name', 'description', 'condition']
        labels = {
            'condition': 'Status',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        asset_names = set(
            AssetCategory.objects.order_by('name').values_list('name', flat=True)
        )
        asset_names.update(
            Asset.objects.order_by('name').values_list('name', flat=True).distinct()
        )
        if self.instance and self.instance.pk:
            asset_names.add(self.instance.name)
        self.fields['name'].choices = [
            (name, name) for name in sorted(asset_names, key=str.casefold)
        ]
        active_assignment = None
        if self.instance and self.instance.pk:
            self.fields['employee'].required = False
            self.fields['handover_date'].required = False
            self.fields['employee'].empty_label = 'Unassigned'
            active_assignment = self.instance.assignments.filter(
                returned_at__isnull=True,
            ).select_related('employee__user').first()
        if active_assignment:
            self.fields['employee'].initial = active_assignment.employee_id
            self.fields['handover_date'].initial = (
                active_assignment.handover_date or active_assignment.assigned_at.date()
            )
        elif not (self.instance and self.instance.pk):
            self.fields['handover_date'].initial = timezone.localdate()
        self.order_fields(['name', 'employee', 'handover_date', 'description', 'condition'])
        selected_employee_id = (
            self.data.get(self.add_prefix('employee'))
            if self.is_bound
            else self.initial.get('employee', self.fields['employee'].initial)
        )
        selected_employee = None
        if selected_employee_id:
            selected_employee = self.fields['employee'].queryset.filter(
                pk=getattr(selected_employee_id, 'pk', selected_employee_id),
            ).first()
        self.employee_display_value = (
            selected_employee.user.get_full_name() or selected_employee.user.username
            if selected_employee
            else ''
        )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('employee') and not cleaned_data.get('handover_date'):
            self.add_error('handover_date', 'Enter the handover date for the selected employee.')
        return cleaned_data

    def save(self, commit=True):
        asset = super().save(commit=False)
        asset.name = self.cleaned_data['name']
        if commit:
            asset.category, _ = AssetCategory.objects.get_or_create(name=asset.name)
            asset.save()
            self.save_m2m()
        return asset


class AssetAssignmentForm(forms.ModelForm):
    handover_date = forms.DateField(
        required=True,
        label='Handover date',
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    class Meta:
        model = AssetAssignment
        fields = ['asset', 'employee', 'handover_date', 'notes']
        labels = {'asset': 'Asset', 'employee': 'Employee', 'notes': 'Assignment notes'}

    def clean_asset(self):
        asset = self.cleaned_data['asset']
        if not asset.is_available:
            raise forms.ValidationError('This asset is not available for assignment.')
        return asset


class AssetMaintenanceForm(forms.ModelForm):
    cost = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0'),
    )

    class Meta:
        model = AssetMaintenance
        fields = ['asset', 'description', 'cost', 'completed_at']
        labels = {'asset': 'Asset', 'description': 'Repair or service details', 'cost': 'Maintenance cost (₹)', 'completed_at': 'Completion date'}
        widgets = {'completed_at': forms.DateTimeInput(attrs={'type': 'datetime-local'})}