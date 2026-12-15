from decimal import Decimal

from django.utils import timezone

from employees.models import Employee
from .models import LeaveType
from .utils import (
    CL_SL_CODES,
    MONTHLY_ACCRUAL_CODES,
    MONTHLY_CL_SL_ALLOWANCE,
    approved_monthly_leave_totals,
    leave_summary,
)


def balances_for_year(employee, year, today=None):
    today = today or timezone.localdate()
    cl_sl_summary = leave_summary(
        employee,
        LeaveType.objects.get(code='CL'),
        today=today,
    )
    balances = []
    balances.append({
        'name': 'CL + SL',
        'remaining_days': cl_sl_summary['left'],
        'total_days': cl_sl_summary['total'],
    })
    for leave_type in LeaveType.objects.filter(
        code__in=MONTHLY_ACCRUAL_CODES - CL_SL_CODES
    ).order_by('name'):
        summary = leave_summary(employee, leave_type, today=today)
        balances.append({
            'name': leave_type.name,
            'leave_type': leave_type,
            'remaining_days': summary['left'],
            'total_days': summary['total'],
        })
    return balances


def monthly_leave_summaries(year, month):
    employees = list(
        Employee.objects.select_related('user').order_by('employee_id')
    )
    totals = approved_monthly_leave_totals(
        [employee.pk for employee in employees],
        year,
        month,
    )
    summaries = []
    for employee in employees:
        employee_totals = totals[employee.pk]
        cl_days = employee_totals['CL']
        sl_days = employee_totals['SL']
        combined_days = cl_days + sl_days
        summaries.append({
            'employee': employee,
            'cl_days': cl_days,
            'sl_days': sl_days,
            'cl_sl_days': combined_days,
            'wfh_days': employee_totals['WFH'],
            'allowed_days': MONTHLY_CL_SL_ALLOWANCE,
            'remaining_days': max(
                Decimal('0'),
                MONTHLY_CL_SL_ALLOWANCE - combined_days,
            ),
            'lop_days': max(
                Decimal('0'),
                combined_days - MONTHLY_CL_SL_ALLOWANCE,
            ),
        })
    return summaries