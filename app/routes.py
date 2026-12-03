import logging
import re
import secrets
from datetime import date

import pymysql
from flask import abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth import login_required, roles_required
from app.db import get_db

logger = logging.getLogger(__name__)
STAFF_ROLES = ("admin", "staff")


def call_procedure(cursor, sql, params):
    cursor.execute(sql, params)
    while cursor.nextset():
        pass


def register_routes(app):
    @app.context_processor
    def inject_user():
        return {"current_user": session.get("user")}

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            try:
                with get_db() as connection, connection.cursor() as cursor:
                    cursor.execute(
                        """SELECT user_id, passenger_id, name, email, password_hash, role, is_active
                           FROM app_users WHERE email=%s""",
                        (email,),
                    )
                    user = cursor.fetchone()
            except (pymysql.MySQLError, RuntimeError):
                logger.exception("Database error during login")
                flash("Could not reach the database. Check MySQL and your .env settings.", "error")
                return render_template("login.html"), 503

            if user and user["is_active"] and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user"] = {
                    "id": user["user_id"],
                    "passenger_id": user["passenger_id"],
                    "name": user["name"],
                    "email": user["email"],
                    "role": user["role"],
                }
                destination = request.args.get("next", "")
                if destination.startswith("/") and not destination.startswith("//"):
                    return redirect(destination)
                return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("You have been signed out.", "success")
        return redirect(url_for("index"))

    @app.route("/register", methods=("GET", "POST"))
    def register():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not name or len(name) > 100 or not email or len(email) > 120:
                flash("Enter a valid name and email address.", "error")
                return render_template("register.html"), 400
            if len(password) < 10:
                flash("Use a password with at least 10 characters.", "error")
                return render_template("register.html"), 400
            try:
                with get_db() as connection, connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT passenger_id FROM passengers WHERE LOWER(email)=LOWER(%s) LIMIT 1",
                        (email,),
                    )
                    passenger = cursor.fetchone()
                    if passenger:
                        passenger_id = passenger["passenger_id"]
                    else:
                        cursor.execute(
                            """INSERT INTO passengers(passenger_name,email)
                               VALUES(%s,%s)""",
                            (name, email),
                        )
                        passenger_id = cursor.lastrowid
                    cursor.execute(
                        """INSERT INTO app_users(name,email,password_hash,role,passenger_id)
                           VALUES(%s,%s,%s,'passenger',%s)""",
                        (name, email, generate_password_hash(password), passenger_id),
                    )
                flash("Account created. You can now sign in.", "success")
                return redirect(url_for("login"))
            except pymysql.err.IntegrityError:
                flash("An account with that email already exists.", "error")
            except pymysql.MySQLError:
                logger.exception("Database error during passenger registration")
                flash("Could not create the account. Check the database connection.", "error")
                return render_template("register.html"), 503
        return render_template("register.html")

    @app.get("/flights")
    def flights():
        origin = request.args.get("from", "").strip().upper()
        destination = request.args.get("to", "").strip().upper()
        travel_date = request.args.get("date", "").strip()
        conditions = ["f.status = 'Scheduled'", "f.departure_time >= CURRENT_TIMESTAMP"]
        params = []
        if origin:
            conditions.append("origin.airport_code = %s")
            params.append(origin)
        if destination:
            conditions.append("destination.airport_code = %s")
            params.append(destination)
        if travel_date:
            try:
                date.fromisoformat(travel_date)
            except ValueError:
                flash("Enter a valid travel date.", "error")
                return render_template("flights.html", flights=[], search={}), 400
            conditions.append("DATE(f.departure_time) = %s")
            params.append(travel_date)
        sql = f"""
            SELECT f.flight_id, f.flight_number, f.departure_time, f.arrival_time,
                   f.ticket_price AS base_fare, f.status,
                   origin.airport_code AS origin, origin.city AS origin_city,
                   destination.airport_code AS destination, destination.city AS destination_city,
                   occupancy.capacity, occupancy.booked_seats, occupancy.available_seats
            FROM flights f
            JOIN airports origin ON origin.airport_id=f.source_airport
            JOIN airports destination ON destination.airport_id=f.destination_airport
            JOIN flight_occupancy_view occupancy ON occupancy.flight_id=f.flight_id
            WHERE {" AND ".join(conditions)}
            ORDER BY f.departure_time
        """
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(sql, params)
                flight_rows = cursor.fetchall()
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while searching flights")
            flash("Could not load flights. Check the database and run both SQL scripts.", "error")
            return render_template("flights.html", flights=[], search=request.args), 503
        return render_template("flights.html", flights=flight_rows, search=request.args)

    @app.get("/dashboard")
    @login_required
    def dashboard():
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) AS total FROM flights")
                total_flights = cursor.fetchone()["total"]
                cursor.execute(
                    "SELECT COUNT(*) AS total FROM bookings WHERE booking_status='Confirmed'"
                )
                total_bookings = cursor.fetchone()["total"]
                cursor.execute("SELECT COUNT(*) AS total FROM passengers")
                total_passengers = cursor.fetchone()["total"]
                cursor.execute(
                    """SELECT COALESCE(SUM(amount),0) AS total FROM payments
                       WHERE payment_status='Paid'"""
                )
                revenue = cursor.fetchone()["total"]
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while loading dashboard")
            flash("Could not load dashboard statistics.", "error")
            return render_template("dashboard.html", stats=None), 503
        stats = {
            "flights": total_flights,
            "bookings": total_bookings,
            "passengers": total_passengers,
            "revenue": revenue,
        }
        return render_template("dashboard.html", stats=stats)

    @app.route("/book/<int:flight_id>", methods=("GET", "POST"))
    @login_required
    def book(flight_id):
        user = session["user"]
        if user["role"] == "passenger":
            passenger_id = user["passenger_id"]
        elif user["role"] in STAFF_ROLES:
            passenger_id = request.form.get("passenger_id", type=int)
        else:
            abort(403)

        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """SELECT f.flight_id, f.flight_number, f.departure_time, f.arrival_time,
                              f.ticket_price AS base_fare,
                              origin.airport_code AS origin,
                              destination.airport_code AS destination
                       FROM flights f
                       JOIN airports origin ON origin.airport_id=f.source_airport
                       JOIN airports destination ON destination.airport_id=f.destination_airport
                       WHERE f.flight_id=%s""",
                    (flight_id,),
                )
                flight = cursor.fetchone()
                if user["role"] in STAFF_ROLES:
                    cursor.execute(
                        """SELECT passenger_id,passenger_name AS name,email
                           FROM passengers ORDER BY passenger_name"""
                    )
                    passengers = cursor.fetchall()
                else:
                    passengers = []
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while loading booking form")
            flash("Could not load the booking form.", "error")
            return redirect(url_for("flights"))

        if not flight:
            abort(404)
        if request.method == "POST":
            seat = request.form.get("seat", "").strip().upper()
            if not re.fullmatch(r"[1-9][0-9]{0,2}[A-F]", seat):
                flash("Enter a seat such as 12A.", "error")
                return render_template("book.html", flight=flight, passengers=passengers), 400
            if not passenger_id:
                flash("Select a passenger before creating this booking.", "error")
                return render_template("book.html", flight=flight, passengers=passengers), 400
            reference = "AD-" + secrets.token_hex(4).upper()
            try:
                with get_db() as connection, connection.cursor() as cursor:
                    call_procedure(
                        cursor,
                        "CALL sp_create_booking(%s,%s,%s,%s)",
                        (passenger_id, flight_id, seat, reference),
                    )
                flash(f"Booking confirmed. Reference: {reference}", "success")
                return redirect(url_for("bookings"))
            except pymysql.err.IntegrityError:
                flash("That seat is already reserved for this flight.", "error")
            except pymysql.MySQLError as error:
                logger.exception("Database error while creating booking")
                message = str(error).lower()
                if "seat" in message or "capacity" in message or "scheduled" in message:
                    flash(str(error), "error")
                else:
                    flash("Booking failed. Review the flight, passenger, and database setup.", "error")
                return render_template("book.html", flight=flight, passengers=passengers), 400
        return render_template("book.html", flight=flight, passengers=passengers)

    @app.get("/bookings")
    @login_required
    def bookings():
        user = session["user"]
        sql = """
            SELECT b.booking_id, b.booking_reference, b.booking_status, b.seat_number,
                   f.ticket_price AS total_fare, b.booking_date AS created_at,
                   p.passenger_name, f.flight_number,
                   origin.airport_code AS origin, destination.airport_code AS destination,
                   pay.payment_status
            FROM bookings b
            JOIN passengers p ON p.passenger_id=b.passenger_id
            JOIN flights f ON f.flight_id=b.flight_id
            JOIN airports origin ON origin.airport_id=f.source_airport
            JOIN airports destination ON destination.airport_id=f.destination_airport
            LEFT JOIN payments pay ON pay.booking_id=b.booking_id
        """
        params = ()
        if user["role"] == "passenger":
            sql += " WHERE b.passenger_id=%s"
            params = (user["passenger_id"],)
        elif user["role"] not in STAFF_ROLES:
            abort(403)
        sql += " ORDER BY b.booking_date DESC"
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while listing bookings")
            flash("Could not load bookings.", "error")
            return render_template("bookings.html", bookings=[]), 503
        return render_template("bookings.html", bookings=rows)

    @app.post("/cancel/<int:booking_id>")
    @login_required
    def cancel(booking_id):
        user = session["user"]
        if user["role"] == "passenger":
            try:
                with get_db() as connection, connection.cursor() as cursor:
                    cursor.execute(
                        """SELECT booking_id FROM bookings
                           WHERE booking_id=%s AND passenger_id=%s""",
                        (booking_id, user["passenger_id"]),
                    )
                    owns_booking = cursor.fetchone()
            except (pymysql.MySQLError, RuntimeError):
                logger.exception("Database error while checking booking ownership")
                flash("Could not verify this booking.", "error")
                return redirect(url_for("bookings"))
            if not owns_booking:
                abort(403)
        elif user["role"] not in STAFF_ROLES:
            abort(403)
        try:
            with get_db() as connection, connection.cursor() as cursor:
                call_procedure(cursor, "CALL sp_cancel_booking(%s)", (booking_id,))
            flash("Booking cancelled and payment marked refunded.", "success")
        except pymysql.MySQLError as error:
            logger.exception("Database error while cancelling booking")
            if "already cancelled" in str(error).lower():
                flash("This booking has already been cancelled.", "error")
            else:
                flash("Cancellation failed. Check the booking and database setup.", "error")
        return redirect(url_for("bookings"))

    @app.get("/reports")
    @roles_required(*STAFF_ROLES)
    def reports():
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """SELECT COALESCE(SUM(amount),0) AS total_revenue
                       FROM payments WHERE payment_status='Paid'"""
                )
                revenue = cursor.fetchone()["total_revenue"]
                cursor.execute(
                    """SELECT flight_number, origin, destination, capacity, booked_seats,
                              available_seats, occupancy_percent
                       FROM flight_occupancy_view ORDER BY departure_time"""
                )
                occupancy = cursor.fetchall()
                cursor.execute(
                    """SELECT DATE_FORMAT(b.booking_date,'%Y-%m') AS month,
                              SUM(CASE WHEN p.payment_status='Paid' THEN p.amount ELSE 0 END) AS revenue
                       FROM bookings b LEFT JOIN payments p ON p.booking_id=b.booking_id
                       GROUP BY DATE_FORMAT(b.booking_date,'%Y-%m') ORDER BY month DESC"""
                )
                monthly_revenue = cursor.fetchall()
                cursor.execute(
                    """SELECT p.passenger_id,p.passenger_name AS name,
                              COUNT(b.booking_id) AS bookings,
                              COALESCE(SUM(CASE WHEN pay.payment_status='Paid'
                                  THEN pay.amount ELSE 0 END),0) AS spending
                       FROM passengers p LEFT JOIN bookings b ON b.passenger_id=p.passenger_id
                       LEFT JOIN payments pay ON pay.booking_id=b.booking_id
                       GROUP BY p.passenger_id,p.passenger_name ORDER BY spending DESC"""
                )
                passenger_stats = cursor.fetchall()
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while loading reports")
            flash("Could not load reports.", "error")
            return render_template(
                "reports.html",
                revenue=0,
                occupancy=[],
                monthly_revenue=[],
                passenger_stats=[],
                reports_available=False,
            ), 503
        return render_template(
            "reports.html",
            revenue=revenue,
            occupancy=occupancy,
            monthly_revenue=monthly_revenue,
            passenger_stats=passenger_stats,
            reports_available=True,
        )

    @app.get("/passengers")
    @roles_required(*STAFF_ROLES)
    def passengers():
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """SELECT p.passenger_id,p.passenger_name AS name,p.email,p.phone,
                              COUNT(b.booking_id) AS booking_count
                       FROM passengers p LEFT JOIN bookings b ON b.passenger_id=p.passenger_id
                       GROUP BY p.passenger_id,p.passenger_name,p.email,p.phone
                       ORDER BY p.passenger_name"""
                )
                rows = cursor.fetchall()
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while listing passengers")
            flash("Could not load the passenger directory.", "error")
            return render_template(
                "passengers.html",
                passengers=[],
                passengers_available=False,
            ), 503
        return render_template(
            "passengers.html",
            passengers=rows,
            passengers_available=True,
        )

    @app.route("/users", methods=("GET", "POST"))
    @roles_required("admin")
    def users():
        error = None
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            role = request.form.get("role", "")
            if role not in ("staff", "passenger") or not name or len(password) < 10:
                error = "Provide a name, a valid role, and a password of at least 10 characters."
            else:
                try:
                    with get_db() as connection, connection.cursor() as cursor:
                        passenger_id = None
                        if role == "passenger":
                            cursor.execute(
                                """SELECT passenger_id FROM passengers
                                   WHERE LOWER(email)=LOWER(%s) LIMIT 1""",
                                (email,),
                            )
                            passenger = cursor.fetchone()
                            if passenger:
                                passenger_id = passenger["passenger_id"]
                            else:
                                cursor.execute(
                                    """INSERT INTO passengers(passenger_name,email)
                                       VALUES(%s,%s)""",
                                    (name, email),
                                )
                                passenger_id = cursor.lastrowid
                        cursor.execute(
                            """INSERT INTO app_users(name,email,password_hash,role,passenger_id)
                               VALUES(%s,%s,%s,%s,%s)""",
                            (name, email, generate_password_hash(password), role, passenger_id),
                        )
                    flash(f"{role.title()} account created.", "success")
                    return redirect(url_for("users"))
                except pymysql.err.IntegrityError:
                    error = "An account with that email already exists."
                except pymysql.MySQLError:
                    logger.exception("Database error while creating a user")
                    error = "Could not create the account. Check the database connection."
        users_available = True
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """SELECT user_id,name,email,role,is_active FROM app_users
                       ORDER BY role,name"""
                )
                rows = cursor.fetchall()
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while listing users")
            flash("Could not load user accounts.", "error")
            rows = []
            users_available = False
        return (
            render_template(
                "users.html",
                users=rows,
                error=error,
                users_available=users_available,
            ),
            200 if users_available else 503,
        )

    @app.post("/users/<int:user_id>/status")
    @roles_required("admin")
    def user_status(user_id):
        action = request.form.get("action", "")
        if action not in ("activate", "deactivate"):
            flash("Invalid passenger account action.", "error")
            return redirect(url_for("users"))

        is_active = action == "activate"
        try:
            with get_db() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """SELECT role,is_active FROM app_users
                       WHERE user_id=%s FOR UPDATE""",
                    (user_id,),
                )
                user = cursor.fetchone()
                if not user or user["role"] != "passenger":
                    flash("Only passenger accounts can be changed here.", "error")
                elif bool(user["is_active"]) == is_active:
                    state = "active" if is_active else "disabled"
                    flash(f"Passenger account is already {state}.", "success")
                else:
                    cursor.execute(
                        """UPDATE app_users SET is_active=%s
                           WHERE user_id=%s AND role='passenger'""",
                        (is_active, user_id),
                    )
                    if cursor.rowcount != 1:
                        raise RuntimeError("Passenger account status update did not affect one row.")
                    state = "activated" if is_active else "deactivated"
                    flash(f"Passenger account {state}.", "success")
        except (pymysql.MySQLError, RuntimeError):
            logger.exception("Database error while changing passenger account status")
            flash("Could not change passenger account status.", "error")
        return redirect(url_for("users"))
