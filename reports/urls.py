from django.urls import path

from .views import employee_list_report, export_report, leave_request_report

urlpatterns = [
    path('employees/', employee_list_report, name='employee_list_report'),
    path('leaves/', leave_request_report, name='leave_request_report'),
    path('<str:report_type>/<int:record_id>.csv', export_report, name='export_report_record'),
    path('<str:report_type>.csv', export_report, name='export_report'),
]