Deploy link - https://dbms-capstone-production-96f6ea26.up.railway.app/

# AeroDesk — Flight Reservation Management System

A Flask application backed by MySQL 8 for flight search, seat booking, booking cancellation, payment records, role-based access, and operational reports.

## Features

- Admin, staff, and passenger accounts with role checks on protected routes.
- Werkzeug password hashing and CSRF protection on form submissions.
- Flight search by origin, destination, and departure date.
- Transactional booking and cancellation stored procedures.
- A unique `(flight_id, seat_number)` constraint to prevent double booking.
- Booking audit triggers, flight validation triggers, and an occupancy view.
- Dashboard, passenger directory, revenue/occupancy/passenger reports.

Payments are demonstration records only; no real payment gateway is connected. Cancelled seats remain reserved under the supplied unique-seat design.

## Requirements

- Python 3.10+
- MySQL Server 8.0.16+
- MySQL Workbench (optional; recommended for running and inspecting SQL)

## Windows setup

Open PowerShell in this project folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set your MySQL password and a long random `FLASK_SECRET_KEY`.

### Create the database

In MySQL Workbench, create/select the database, then execute the project scripts in this order:

```sql
CREATE DATABASE flight_management CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE flight_management;
```

1. `sql/01_flight_reservation_database.sql` — the supplied `flight_reservation_system.sql`, preserving its tables and sample records.
2. `sql/02_application_enhancements.sql` — adds application users, booking references, procedures, triggers, and updated occupancy reporting.
3. `sql/03_additional_sample_flights.sql` — adds Goa and Dubai airports plus upcoming sample flights. This additive script can be rerun safely.

The first script drops and recreates its source tables, so import it only into a fresh/backup database. The separately supplied `flight_management.sql` is kept as `sql/reference_flight_management.sql`; it is an older variant, so do not import it over the selected reservation schema. Run enhancement script 2 once after script 1; its `ALTER TABLE` and routine creation statements are not repeatable. Run script 3 after scripts 1 and 2 to add more sample schedules without resetting existing data.

### Create the first administrator

```powershell
python scripts_create_admin.py
```

Enter an administrator name, email, and password when prompted. Passwords are stored as hashes; no default admin credentials are seeded.

### Reset an administrator password

```powershell
python scripts_reset_admin.py
```

Enter the existing administrator email and a new password when prompted. The password is not displayed or stored in plaintext.

### Start AeroDesk

If MySQL is not already running after restarting Windows, start it first:

```powershell
.\scripts_start_mysql.ps1
```

Then start Flask:

```powershell
python run.py
```

Open http://127.0.0.1:5000. Passenger accounts can be created through **Register**. Admins can create staff and passenger accounts under **User Access**, and deactivate or reactivate passenger accounts there without deleting their booking history.

### Stop and restart

Press `Ctrl+C` in the terminal running Flask. MySQL was installed for this user without registering an elevated Windows service; start it again with `scripts_start_mysql.ps1` after a Windows restart.

## Deploy on Railway

Railway can host the Flask app and a MySQL service. The app reads the standard `PORT` variable and uses Gunicorn for production.

1. Push the project to a GitHub repository. Keep `.env` out of GitHub; it is already listed in `.gitignore`.
2. In Railway, create a project from that GitHub repository and add a MySQL service.
3. In the Flask service settings, set the start command to:

   ```text
   gunicorn --bind 0.0.0.0:$PORT run:app
   ```

4. Add these variables to the Flask service, using Railway's reference-variable picker to link the MySQL service values:

   ```text
   DB_HOST       = MySQL.MYSQLHOST
   DB_PORT       = MySQL.MYSQLPORT
   DB_NAME       = MySQL.MYSQLDATABASE
   DB_USER       = MySQL.MYSQLUSER
   DB_PASSWORD   = MySQL.MYSQLPASSWORD
   FLASK_SECRET_KEY = a long random secret
   FLASK_HTTPS_ONLY = 1
   ```

   Generate a secret locally with `python -c "import secrets; print(secrets.token_hex(32))"` and paste the result into Railway. Do not commit it.
5. Connect to the Railway MySQL service using its public TCP proxy details in MySQL Workbench. Create the `flight_management` database, then run `sql/01_flight_reservation_database.sql`, `sql/02_application_enhancements.sql`, and `sql/03_additional_sample_flights.sql` in that order. Script 1 drops and recreates its source tables, so use a fresh database.
6. Generate a public domain for the Flask service in Railway. Open that URL to verify the site.

Railway supplies `PORT` automatically. Do not set it manually. Create the first administrator only after all three SQL scripts have been applied to the cloud database.

## Project layout

```text
app/
  __init__.py          Flask factory and CSRF setup
  auth.py              Login and role decorators
  db.py                MySQL connection lifecycle
  routes.py            Search, booking, users, and reporting routes
sql/
  01_flight_reservation_database.sql
  02_application_enhancements.sql
  reference_flight_management.sql (do not import over the selected schema)
templates/             Jinja pages
static/style.css       Responsive styles
docs/                  Demonstration, viva, and design notes
tests/                 Automated route and access-control tests
scripts_create_admin.py
scripts_start_mysql.ps1
run.py
```

## Tests

Tests that do not need a MySQL server:

```powershell
python -m unittest discover -s tests -v
```

Database-backed booking, procedure, trigger, and report behavior requires MySQL with the SQL scripts applied in order. Check the troubleshooting and demonstration notes in `docs/`.
