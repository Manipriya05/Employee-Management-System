from django.urls import path

from . import views

urlpatterns = [
    path('', views.asset_list, name='asset_list'),
    path('employees/search/', views.asset_employee_search, name='asset_employee_search'),
    path('names/', views.asset_name_list, name='asset_name_list'),
    path('names/add/', views.asset_name_create, name='asset_name_create'),
    path('names/<int:pk>/edit/', views.asset_name_update, name='asset_name_update'),
    path('names/<int:pk>/delete/', views.asset_name_delete, name='asset_name_delete'),
    path('add/', views.asset_create, name='asset_create'),
    path('<int:pk>/edit/', views.asset_update, name='asset_update'),
    path('<int:pk>/delete/', views.asset_delete, name='asset_delete'),
    path('assignments/', views.assignment_list, name='assignment_list'),
    path('assignments/add/', views.assignment_create, name='assignment_create'),
    path('assignments/<int:pk>/return/', views.assignment_return, name='assignment_return'),
    path('maintenance/add/', views.maintenance_create, name='maintenance_create'),
    path('maintenance/', views.maintenance_list, name='maintenance_list'),
]