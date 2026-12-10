from decimal import Decimal

from django import forms
from django.utils import timezone

from employees.models import Employee
from .models import Asset, AssetAssignment, AssetMaintenance


class AssetForm(forms.ModelForm):
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.select_related('user').all(),
        required=False,
        label='Employee name',
    )
    handover_date = forms.DateField(
        required=False,
        label='Handover date',
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    class Meta:
        model = Asset
        fields = ['name', 'category', 'description', 'condition']
        labels = {
            'name': 'Asset name',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_assignment = None
        if self.instance and self.instance.pk:
            active_assignment = self.instance.assignments.filter(
                returned_at__isnull=True,
            ).select_related('employee__user').first()
        if active_assignment:
            self.fields['employee'].initial = active_assignment.employee_id
            self.fields['employee'].required = True
            self.fields['handover_date'].initial = (
                active_assignment.handover_date or active_assignment.assigned_at.date()
            )
        else:
            self.fields['handover_date'].initial = timezone.localdate()
        self.order_fields(['name', 'category', 'description', 'condition', 'employee', 'handover_date'])

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('employee') and not cleaned_data.get('handover_date'):
            self.add_error('handover_date', 'Enter the handover date for the selected employee.')
        return cleaned_data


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