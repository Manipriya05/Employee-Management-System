import argparse
import copy
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_ALIAS = "default"
SEED_LABELS = {
    "departments.department",
    "departments.designation",
    "leaves.leavetype",
}

sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.apps import apps
from django.core import serializers
from django.core.management import call_command
from django.db import connection, transaction
from django.db.models import Max, UniqueConstraint


class ImportConflict(Exception):
    pass


def normalized(value):
    if isinstance(value, str):
        return value.casefold()
    if isinstance(value, list):
        return tuple(normalized(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, normalized(item)) for key, item in value.items()))
    return value


def unique_field_groups(model):
    groups = []
    for field in model._meta.concrete_fields:
        if field.unique and not field.primary_key:
            groups.append((field.name,))
    for group in model._meta.unique_together:
        groups.append(tuple(group))
    for constraint in model._meta.constraints:
        if (
            isinstance(constraint, UniqueConstraint)
            and constraint.fields
            and constraint.condition is None
        ):
            groups.append(tuple(constraint.fields))
    return list(dict.fromkeys(groups))


def fixture_fields(entry):
    return entry["fields"]


def validate_fixture(fixture):
    by_label = defaultdict(list)
    for entry in fixture:
        by_label[entry["model"]].append(entry)

    for label, entries in by_label.items():
        model = apps.get_model(label)
        pks = [entry["pk"] for entry in entries]
        if len(pks) != len(set(pks)):
            raise ImportConflict(f"Fixture has duplicate primary keys in {label}.")
        for field_group in unique_field_groups(model):
            seen = {}
            for entry in entries:
                values = tuple(
                    normalized(fixture_fields(entry).get(field_name))
                    for field_name in field_group
                )
                if any(value is None for value in values):
                    continue
                if values in seen:
                    raise ImportConflict(
                        f"Fixture duplicate in {label} for unique fields "
                        f"{field_group}, object PKs {seen[values]} and {entry['pk']}."
                    )
                seen[values] = entry["pk"]

    user_model = apps.get_model("accounts.user")
    valid_roles = {value for value, _ in user_model.Role.choices}
    fixture_users = by_label.get("accounts.user", [])
    usernames = {}
    user_pk_to_name = {}
    for entry in fixture_users:
        fields = fixture_fields(entry)
        username = fields.get("username", "")
        role = fields.get("role")
        key = username.casefold()
        if key in usernames:
            raise ImportConflict(
                f"Fixture has case-insensitive duplicate usernames at PKs "
                f"{usernames[key]} and {entry['pk']}."
            )
        usernames[key] = entry["pk"]
        user_pk_to_name[entry["pk"]] = username
        if role not in valid_roles:
            raise ImportConflict(
                f"Fixture user PK {entry['pk']} has an unsupported role."
            )

    fixture_employees = by_label.get("employees.employee", [])
    employee_ids = {}
    for entry in fixture_employees:
        fields = fixture_fields(entry)
        employee_id = fields.get("employee_id", "")
        key = employee_id.casefold()
        if key in employee_ids:
            raise ImportConflict(
                f"Fixture has case-insensitive duplicate employee IDs at PKs "
                f"{employee_ids[key]} and {entry['pk']}."
            )
        employee_ids[key] = entry["pk"]

        user_ref = fields.get("user")
        if isinstance(user_ref, list) and len(user_ref) == 1:
            user_key = str(user_ref[0]).casefold()
            if user_key not in usernames:
                raise ImportConflict(
                    f"Employee PK {entry['pk']} refers to a missing fixture user."
                )
        elif user_ref not in user_pk_to_name:
            raise ImportConflict(
                f"Employee PK {entry['pk']} refers to a missing fixture user."
            )

    return by_label


def database_identity():
    if connection.vendor != "postgresql":
        raise ImportConflict("The configured database is not PostgreSQL.")

    connection.ensure_connection()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_database(), current_user, current_setting('port'), "
            "current_setting('server_version')"
        )
        return cursor.fetchone()


def make_seed_map(label, key_fields, entries):
    model = apps.get_model(label)
    target_rows = list(model._base_manager.using(DB_ALIAS).all())
    mapping = {}
    new_entries = []

    for entry in entries:
        source_fields = fixture_fields(entry)
        source_key = tuple(
            normalized(source_fields.get(field_name)) for field_name in key_fields
        )
        exact_matches = []
        overlapping_matches = []

        for row in target_rows:
            target_key = tuple(
                normalized(getattr(row, field_name)) for field_name in key_fields
            )
            if target_key == source_key:
                exact_matches.append(row)
            elif any(left == right for left, right in zip(target_key, source_key)):
                overlapping_matches.append(row)

        if len(exact_matches) > 1:
            raise ImportConflict(
                f"PostgreSQL has multiple {label} rows matching one fixture key."
            )
        if exact_matches:
            mapping[entry["pk"]] = exact_matches[0].pk
        elif overlapping_matches:
            raise ImportConflict(
                f"PostgreSQL has a partial natural-key conflict in {label} "
                f"for fixture PK {entry['pk']}."
            )
        else:
            new_entries.append(entry)

    return mapping, new_entries, len(target_rows)


def check_designation_department_conflicts(
    by_label, department_map, designation_map, new_departments
):
    new_department_pks = {entry["pk"] for entry in new_departments}
    Designation = apps.get_model("departments.designation")
    for entry in by_label.get("departments.designation", []):
        target_pk = designation_map.get(entry["pk"])
        if target_pk is None:
            continue

        source_department_pk = fixture_fields(entry).get("department")
        target_department_pk = department_map.get(source_department_pk)
        if target_department_pk is None and source_department_pk not in new_department_pks:
            raise ImportConflict(
                f"Designation fixture PK {entry['pk']} has no department mapping."
            )

        target = Designation._base_manager.using(DB_ALIAS).get(pk=target_pk)
        if target_department_pk != target.department_id:
            raise ImportConflict(
                f"Designation {target.name!r} maps to PostgreSQL PK {target_pk}, "
                f"whose department PK is {target.department_id}; its fixture "
                "department does not map to that row. Existing designations "
                "will not be changed."
            )


def check_user_and_employee_conflicts(by_label):
    User = apps.get_model("accounts.user")
    Employee = apps.get_model("employees.employee")
    fixture_users = by_label.get("accounts.user", [])
    fixture_employees = by_label.get("employees.employee", [])

    source_user_pks = {entry["pk"] for entry in fixture_users}
    source_usernames = {
        fixture_fields(entry)["username"].casefold() for entry in fixture_users
    }
    existing_users = list(User._base_manager.using(DB_ALIAS).all())
    for user in existing_users:
        if user.pk in source_user_pks or user.username.casefold() in source_usernames:
            raise ImportConflict(
                "An existing PostgreSQL account conflicts by primary key "
                "or case-insensitive username; no account will be overwritten."
            )

    source_employee_pks = {entry["pk"] for entry in fixture_employees}
    source_employee_ids = {
        fixture_fields(entry)["employee_id"].casefold()
        for entry in fixture_employees
    }
    source_employee_usernames = {
        str(fixture_fields(entry)["user"][0]).casefold()
        for entry in fixture_employees
        if isinstance(fixture_fields(entry)["user"], list)
    }
    existing_employees = list(
        Employee._base_manager.using(DB_ALIAS).select_related("user")
    )
    for employee in existing_employees:
        if (
            employee.pk in source_employee_pks
            or employee.employee_id.casefold() in source_employee_ids
            or employee.user.username.casefold() in source_employee_usernames
        ):
            raise ImportConflict(
                "An existing PostgreSQL employee conflicts by primary key, "
                "employee ID, or account; no employee will be overwritten."
            )


def check_non_seed_tables(by_label):
    for label in by_label:
        if label in SEED_LABELS or label in {
            "accounts.user",
            "employees.employee",
        }:
            continue
        model = apps.get_model(label)
        if model._base_manager.using(DB_ALIAS).exists():
            raise ImportConflict(
                f"PostgreSQL table {label} already contains rows; refusing "
                "to merge or overwrite them automatically."
            )


def snapshot_seed_rows():
    snapshots = {}
    for label in SEED_LABELS:
        model = apps.get_model(label)
        rows = {}
        for instance in model._base_manager.using(DB_ALIAS).all():
            values = {
                field.attname: getattr(instance, field.attname)
                for field in model._meta.concrete_fields
            }
            for field in model._meta.many_to_many:
                values[field.name] = tuple(
                    sorted(
                        getattr(instance, field.name)
                        .using(DB_ALIAS)
                        .values_list("pk", flat=True)
                    )
                )
            rows[instance.pk] = values
        snapshots[label] = rows
    return snapshots


def build_plan(fixture):
    by_label = validate_fixture(fixture)
    check_user_and_employee_conflicts(by_label)
    check_non_seed_tables(by_label)

    department_map, new_departments, department_count = make_seed_map(
        "departments.department",
        ("name", "code"),
        by_label.get("departments.department", []),
    )
    designation_map, new_designations, designation_count = make_seed_map(
        "departments.designation",
        ("name",),
        by_label.get("departments.designation", []),
    )
    leave_type_map, new_leave_types, leave_type_count = make_seed_map(
        "leaves.leavetype",
        ("name", "code"),
        by_label.get("leaves.leavetype", []),
    )
    check_designation_department_conflicts(
        by_label,
        department_map,
        designation_map,
        new_departments,
    )

    return {
        "by_label": by_label,
        "initial_counts": {
            label: apps.get_model(label)._base_manager.using(DB_ALIAS).count()
            for label in by_label
        },
        "seed_snapshots": snapshot_seed_rows(),
        "maps": {
            "departments.department": department_map,
            "departments.designation": designation_map,
            "leaves.leavetype": leave_type_map,
        },
        "new": {
            "departments.department": new_departments,
            "departments.designation": new_designations,
            "leaves.leavetype": new_leave_types,
        },
        "seed_counts": {
            "departments.department": department_count,
            "departments.designation": designation_count,
            "leaves.leavetype": leave_type_count,
        },
    }


def report_plan(plan, fixture, identity, apply):
    database_name, db_user, port, server_version = identity
    if database_name != "zyntics_db" or db_user != "zyntics_app" or port != "5432":
        raise ImportConflict("Connected database identity differs from the expected target.")
    if not server_version.startswith("18"):
        raise ImportConflict("Connected PostgreSQL server is not version 18.")

    by_label = plan["by_label"]
    role_counts = Counter(
        fixture_fields(entry).get("role")
        for entry in by_label.get("accounts.user", [])
    )
    print("Mode: APPLY" if apply else "Mode: DRY RUN (no database writes)")
    print(f"Database: {database_name}; user: {db_user}; port: {port}; server: {server_version}")
    print(f"Fixture objects: {len(fixture)}")
    print(
        f"Accounts to insert: {len(by_label.get('accounts.user', []))}; "
        f"roles: {dict(role_counts)}"
    )
    print(f"Employees to insert: {len(by_label.get('employees.employee', []))}")

    for label in sorted(SEED_LABELS):
        mapping = plan["maps"][label]
        print(f"{label}:")
        for source_pk, target_pk in sorted(mapping.items()):
            print(f"  fixture PK {source_pk} -> existing PostgreSQL PK {target_pk}")
        for entry in plan["new"][label]:
            print(f"  fixture PK {entry['pk']} -> new generated PostgreSQL PK")


def remap_foreign_keys(entry, maps):
    model = apps.get_model(entry["model"])
    fields = fixture_fields(entry)
    for field in model._meta.concrete_fields:
        if not field.is_relation or not (field.many_to_one or field.one_to_one):
            continue
        related_label = field.remote_field.model._meta.label_lower
        id_map = maps.get(related_label)
        if id_map is None or field.name not in fields or fields[field.name] is None:
            continue
        source_pk = fields[field.name]
        if isinstance(source_pk, list):
            raise ImportConflict(
                f"Natural-key reference for {entry['model']}.{field.name} "
                "needs manual review."
            )
        if source_pk not in id_map:
            raise ImportConflict(
                f"Missing foreign-key mapping for {entry['model']}.{field.name}."
            )
        fields[field.name] = id_map[source_pk]


def insert_generated_seed(entry, maps):
    payload = copy.deepcopy(entry)
    payload["pk"] = None
    remap_foreign_keys(payload, maps)
    serialized = json.dumps([payload], ensure_ascii=False)
    deserialized = next(
        serializers.deserialize("json", serialized, using=DB_ALIAS)
    )
    deserialized.save(using=DB_ALIAS)
    return deserialized.object.pk


def make_import_fixture(fixture, maps):
    transformed = []
    for entry in fixture:
        if entry["model"] in SEED_LABELS:
            continue
        payload = copy.deepcopy(entry)
        remap_foreign_keys(payload, maps)
        transformed.append(payload)
    return transformed


def affected_models(fixture):
    models = {apps.get_model(entry["model"]) for entry in fixture}
    models.update(apps.get_model(label) for label in SEED_LABELS)
    for model in list(models):
        models.update(
            field.remote_field.through
            for field in model._meta.local_many_to_many
        )
    return models


def lock_import_tables(fixture):
    models = affected_models(fixture)
    lock_models = set(models)
    for model in models:
        for field in model._meta.concrete_fields:
            if field.is_relation:
                lock_models.add(field.remote_field.model)
        for field in model._meta.local_many_to_many:
            lock_models.add(field.remote_field.model)
            lock_models.add(field.remote_field.through)

    tables = sorted(
        {
            model._meta.db_table
            for model in lock_models
            if not model._meta.proxy and model._meta.managed
        }
    )
    if not tables:
        return

    quoted_tables = ", ".join(connection.ops.quote_name(table) for table in tables)
    with connection.cursor() as cursor:
        cursor.execute(
            f"LOCK TABLE {quoted_tables} "
            "IN SHARE ROW EXCLUSIVE MODE NOWAIT"
        )


def expected_related_pk(field, value):
    related_model = field.remote_field.model
    if isinstance(value, list):
        manager = related_model._default_manager.db_manager(DB_ALIAS)
        return manager.get_by_natural_key(*value).pk
    return related_model._meta.pk.to_python(value)


def verify_record(entry):
    model = apps.get_model(entry["model"])
    try:
        instance = model._base_manager.using(DB_ALIAS).get(pk=entry["pk"])
    except model.DoesNotExist as error:
        raise ImportConflict(
            f"Imported record is missing: {entry['model']} PK {entry['pk']}."
        ) from error

    fields = fixture_fields(entry)
    for field in model._meta.concrete_fields:
        if field.name not in fields:
            continue
        raw_expected = fields[field.name]
        if field.is_relation:
            expected = (
                None
                if raw_expected is None
                else expected_related_pk(field, raw_expected)
            )
        else:
            expected = field.to_python(raw_expected)
        if getattr(instance, field.attname) != expected:
            raise ImportConflict(
                f"Imported value verification failed for {entry['model']} "
                f"PK {entry['pk']}, field {field.name}."
            )

    for field in model._meta.many_to_many:
        if field.name not in fields:
            continue
        expected = {
            expected_related_pk(field, value) for value in fields[field.name]
        }
        actual = set(
            getattr(instance, field.name)
            .using(DB_ALIAS)
            .values_list("pk", flat=True)
        )
        if actual != expected:
            raise ImportConflict(
                f"Imported relationship verification failed for "
                f"{entry['model']} PK {entry['pk']}, field {field.name}."
            )


def verify_reused_seed(entry, label, target_pk):
    model = apps.get_model(label)
    instance = model._base_manager.using(DB_ALIAS).get(pk=target_pk)
    key_fields = {
        "departments.department": ("name", "code"),
        "departments.designation": ("name",),
        "leaves.leavetype": ("name", "code"),
    }[label]
    fields = fixture_fields(entry)
    for field_name in key_fields:
        field = model._meta.get_field(field_name)
        expected = field.to_python(fields[field_name])
        if getattr(instance, field.attname) != expected:
            raise ImportConflict(
                f"Reused seed verification failed for {label} "
                f"fixture PK {entry['pk']}."
            )


def verify_existing_seed_rows_unchanged(plan):
    for label, snapshots in plan["seed_snapshots"].items():
        model = apps.get_model(label)
        for pk, expected_fields in snapshots.items():
            try:
                instance = model._base_manager.using(DB_ALIAS).get(pk=pk)
            except model.DoesNotExist as error:
                raise ImportConflict(
                    f"Existing seed row disappeared from {label} PK {pk}."
                ) from error

            for field in model._meta.concrete_fields:
                if getattr(instance, field.attname) != expected_fields[field.attname]:
                    raise ImportConflict(
                        f"Existing seed row changed in {label} PK {pk}; "
                        "the transaction will be rolled back."
                    )
            for field in model._meta.many_to_many:
                actual = tuple(
                    sorted(
                        getattr(instance, field.name)
                        .using(DB_ALIAS)
                        .values_list("pk", flat=True)
                    )
                )
                if actual != expected_fields[field.name]:
                    raise ImportConflict(
                        f"Existing seed relationships changed in {label} "
                        f"PK {pk}; the transaction will be rolled back."
                    )


def verify_imported_records(fixture, plan, maps):
    for entry in make_import_fixture(fixture, maps):
        verify_record(entry)

    for label in sorted(SEED_LABELS):
        new_pks = {entry["pk"] for entry in plan["new"][label]}
        for entry in plan["by_label"].get(label, []):
            target_pk = maps[label][entry["pk"]]
            if entry["pk"] in new_pks:
                payload = copy.deepcopy(entry)
                payload["pk"] = target_pk
                remap_foreign_keys(payload, maps)
                verify_record(payload)
            else:
                verify_reused_seed(entry, label, target_pk)
    verify_existing_seed_rows_unchanged(plan)


def verify_sequences(fixture):
    for model in sorted(affected_models(fixture), key=lambda item: item._meta.label_lower):
        pk_field = model._meta.pk
        if pk_field.get_internal_type() not in {
            "AutoField",
            "BigAutoField",
            "SmallAutoField",
        }:
            continue

        max_pk = model._base_manager.using(DB_ALIAS).aggregate(
            maximum=Max("pk")
        )["maximum"]
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_get_serial_sequence(%s, %s)",
                [model._meta.db_table, pk_field.column],
            )
            sequence_name = cursor.fetchone()[0]
            if sequence_name is None:
                raise ImportConflict(
                    f"Could not find PostgreSQL sequence for {model._meta.label}."
                )
            cursor.execute(
                "SELECT n.nspname, c.relname, s.seqincrement, s.seqcycle "
                "FROM pg_class AS c "
                "JOIN pg_namespace AS n ON n.oid = c.relnamespace "
                "JOIN pg_sequence AS s ON s.seqrelid = c.oid "
                "WHERE c.oid = %s::regclass",
                [sequence_name],
            )
            sequence = cursor.fetchone()
            if sequence is None:
                raise ImportConflict(
                    f"Could not inspect PostgreSQL sequence for {model._meta.label}."
                )
            schema_name, relation_name, increment, cycles = sequence
            quoted_sequence = ".".join(
                connection.ops.quote_name(part)
                for part in (schema_name, relation_name)
            )
            cursor.execute(f"SELECT last_value, is_called FROM {quoted_sequence}")
            last_value, is_called = cursor.fetchone()

        if cycles or increment <= 0:
            raise ImportConflict(
                f"PostgreSQL sequence for {model._meta.label} is not a "
                "non-cycling increasing sequence."
            )
        if max_pk is not None:
            next_value = last_value + increment if is_called else last_value
            if next_value <= max_pk:
                raise ImportConflict(
                    f"PostgreSQL sequence for {model._meta.label} is not "
                    "positioned beyond the maximum primary key."
                )


def apply_plan(fixture, plan):
    maps = plan["maps"]
    for label in (
        "departments.department",
        "departments.designation",
        "leaves.leavetype",
    ):
        for entry in plan["new"][label]:
            maps[label][entry["pk"]] = insert_generated_seed(entry, maps)

    transformed = make_import_fixture(fixture, maps)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".json",
            prefix="zyntics-import-",
            delete=False,
        ) as temporary_file:
            json.dump(transformed, temporary_file, ensure_ascii=False, indent=2)
            temporary_path = temporary_file.name
        call_command(
            "loaddata",
            temporary_path,
            database=DB_ALIAS,
            verbosity=0,
        )
        for label, entries in plan["by_label"].items():
            model = apps.get_model(label)
            expected_count = plan["initial_counts"][label] + len(entries)
            if label in SEED_LABELS:
                expected_count = (
                    plan["initial_counts"][label] + len(plan["new"][label])
                )
            actual_count = model._base_manager.using(DB_ALIAS).count()
            if actual_count != expected_count:
                raise ImportConflict(
                    f"Post-import count check failed for {label}; "
                    "the transaction will be rolled back."
                )
        verify_imported_records(fixture, plan, maps)
        verify_sequences(fixture)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def main():
    parser = argparse.ArgumentParser(
        description="Safely import the SQLite fixture into PostgreSQL."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the import. Without this flag the script only performs a dry run.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Explicitly request the default read-only mode.",
    )
    args = parser.parse_args()
    if args.apply and args.dry_run:
        parser.error("--apply and --dry-run cannot be used together.")

    fixture_path = BASE_DIR / "data_backup.json"
    write_phase_started = False

    try:
        identity = database_identity()
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        with transaction.atomic(using=DB_ALIAS):
            if args.apply:
                # Keep preflight results valid until the import commits.
                lock_import_tables(fixture)
            plan = build_plan(fixture)
            report_plan(plan, fixture, identity, args.apply)
            verify_sequences(fixture)
            if args.apply:
                write_phase_started = True
                apply_plan(fixture, plan)
                print("Import completed inside one transaction.")
    except ImportConflict as error:
        if write_phase_started:
            print(
                "Import blocked; row changes rolled back; PostgreSQL sequences "
                f"may have advanced: {error}",
                file=sys.stderr,
            )
        else:
            print(f"Import blocked safely: {error}", file=sys.stderr)
        raise SystemExit(2)
    except Exception as error:
        if write_phase_started:
            mode = (
                "Import failed; row changes rolled back; PostgreSQL sequences "
                "may have advanced"
            )
        elif args.apply:
            mode = "Import preflight failed; no import rows were written"
        else:
            mode = "Dry run failed; no data was written"
        print(f"{mode} ({type(error).__name__}); details are redacted.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
