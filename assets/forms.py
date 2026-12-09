from decimal import Decimal

from django import forms

from employees.models import Employee
from .models import Asset, AssetAssignment, AssetMaintenance


class AssetForm(forms.ModelForm):
    purchase_cost = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0'),
        label='Purchase cost (₹)',
    )

    class Meta:
        model = Asset
        fields = ['name', 'category', 'description', 'purchase_date', 'purchase_cost', 'condition']
        labels = {
            'name': 'Asset name',
            'purchase_date': 'Purchase date',
            'purchase_cost': 'Purchase cost (₹)',
        }
        widgets = {'purchase_date': forms.DateInput(attrs={'type': 'date'})}


class AssetAssignmentForm(forms.ModelForm):
    class Meta:
        model = AssetAssignment
        fields = ['asset', 'employee', 'notes']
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