from django.test import TestCase

from .models import Department, Designation


class DefaultDepartmentDataTests(TestCase):
    def test_default_departments_and_designations_are_seeded(self):
        self.assertSetEqual(
            set(Designation.objects.values_list('name', flat=True)),
            {
                'Web Developer',
                'Software Developer',
                'Software Engineer',
                'Business Analyst',
                'Software Testing',
            },
        )

    def test_designations_are_attached_to_their_own_department(self):
        self.assertSetEqual(
            set(Designation.objects.values_list('name', flat=True)),
            {
                'Web Developer',
                'Software Developer',
                'Software Engineer',
                'Business Analyst',
                'Software Testing',
            },
        )
