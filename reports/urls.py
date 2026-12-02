from django.urls import path

from .views import export_report

urlpatterns = [path('<str:report_type>.csv', export_report, name='export_report')]