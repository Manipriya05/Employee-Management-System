from django.urls import path

from . import views

urlpatterns = [
    path('', views.leave_list, name='leave_list'),
    path('calendar/', views.leave_calendar, name='leave_calendar'),
    path('apply/', views.leave_apply, name='leave_apply'),
    path('<int:pk>/review/<str:decision>/', views.leave_review, name='leave_review'),
    path('<int:pk>/withdraw/', views.leave_delete, name='leave_delete'),
]