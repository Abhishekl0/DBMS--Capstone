USE flight_management;

INSERT INTO airports (airport_name, city, country, airport_code)
SELECT 'Goa International Airport', 'Goa', 'India', 'GOI'
WHERE NOT EXISTS (
  SELECT 1 FROM airports WHERE airport_code = 'GOI'
);

INSERT INTO airports (airport_name, city, country, airport_code)
SELECT 'Dubai International Airport', 'Dubai', 'United Arab Emirates', 'DXB'
WHERE NOT EXISTS (
  SELECT 1 FROM airports WHERE airport_code = 'DXB'
);

INSERT INTO flights (
  flight_number, source_airport, destination_airport, aircraft_id,
  departure_time, arrival_time, ticket_price
)
SELECT schedule.flight_number,
       source.airport_id,
       destination.airport_id,
       schedule.aircraft_id,
       TIMESTAMP(
         DATE_ADD(CURRENT_DATE, INTERVAL schedule.days_after_today DAY),
         schedule.departure_time
       ),
       DATE_ADD(
         TIMESTAMP(
           DATE_ADD(CURRENT_DATE, INTERVAL schedule.days_after_today DAY),
           schedule.departure_time
         ),
         INTERVAL schedule.duration_minutes MINUTE
       ),
       schedule.ticket_price
FROM (
  SELECT 'AI601' AS flight_number, 'DEL' AS origin, 'BLR' AS destination,
         1 AS aircraft_id, 1 AS days_after_today, '06:30:00' AS departure_time,
         180 AS duration_minutes, 4800.00 AS ticket_price
  UNION ALL SELECT 'AI602', 'BLR', 'DEL', 2, 1, '12:00:00', 180, 5200.00
  UNION ALL SELECT 'AI603', 'BOM', 'GOI', 1, 2, '08:15:00', 90, 3600.00
  UNION ALL SELECT 'AI604', 'GOI', 'BOM', 2, 2, '16:00:00', 75, 3900.00
  UNION ALL SELECT 'AI605', 'DEL', 'GOI', 3, 3, '07:00:00', 155, 5600.00
  UNION ALL SELECT 'AI606', 'MAA', 'DXB', 3, 3, '22:00:00', 285, 15800.00
  UNION ALL SELECT 'AI607', 'DXB', 'DEL', 2, 4, '08:00:00', 240, 17200.00
  UNION ALL SELECT 'AI608', 'CCU', 'BLR', 1, 4, '13:15:00', 165, 6200.00
  UNION ALL SELECT 'AI609', 'BLR', 'MAA', 1, 5, '09:00:00', 75, 3400.00
  UNION ALL SELECT 'AI610', 'MAA', 'CCU', 2, 5, '14:30:00', 150, 5700.00
  UNION ALL SELECT 'AI611', 'BOM', 'DXB', 3, 6, '21:00:00', 240, 14900.00
  UNION ALL SELECT 'AI612', 'DXB', 'BOM', 3, 7, '02:00:00', 220, 16300.00
) AS schedule
JOIN airports source ON source.airport_code = schedule.origin
JOIN airports destination ON destination.airport_code = schedule.destination
LEFT JOIN flights existing ON existing.flight_number = schedule.flight_number
WHERE existing.flight_id IS NULL;
