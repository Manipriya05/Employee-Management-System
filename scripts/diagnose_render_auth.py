import json
import os
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
EXPECTED_DATABASE = "zyntics_preview"
EXPECTED_DATABASE_USER = "zyntics_preview"


def emit(key, value):
    print(f"{key}={value}")


def main():
    if not os.environ.get("DATABASE_URL", "").strip():
        emit("diagnostic_status", "ERROR")
        emit("reason", "DATABASE_URL is not set")
        return 2

    sys.path.insert(0, str(BASE_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

    try:
        import django

        django.setup()

        from django.conf import settings
        from django.db import connection, transaction
        from django.utils.dateparse import parse_datetime

        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
            emit("diagnostic_status", "ERROR")
            emit("reason", "Configured database is not PostgreSQL")
            return 2

        if connection.vendor != "postgresql":
            emit("diagnostic_status", "ERROR")
            emit("reason", "Active database connection is not PostgreSQL")
            return 2

        fixture_path = BASE_DIR / "data_backup.json"
        fixture_available = fixture_path.is_file()
        fixture_users = {}
        fixture_admin = None
        fixture_employees = []
        if fixture_available:
            fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
            fixture_users = {
                entry["pk"]: entry["fields"]
                for entry in fixture
                if entry["model"] == "accounts.user"
            }
            fixture_admin = next(
                fields
                for fields in fixture_users.values()
                if fields.get("username", "").casefold() == "admin"
            )
            fixture_employees = [
                entry["fields"]
                for entry in fixture
                if entry["model"] == "employees.employee"
            ]

        from accounts.models import User
        from employees.models import Employee

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute("SELECT current_database(), current_user")
                database_name, database_user = cursor.fetchone()

            admin = (
                User._base_manager.using("default")
                .filter(
                    username__iexact=(
                        fixture_admin["username"] if fixture_admin else "Admin"
                    )
                )
                .first()
            )

            present_fixture_users = 0
            matching_fixture_hashes = 0
            for fields in fixture_users.values():
                user = (
                    User._base_manager.using("default")
                    .filter(username__iexact=fields["username"])
                    .only("password")
                    .first()
                )
                if user is not None:
                    present_fixture_users += 1
                    if user.password == fields["password"]:
                        matching_fixture_hashes += 1

            present_employee_ids = 0
            correct_employee_links = 0
            for fields in fixture_employees:
                employee = (
                    Employee._base_manager.using("default")
                    .select_related("user")
                    .filter(employee_id__iexact=fields["employee_id"])
                    .first()
                )
                if employee is not None:
                    present_employee_ids += 1
                    user_ref = fields["user"]
                    expected_username = (
                        user_ref[0]
                        if isinstance(user_ref, list)
                        else fixture_users[user_ref]["username"]
                    )
                    if employee.user.username.casefold() == expected_username.casefold():
                        correct_employee_links += 1

            emit("diagnostic_status", "OK")
            emit("database_vendor", connection.vendor)
            emit("database_name", database_name)
            emit("database_user", database_user)
            emit(
                "database_matches_render_yaml",
                database_name == EXPECTED_DATABASE
                and database_user == EXPECTED_DATABASE_USER,
            )
            emit("production_users_total", User._base_manager.using("default").count())
            emit(
                "production_employee_profiles_total",
                Employee._base_manager.using("default").count(),
            )
            emit("admin_exists", admin is not None)
            emit("admin_active", admin.is_active if admin is not None else "NOT_FOUND")
            emit(
                "admin_is_superuser",
                admin.is_superuser if admin is not None else "NOT_FOUND",
            )
            emit("fixture_available_in_deployment", fixture_available)
            emit(
                "admin_hash_matches_fixture",
                admin.password == fixture_admin["password"]
                if admin is not None and fixture_admin is not None
                else "UNAVAILABLE_FIXTURE_NOT_DEPLOYED",
            )
            emit(
                "fixture_admin_joined_date_matches",
                admin.date_joined == parse_datetime(fixture_admin["date_joined"])
                if admin is not None and fixture_admin is not None
                else "UNAVAILABLE_FIXTURE_NOT_DEPLOYED",
            )
            emit(
                "fixture_users_expected",
                len(fixture_users) if fixture_available else "UNAVAILABLE",
            )
            emit(
                "fixture_users_present",
                present_fixture_users if fixture_available else "UNAVAILABLE",
            )
            emit(
                "fixture_user_hashes_matching",
                matching_fixture_hashes if fixture_available else "UNAVAILABLE",
            )
            emit(
                "fixture_employee_ids_expected",
                len(fixture_employees) if fixture_available else "UNAVAILABLE",
            )
            emit(
                "fixture_employee_ids_present",
                present_employee_ids if fixture_available else "UNAVAILABLE",
            )
            emit(
                "employee_user_links_matching",
                correct_employee_links if fixture_available else "UNAVAILABLE",
            )
            emit(
                "fixture_import_would_skip_admin_if_run_now",
                admin is not None,
            )
            if not fixture_available:
                inference = "UNAVAILABLE_FIXTURE_NOT_DEPLOYED"
            elif admin is None:
                inference = "ADMIN_MISSING"
            elif admin.password != fixture_admin["password"]:
                inference = "HASH_DIFFERS; PRIOR_SKIP_OR_LATER_PASSWORD_CHANGE_POSSIBLE"
            else:
                inference = "HASH_MATCHES; HISTORICAL_SKIP_NOT_DETERMINABLE"
            emit("historical_admin_import_inference", inference)

        return 0
    except Exception as error:
        emit("diagnostic_status", "ERROR")
        emit("error_type", type(error).__name__)
        emit("reason", "Diagnostic could not complete; review Render Shell logs")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
