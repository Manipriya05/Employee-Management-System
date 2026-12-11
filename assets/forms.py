from decimal import Decimal

from django import forms
from django.utils import timezone

from employees.models import Employee
from .models import Asset, AssetAssignment, AssetCategory, AssetMaintenance


class AssetForm(forms.ModelForm):
    EQUIPMENT_OPTIONS = (
        ('Laptop', 'Laptop'),
        ('Desktop', 'Desktop'),
        ('Monitor', 'Monitor'),
        ('Mouse', 'Mouse'),
        ('Keyboard', 'Keyboard'),
        ('Headset', 'Headset'),
        ('Printer', 'Printer'),
        ('Webcam', 'Webcam'),
        ('UPS', 'UPS'),
        ('Docking Station', 'Docking Station'),
        ('Other', 'Other'),
    )

    name = forms.ChoiceField(choices=EQUIPMENT_OPTIONS, label='Asset name')
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.select_related('user').all(),
        required=True,
        label='Employee name',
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
        if self.instance and self.instance.pk and not any(
            value == self.instance.name for value, _ in self.fields['name'].choices
        ):
            self.fields['name'].choices = (
                *self.fields['name'].choices,
                (self.instance.name, self.instance.name),
            )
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

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('employee') and not cleaned_data.get('handover_date'):
            self.add_error('handover_date', 'Enter the handover date for the selected employee.')
        return cleaned_data

    def save(self, commit=True):
        asset = super().save(commit=False)
        if not asset.pk:
            asset.category, _ = AssetCategory.objects.get_or_create(name=asset.name)
        if commit:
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