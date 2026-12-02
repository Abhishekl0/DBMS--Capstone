USE flight_management;

ALTER TABLE flights
  ADD COLUMN status ENUM('Scheduled','Delayed','Cancelled','Completed')
    NOT NULL DEFAULT 'Scheduled';

ALTER TABLE bookings
  ADD COLUMN booking_reference VARCHAR(20) NULL;

UPDATE bookings
SET booking_reference=CONCAT('AD-OLD-',LPAD(booking_id,5,'0'))
WHERE booking_reference IS NULL;

ALTER TABLE bookings
  MODIFY booking_reference VARCHAR(20) NOT NULL,
  ADD UNIQUE KEY uq_booking_reference (booking_reference);

CREATE TABLE app_users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  passenger_id INT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(120) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin','staff','passenger') NOT NULL DEFAULT 'passenger',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_users_passenger FOREIGN KEY (passenger_id)
    REFERENCES passengers(passenger_id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE booking_audit (
  audit_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  booking_id INT NOT NULL,
  action VARCHAR(30) NOT NULL,
  details VARCHAR(255),
  changed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_audit_booking FOREIGN KEY (booking_id) REFERENCES bookings(booking_id),
  INDEX idx_booking_audit_booking (booking_id,changed_at)
) ENGINE=InnoDB;

UPDATE flights
SET departure_time=DATE_ADD(departure_time,INTERVAL 20 DAY),
    arrival_time=DATE_ADD(arrival_time,INTERVAL 20 DAY)
WHERE departure_time < CURRENT_TIMESTAMP;

UPDATE payments p
JOIN bookings b ON b.booking_id=p.booking_id
SET p.payment_status='Refunded'
WHERE b.booking_status='Cancelled';

DELIMITER //

CREATE TRIGGER trg_flight_validate_insert
BEFORE INSERT ON flights
FOR EACH ROW
BEGIN
  IF NEW.source_airport=NEW.destination_airport THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Origin and destination must differ';
  END IF;
  IF NEW.arrival_time<=NEW.departure_time THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Arrival must be after departure';
  END IF;
  IF NEW.ticket_price<0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fare cannot be negative';
  END IF;
END //

CREATE TRIGGER trg_flight_validate_update
BEFORE UPDATE ON flights
FOR EACH ROW
BEGIN
  IF NEW.source_airport=NEW.destination_airport THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Origin and destination must differ';
  END IF;
  IF NEW.arrival_time<=NEW.departure_time THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Arrival must be after departure';
  END IF;
  IF NEW.ticket_price<0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fare cannot be negative';
  END IF;
END //

CREATE TRIGGER trg_booking_audit_insert
AFTER INSERT ON bookings
FOR EACH ROW
BEGIN
  INSERT INTO booking_audit(booking_id,action,details)
  VALUES(NEW.booking_id,'Created',CONCAT('Seat ',NEW.seat_number));
END //

CREATE TRIGGER trg_booking_audit_update
AFTER UPDATE ON bookings
FOR EACH ROW
BEGIN
  IF OLD.booking_status<>NEW.booking_status THEN
    INSERT INTO booking_audit(booking_id,action,details)
    VALUES(NEW.booking_id,NEW.booking_status,
           CONCAT('Status changed from ',OLD.booking_status,' to ',NEW.booking_status));
  END IF;
END //

CREATE PROCEDURE sp_create_booking(
  IN p_passenger_id INT,
  IN p_flight_id INT,
  IN p_seat_number VARCHAR(10),
  IN p_booking_reference VARCHAR(20)
)
BEGIN
  DECLARE v_capacity INT DEFAULT 0;
  DECLARE v_booked INT DEFAULT 0;
  DECLARE v_fare DECIMAL(10,2) DEFAULT 0;
  DECLARE v_departure DATETIME;
  DECLARE v_status VARCHAR(20);
  DECLARE v_found BOOLEAN DEFAULT TRUE;

  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_found=FALSE;

  START TRANSACTION;
  SELECT f.status,f.departure_time,f.ticket_price,a.total_seats
    INTO v_status,v_departure,v_fare,v_capacity
    FROM flights f JOIN aircraft a ON a.aircraft_id=f.aircraft_id
    WHERE f.flight_id=p_flight_id FOR UPDATE;
  IF NOT v_found THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Flight does not exist';
  END IF;
  IF v_status<>'Scheduled' OR v_departure<=CURRENT_TIMESTAMP THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Flight is not available for booking';
  END IF;
  SELECT COUNT(*) INTO v_booked
    FROM bookings WHERE flight_id=p_flight_id AND booking_status='Confirmed';
  IF v_booked>=v_capacity THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Flight has reached its seat capacity';
  END IF;
  IF NOT EXISTS(SELECT 1 FROM passengers WHERE passenger_id=p_passenger_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Passenger does not exist';
  END IF;

  INSERT INTO bookings
    (booking_reference,passenger_id,flight_id,seat_number,booking_status,fare_class)
    VALUES(p_booking_reference,p_passenger_id,p_flight_id,p_seat_number,'Confirmed','Economy');
  INSERT INTO payments(booking_id,amount,payment_status)
    VALUES(LAST_INSERT_ID(),v_fare,'Paid');
  COMMIT;
END //

CREATE PROCEDURE sp_cancel_booking(IN p_booking_id INT)
BEGIN
  DECLARE v_status VARCHAR(20);
  DECLARE v_found BOOLEAN DEFAULT TRUE;

  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_found=FALSE;

  START TRANSACTION;
  SELECT booking_status INTO v_status
    FROM bookings WHERE booking_id=p_booking_id FOR UPDATE;
  IF NOT v_found THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Booking does not exist';
  END IF;
  IF v_status='Cancelled' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Booking is already cancelled';
  END IF;
  UPDATE bookings SET booking_status='Cancelled' WHERE booking_id=p_booking_id;
  UPDATE payments SET payment_status='Refunded' WHERE booking_id=p_booking_id;
  COMMIT;
END //

DELIMITER ;

CREATE OR REPLACE VIEW flight_occupancy_view AS
SELECT f.flight_id,f.flight_number,f.departure_time,
       source.airport_code AS origin,destination.airport_code AS destination,
       a.total_seats AS capacity,
       COUNT(CASE WHEN b.booking_status='Confirmed' THEN b.booking_id END) AS booked_seats,
       a.total_seats-COUNT(CASE WHEN b.booking_status='Confirmed' THEN b.booking_id END)
         AS available_seats,
       ROUND(
         100*COUNT(CASE WHEN b.booking_status='Confirmed' THEN b.booking_id END)/a.total_seats,
         2
       ) AS occupancy_percent
FROM flights f
JOIN aircraft a ON a.aircraft_id=f.aircraft_id
JOIN airports source ON source.airport_id=f.source_airport
JOIN airports destination ON destination.airport_id=f.destination_airport
LEFT JOIN bookings b ON b.flight_id=f.flight_id
GROUP BY f.flight_id,f.flight_number,f.departure_time,source.airport_code,
         destination.airport_code,a.total_seats;

CREATE INDEX idx_payment_status_date ON payments(payment_status,payment_date);
