# Database design notes

## ER relationships

- One airport can be the origin of many flights; each flight has one origin airport.
- One airport can be the destination of many flights; each flight has one destination airport.
- One aircraft is assigned to many flights over time; each flight uses one aircraft.
- One passenger may have many bookings; each booking is for one passenger and one flight.
- One flight has many bookings, constrained by capacity and unique seat assignment.
- Each booking has one payment record in this demonstration model.
- One passenger may have one login account; admin and staff accounts have no passenger profile.
- Booking audit records are produced by insert/update triggers.

## Normalization

Airport and aircraft descriptions are stored once and referenced from flights. Passenger identity is separate from authentication credentials. Booking and payment facts are separated so booking status and payment status can be updated independently while remaining linked by a foreign key.

## Integrity and performance

The supplied schema's foreign keys maintain referential integrity. Unique indexes prevent duplicate airport codes, flight numbers, booking references, and a repeated seat on a flight. The route/departure index targets flight-search filters. The occupancy view exposes aggregates without duplicating them in the flights table. Since the source schema uniquely constrains `(flight_id, seat_number)`, a cancelled seat remains reserved.

## Transaction boundaries

`sp_create_booking` locks the flight row, checks the flight status/date/capacity, inserts a booking, and creates its payment before committing. `sp_cancel_booking` locks the booking, validates its state, marks it cancelled, and marks its payment refunded before committing. SQL exception handlers roll back and re-raise errors to Flask.
