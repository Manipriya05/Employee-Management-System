from django import forms

from .models import Department, Designation


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ['name', 'code', 'description']


class DesignationForm(forms.ModelForm):
    class Meta:
        model = Designation
        fields = ['department', 'name', 'description']
        labels = {'department': 'Department', 'name': 'Role'}