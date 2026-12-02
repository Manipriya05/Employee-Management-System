import calendar

from django import forms

from .models import LeaveRequest
from .utils import MONTHLY_ACCRUAL_CODES, leave_request_fits


class LeaveRequestForm(forms.ModelForm):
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
        if (
            self.employee
            and leave_type
            and leave_type.code in MONTHLY_ACCRUAL_CODES
            and start
            and end
            and duration
            and end >= start
            and (duration != LeaveRequest.Duration.HALF_DAY or start == end)
        ):
            fits, available, month = leave_request_fits(
                self.employee,
                leave_type,
                start,
                end,
                duration,
            )
            if not fits:
                month_name = calendar.month_name[month.month]
                self.add_error(
                    'end_date',
                    f'This request exceeds your {leave_type.name} balance for '
                    f'{month_name} {month.year}. You have {available:.1f} day(s) available.',
                )
        return cleaned