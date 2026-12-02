from .models import LeaveType
from .utils import MONTHLY_ACCRUAL_CODES, leave_summary


def balances_for_year(employee, year, today=None):
    balances = []
    for leave_type in LeaveType.objects.filter(code__in=MONTHLY_ACCRUAL_CODES).order_by('name'):
        summary = leave_summary(employee, leave_type, today=today)
        balances.append({
            'leave_type': leave_type,
            'remaining_days': summary['left'],
            'total_days': summary['total'],
        })
    return balances