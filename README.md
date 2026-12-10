# Zyntics

Zyntics is a company operations platform for employee records, leave management, payroll, company assets, and downloadable reports.

It provides Admin, HR Manager, and Employee roles, a responsive web interface, and Django admin for system configuration.

## Project layout

```text
config/          Django settings and root URLs
accounts/        Custom user, roles, sign-in and permission helpers
employees/       Employee profiles and employee login creation
departments/     Departments and designations
leaves/          Leave types, requests, balances and approval workflow
payroll/         Salary structures, payroll runs and downloadable payslips
assets/          Inventory, assignments, returns and maintenance records
dashboard/       Role-aware dashboards and activity log
reports/         CSV exports
templates/       Shared responsive pages and module screens
static/css/      Application styling
```

## Windows setup (PowerShell)

From the project directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` and sign in with the superuser created above. The default database is SQLite, so local development needs no database server. The built-in Django development server is for local development only.

## PostgreSQL configuration

Install and start PostgreSQL, then create a database using `psql`:

```sql
CREATE DATABASE peopleops;
```

Set these values in `.env` (the Django settings load it at startup):

```dotenv
DB_NAME=peopleops
DB_USER=your_postgres_user
DB_PASSWORD=your_postgres_password
DB_HOST=127.0.0.1
DB_PORT=5432
```

Set `DB_PORT` to your PostgreSQL server port (normally `5432`). The project uses the `psycopg` driver. Alternatively, set `DATABASE_URL` to a PostgreSQL connection URL. Run `python manage.py migrate` after changing the database configuration.

When upgrading an existing database, `python manage.py migrate` clears and removes the legacy plaintext employee-password field and allows designation names to be unique within each department. Employee, user, and designation records are preserved. Back up the database before applying migrations.

## First use

1. Sign in as the superuser. Common departments and designations are added automatically by migrations; review or adjust them from **Departments**. Use **System admin** to configure asset categories and any additional leave types.
2. Create HR Manager accounts in Django admin by adding a user and selecting the `HR Manager` role.
3. Add employees from **People > Add employee**. This creates a linked login and requires an initial password that meets the configured password rules. Signed-in users, including admins, can change their own password from **Change password**.
4. Configure salary structures, add inventory, assign assets to employees with a handover date, and process monthly payroll. Leave types (CL, SL, EL, and PL) are created by migration.
5. Employees can apply for leave and view only their own profile, leave, payroll, and assigned assets. Admin and HR see pending leave requests highlighted on the dashboard until they are reviewed; they can review leave requests, manage payroll and assets, and export reports.

The Django admin at `/admin/` is available to superusers and users with the Admin role. HR workflows are available from the application dashboard.

## Useful commands

```powershell
python manage.py makemigrations
python manage.py migrate
python manage.py check
python manage.py test
```

## Deployment checklist

Do not deploy with the development server, the local SQLite database, demo accounts, or the example secret. Before deployment:

1. Set a new random `DJANGO_SECRET_KEY`. Generate one with:

   ```powershell
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

2. Set `DJANGO_DEBUG=False`, set `DJANGO_ALLOWED_HOSTS` to the real hostnames, and set `DJANGO_CSRF_TRUSTED_ORIGINS` to the corresponding HTTPS origins.
3. Configure a production database and SMTP settings if email is used.
4. Serve the app over HTTPS. With `DEBUG=False`, HTTPS redirects, secure session/CSRF cookies, and HSTS are enabled by default. Only enable HSTS after HTTPS is fully working for the domain; include subdomains only if all of them support HTTPS, and enable preload only when you have reviewed the browser preload requirements.
5. Run `python manage.py check --deploy`, `python manage.py migrate`, and `python manage.py collectstatic`.
6. Use a production WSGI/ASGI server and back up the database and uploaded/static assets according to your operations policy.

Keep `.env` private; it is excluded by `.gitignore`. The local SQLite database is also ignored and should not be used as a shared production database.

## Render free preview

The root `render.yaml` configures a free Render web service and PostgreSQL database for preview/testing. To deploy:

1. Push this repository to GitHub, then in Render choose **New > Blueprint** and connect the repository.
2. Review and apply the `render.yaml` resources. Render generates `DJANGO_SECRET_KEY`, injects the PostgreSQL connection URL, and prompts for `PREVIEW_ADMIN_USERNAME`, `PREVIEW_ADMIN_PASSWORD`, and `PREVIEW_ADMIN_EMAIL`. Set a strong, unique admin password; these values are not stored in the repository.
3. The first build applies database migrations and creates the admin account. Remove `PREVIEW_ADMIN_PASSWORD` from the web service's environment settings after the first successful deploy; later builds leave an existing admin account unchanged.
4. Sign in at `/accounts/login/` and use test data only.

Render's free web service spins down after inactivity, and the free PostgreSQL database expires 30 days after creation. Local SQLite records are not copied. Do not use this preview for real employee, payroll, or other sensitive data; use paid, backed-up infrastructure for production.