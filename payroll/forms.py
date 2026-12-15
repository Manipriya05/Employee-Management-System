from decimal import Decimal

from django import forms

from employees.models import Employee
from .models import Payroll, SalaryStructure


class PayrollFilterForm(forms.Form):
    month = forms.DateField(
        required=False,
        input_formats=['%Y-%m'],
        label='Month',
        widget=forms.DateInput(
            format='%Y-%m',
            attrs={'class': 'form-control', 'type': 'month'},
        ),
    )
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.none(),
        required=False,
        empty_label='All employees',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    status = forms.ChoiceField(
        required=False,
        choices=[('', 'All statuses')] + list(Payroll.Status.choices),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        employees = Employee.objects.select_related('user').order_by('employee_id')
        if user and not user.is_admin_or_hr:
            employees = employees.filter(user=user)
        self.fields['employee'].queryset = employees


class SalaryStructureForm(forms.ModelForm):
    basic = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0'),
    )
    other_deductions = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0'),
    )

    class Meta:
        model = SalaryStructure
        fields = ['employee', 'basic', 'other_deductions']
        labels = {
            'basic': 'Basic salary (₹)',
            'other_deductions': 'Other deductions (₹)',
        }

    def clean(self):
        cleaned_data = super().clean()
        basic = cleaned_data.get('basic')
        deductions = cleaned_data.get('other_deductions')
        if basic is not None and deductions is not None and deductions > basic:
            self.add_error(
                'other_deductions',
                'Deductions cannot exceed the basic salary.',
            )
        return cleaned_data


class PayrollForm(forms.ModelForm):
    basic = forms.DecimalField(
        label='Basic salary (₹)',
        max_digits=12,
        decimal_places=2,
        min_value=0,
        required=False,
        widget=forms.TextInput(),
    )
    other_deductions = forms.DecimalField(
        label='Other deductions (₹)',
        max_digits=12,
        decimal_places=2,
        min_value=0,
        initial=Decimal('0.00'),
        required=False,
        widget=forms.TextInput(),
    )

    class Meta:
        model = Payroll
        fields = ['employee', 'basic', 'other_deductions', 'period_date']
        labels = {'period_date': 'Date'}
        widgets = {
            'period_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, include_salary_fields=False, **kwargs):
        self.include_salary_fields = include_salary_fields
        super().__init__(*args, **kwargs)
        self.fields['period_date'].required = True
        self.fields['period_date'].input_formats = ['%Y-%m', '%Y-%m-%d']
        self.fields['period_date'].widget = forms.DateInput(
            format='%Y-%m',
            attrs={'class': 'form-control', 'type': 'month'},
        )
        self.fields['period_date'].label = 'Salary month'
        self.fields['period_date'].help_text = 'Select the month for this salary record.'
        if self.include_salary_fields:
            self.fields['basic'].required = True
        else:
            self.fields.pop('basic')
            self.fields.pop('other_deductions')

    def clean(self):
        cleaned_data = super().clean()
        period_date = cleaned_data.get('period_date')
        if period_date:
            cleaned_data['year'] = period_date.year
            cleaned_data['month'] = period_date.month
            self.instance.year = period_date.year
            self.instance.month = period_date.month
            employee = cleaned_data.get('employee')
            if employee and Payroll.objects.filter(
                employee=employee,
                year=period_date.year,
                month=period_date.month,
            ).exclude(pk=self.instance.pk).exists():
                self.add_error('period_date', 'A salary record already exists for this employee and month.')
        if self.include_salary_fields:
            basic = cleaned_data.get('basic')
            deductions = cleaned_data.get('other_deductions')
            if basic is not None and deductions is not None and deductions > basic:
                self.add_error(
                    'other_deductions',
                    'Deductions cannot exceed the basic salary.',
                )
        return cleaned_data

    def clean_employee(self):
        employee = self.cleaned_data['employee']
        if not self.include_salary_fields and not hasattr(employee, 'salary_structure'):
            raise forms.ValidationError('Add a salary structure before processing payroll.')
        return employee

    def save(self, commit=True):
        payroll = super().save(commit=False)
        payroll.year = self.cleaned_data['period_date'].year
        payroll.month = self.cleaned_data['period_date'].month
        if self.include_salary_fields:
            SalaryStructure.objects.update_or_create(
                employee=payroll.employee,
                defaults={
                    'basic': self.cleaned_data['basic'],
                    'other_deductions': self.cleaned_data.get('other_deductions') or Decimal('0.00'),
                },
            )
        if commit:
            payroll.save()
            self.save_m2m()
        return payroll