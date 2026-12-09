from django.urls import path

from . import views


urlpatterns = [
    path('', views.department_list, name='department_list'),
    path('add/', views.department_create, name='department_create'),
    path('<int:pk>/edit/', views.department_update, name='department_update'),
    path('<int:pk>/delete/', views.department_delete, name='department_delete'),
    path('designations/add/', views.designation_create, name='designation_create'),
    path(
        'designations/<int:pk>/edit/',
        views.designation_update,
        name='designation_update',
    ),
    path(
        'designations/<int:pk>/delete/',
        views.designation_delete,
        name='designation_delete',
    ),
]
