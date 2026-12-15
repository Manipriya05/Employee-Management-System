from django import forms

from .models import LeaveRequest, LeaveType
from .utils import MONTHLY_ACCRUAL_CODES


class LeaveTypeChoiceField(forms.ModelChoiceField):
    STANDARD_DURATIONS = {
        'CL': '0.5 day',
        'SL': '0.5 day',
        'WFH': '1 day',
    }

    def label_from_instance(self, obj):
        duration = self.STANDARD_DURATIONS.get(obj.code)
        if duration:
            return f'{obj.name} ({obj.code}) - standard {duration}'
        return obj.name


class LeaveRequestForm(forms.ModelForm):
    leave_type = LeaveTypeChoiceField(queryset=LeaveType.objects.all())
    duration = forms.ChoiceField(
        choices=LeaveRequest.Duration.choices,
        label='Duration',
        initial=LeaveRequest.Duration.FULL_DAY,
    )

    class Meta:
        model = LeaveRequest
        fields = ['leave_type', 'start_date', 'end_date', 'duration', 'reason']
        labels = {
            'leave_type': 'Leave type',
            'start_date': 'Start date',
            'end_date': 'End date',
            'reason': 'Reason for leave',
        }
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        self.employee = kwargs.pop('employee', None)
        super().__init__(*args, **kwargs)
        self.fields['leave_type'].queryset = self.fields['leave_type'].queryset.filter(
            code__in=MONTHLY_ACCRUAL_CODES
        )

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_date')
        end = cleaned.get('end_date')
        leave_type = cleaned.get('leave_type')
        duration = cleaned.get('duration')
        if start and end and end < start:
            self.add_error('end_date', 'End date must be on or after the start date.')
        if (
            duration == LeaveRequest.Duration.HALF_DAY
            and start
            and end
            and start != end
        ):
            self.add_error('end_date', 'Half-day leave can only be requested for a single date.')
        return cleaned


class LeaveSummaryFilterForm(forms.Form):
    month = forms.DateField(
        required=False,
        input_formats=['%Y-%m'],
        label='Month',
        widget=forms.DateInput(
            format='%Y-%m',
            attrs={'class': 'form-control', 'type': 'month'},
        ),
    )