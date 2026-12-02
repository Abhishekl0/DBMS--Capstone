# AeroDesk DBMS viva preparation

## Project summary

“AeroDesk is a flight reservation web application built with Flask and MySQL. It supports flight search, passenger registration, seat reservations, cancellations, payment demonstration records, role-based views, and reports. MySQL constraints and transactions protect booking consistency; procedures implement booking and cancellation; triggers record audit events; and a view summarizes flight occupancy.”

## Common questions

1. **What is the objective?** Centralize flight schedules, passenger reservations, cancellations, payment status, and operational reporting.
2. **What are the entities?** Airports, Aircraft, Flights, Passengers, App Users, Bookings, Payments, and Booking Audit.
3. **Why separate users and passengers?** Staff/admin accounts do not represent travelers. Passenger profiles can exist independently from login accounts and are linked to a passenger-role account when one is created.
4. **What is the primary key?** A candidate key selected to uniquely identify each row, for example `flight_id`.
5. **What is a foreign key?** A constraint that preserves a reference to a related row; `bookings.passenger_id` references `passengers`.
6. **Explain normalization.** 1NF stores atomic values; 2NF removes partial dependency on a composite key; 3NF removes transitive dependency on a key. Airports and aircraft are separated from flights to avoid repeating descriptive data.
7. **What is a JOIN?** It combines related rows. The flight search joins flights to origin/destination airports and the occupancy view.
8. **INNER JOIN vs LEFT JOIN?** INNER JOIN includes matching rows only; LEFT JOIN preserves every row from its left relation and supplies NULL for missing right-side values.
9. **What is an index?** An additional lookup structure that can reduce search work at the cost of storage and write overhead. The route/departure index supports common flight searches.
10. **What is a view?** A named query. `flight_occupancy_view` reports capacity, confirmed seats, available seats, and occupancy percent.
11. **What is a stored procedure?** A database routine called explicitly. `sp_create_booking` creates the booking and payment as a unit; `sp_cancel_booking` updates the booking and refund status.
12. **What is a trigger?** A database action that runs automatically for a table event. AeroDesk validates flight changes and writes booking audit events.
13. **What is a transaction?** A set of operations that commit or roll back together. The procedures use transactions so partial booking/payment or cancellation/refund updates are not committed.
14. **Explain ACID.** Atomicity: all or none; Consistency: constraints hold; Isolation: concurrent work is protected; Durability: committed work persists.
15. **How is a duplicate seat prevented?** The supplied database's unique constraint on `(flight_id, seat_number)` is authoritative even under concurrent requests. It also means cancelled seats cannot be reused in this schema.
16. **How is access controlled?** Flask decorators restrict staff reports and directories to admin/staff. Passenger booking/history queries are constrained to their own `passenger_id`.
17. **How are passwords stored?** Werkzeug password hashes are stored, never plaintext. The admin setup script requires a unique email and a 10-character minimum.
18. **How does cancellation work?** The passenger may cancel their own booking; staff/admin may cancel any booking. The procedure marks the booking cancelled and payment refunded together.
19. **What does the occupancy percentage mean?** Confirmed booking count divided by aircraft capacity, multiplied by 100.
20. **What are the project limitations?** Payment is simulated; there is no payment provider. A cancelled seat stays unavailable under the retained unique-seat constraint. The system uses the supplied flight reservation schema and adds a separate authentication table for app roles.

## Useful SQL practice

```sql
SELECT f.flight_number, src.city AS source_city, dst.city AS destination_city
FROM flights f
JOIN airports src ON src.airport_id=f.source_airport
JOIN airports dst ON dst.airport_id=f.destination_airport;

SELECT COUNT(*) AS confirmed_bookings
FROM bookings WHERE booking_status='Confirmed';

SELECT SUM(amount) AS paid_revenue
FROM payments WHERE payment_status='Paid';

SELECT * FROM flight_occupancy_view ORDER BY occupancy_percent DESC;

SELECT passenger_id,COUNT(*) AS booking_count
FROM bookings GROUP BY passenger_id HAVING COUNT(*) > 1;
```
