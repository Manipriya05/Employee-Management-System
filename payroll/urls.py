from django.urls import path

from . import views

urlpatterns = [
    path('', views.payroll_list, name='payroll_list'),
    path('process/', views.payroll_create, name='payroll_create'),
    path('preview/', views.payroll_preview, name='payroll_preview'),
    path('salary-structure/', views.salary_structure, name='salary_structure'),
    path('<int:pk>/paid/', views.payroll_mark_paid, name='payroll_mark_paid'),
    path('<int:pk>/payslip/', views.payslip_download, name='payslip_download'),
]