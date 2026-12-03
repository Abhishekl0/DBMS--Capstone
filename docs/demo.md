# Live demonstration checklist

## Before the viva

1. Start the MySQL 8 service.
2. Confirm `.env` points to `flight_management`.
3. If this is a fresh setup, apply all three SQL scripts in order and create an admin.
4. Start Flask with `python run.py`.
5. In MySQL Workbench, keep a query tab ready for the SQL checks below.

## Suggested 8-minute walkthrough

1. **Login and dashboard:** sign in as admin and show flight, confirmed booking, passenger, and paid-payment totals.
2. **Flight search:** open Flights and filter a route, such as DEL → BOM. Point out future dates, fare, and available seats.
3. **Create a passenger:** use User Access as admin, create a passenger with a temporary demo password, and sign out.
4. **Passenger booking:** log in as that passenger, choose a flight, enter an available seat such as `12A`, and confirm. Read out the generated booking reference.
5. **Verify writes in MySQL:**

   ```sql
   USE flight_management;
   SELECT booking_id, booking_reference, passenger_id, flight_id, seat_number,
          booking_status, total_fare FROM bookings ORDER BY booking_id DESC LIMIT 5;
   SELECT * FROM payments ORDER BY payment_id DESC LIMIT 5;
   SELECT * FROM booking_audit ORDER BY audit_id DESC LIMIT 5;
   ```

6. **Cancel:** cancel the same booking from My Bookings. Show `Cancelled` and `Refunded` in the application and database.
7. **Reports and roles:** sign in as staff/admin to show occupancy and revenue reports and the passenger directory. Sign in as passenger and show that the directory and reports return 403.
8. **Database objects:** show `sp_create_booking`, `sp_cancel_booking`, the `trg_*` triggers, and `flight_occupancy_view` in Workbench.
9. **Passenger access:** in User Access, deactivate a passenger and show that the account remains listed as disabled; reactivate it if needed. Booking history is preserved.

Payment rows are simulated demo records, not real charges. A cancelled seat is not reusable because the schema retains the unique `(flight_id, seat_number)` rule for cancelled bookings as well.

## Troubleshooting

- **Can't connect to MySQL:** verify the Windows MySQL service, `.env` credentials, port 3306, and that the required SQL scripts succeeded.
- **Unknown procedure/view:** apply `02_application_enhancements.sql` after the schema script.
- **CSRF error:** load the form page again and submit its current form token.
- **Port occupied:** set `FLASK_PORT` in `.env` to an available local port.
- **Flight is missing:** the seed flights are dated relative to the day the schema script is run; inspect `SELECT * FROM flights`.
