import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import LeaveRequest


ACCRUAL_START_DATE = date(2026, 12, 1)
MONTHLY_ENTITLEMENTS = {
    'CL': Decimal('0.5'),
    'SL': Decimal('0.5'),
    'WFH': Decimal('1.0'),
}
MONTHLY_ACCRUAL_CODES = frozenset(MONTHLY_ENTITLEMENTS)
ACTIVE_STATUSES = (LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED)


def _accrual_start(employee):
    start = ACCRUAL_START_DATE
    if employee.joined_on:
        joining_month = date(employee.joined_on.year, employee.joined_on.month, 1)
        start = max(start, joining_month)
    return start


def _month_start(value):
    return date(value.year, value.month, 1)


def _month_end(value):
    return date(value.year, value.month, calendar.monthrange(value.year, value.month)[1])


def _months_between(start, end):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1


def _add_request_usage(usage, request_start, request_end, duration, first_day, last_day):
    start = max(request_start, first_day)
    end = min(request_end, last_day)
    if start > end:
        return
    if duration == LeaveRequest.Duration.HALF_DAY:
        key = (start.year, start.month)
        usage[key] = usage.get(key, Decimal('0')) + Decimal('0.5')
        return
    current = start
    while current <= end:
        key = (current.year, current.month)
        usage[key] = usage.get(key, Decimal('0')) + Decimal('1')
        current += timedelta(days=1)


def _used_by_month(employee, leave_type, first_day, last_day, exclude_request_id=None):
    requests = LeaveRequest.objects.filter(
        employee=employee,
        leave_type=leave_type,
        status__in=ACTIVE_STATUSES,
        start_date__lte=last_day,
        end_date__gte=first_day,
    )
    if exclude_request_id is not None:
        requests = requests.exclude(pk=exclude_request_id)
    usage = {}
    for leave in requests:
        _add_request_usage(
            usage,
            leave.start_date,
            leave.end_date,
            leave.duration,
            first_day,
            last_day,
        )
    return usage


def leave_summary(employee, leave_type, today=None):
    today = today or timezone.localdate()
    if leave_type.code not in MONTHLY_ACCRUAL_CODES:
        requests = LeaveRequest.objects.filter(
            employee=employee,
            leave_type=leave_type,
            status__in=ACTIVE_STATUSES,
            start_date__year=today.year,
        )
        used = sum((Decimal(leave.days) for leave in requests), Decimal('0'))
        total = leave_type.annual_days
        return {'total': total, 'left': max(Decimal('0'), total - used)}

    start = _accrual_start(employee)
    end = _month_end(today)
    if end < start:
        return {'total': Decimal('0'), 'left': Decimal('0')}

    usage = _used_by_month(employee, leave_type, start, end)
    rate = MONTHLY_ENTITLEMENTS[leave_type.code]
    months = list(_months_between(start, end))
    total = rate * len(months)
    used = sum(usage.values(), Decimal('0'))
    return {'total': total, 'left': max(Decimal('0'), total - used)}


def leave_request_fits(employee, leave_type, start_date, end_date, duration, exclude_request_id=None):
    if leave_type.code not in MONTHLY_ACCRUAL_CODES:
        return True, None, None

    accrual_start = _accrual_start(employee)
    if end_date < accrual_start:
        return True, None, None

    existing_requests = LeaveRequest.objects.filter(
        employee=employee,
        leave_type=leave_type,
        status__in=ACTIVE_STATUSES,
        end_date__gte=accrual_start,
    )
    if exclude_request_id is not None:
        existing_requests = existing_requests.exclude(pk=exclude_request_id)
    last_existing_date = existing_requests.order_by('-end_date').values_list('end_date', flat=True).first()
    period_end = _month_end(max(end_date, last_existing_date or end_date))
    existing_usage = _used_by_month(
        employee,
        leave_type,
        accrual_start,
        period_end,
        exclude_request_id=exclude_request_id,
    )
    requested_usage = {}
    _add_request_usage(
        requested_usage,
        start_date,
        end_date,
        duration,
        accrual_start,
        period_end,
    )

    rate = MONTHLY_ENTITLEMENTS[leave_type.code]
    accrued = Decimal('0')
    existing_used = Decimal('0')
    requested_used = Decimal('0')
    for year, month in _months_between(_month_start(accrual_start), period_end):
        accrued += rate
        existing_used += existing_usage.get((year, month), Decimal('0'))
        available = max(Decimal('0'), accrued - existing_used - requested_used)
        requested_this_month = requested_usage.get((year, month), Decimal('0'))
        if existing_used + requested_used + requested_this_month > accrued:
            return False, available, date(year, month, 1)
        requested_used += requested_this_month
    return True, None, None
