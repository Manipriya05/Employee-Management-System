from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='registration/login.html',
            authentication_form=views.EmployeeAuthenticationForm,
        ),
        name='login',
    ),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('password-change/', views.AccountPasswordChangeView.as_view(), name='password_change'),
    path('admin-settings/', views.admin_account_settings, name='admin_account_settings'),
]