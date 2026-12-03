from contextlib import contextmanager
import unittest
from unittest.mock import patch

from app import create_app


class FakeUserStatusCursor:
    def __init__(self, user):
        self.user = user
        self.statements = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, sql, params=()):
        self.statements.append((sql, params))
        if sql.lstrip().startswith("UPDATE app_users SET is_active"):
            self.user["is_active"] = params[0]
            self.rowcount = 1

    def fetchone(self):
        return self.user

    def fetchall(self):
        return self.user if isinstance(self.user, list) else [self.user]


class FakeUserStatusConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def cursor(self):
        return self.fake_cursor


class FakeDashboardCursor:
    def __init__(self, totals):
        self.totals = iter(totals)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, sql, params=()):
        pass

    def fetchone(self):
        return {"total": next(self.totals)}


class FakeReportsCursor:
    def __init__(self, revenue, result_sets):
        self.revenue = revenue
        self.result_sets = iter(result_sets)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, sql, params=()):
        pass

    def fetchone(self):
        return {"total_revenue": self.revenue}

    def fetchall(self):
        return next(self.result_sets)


class RouteAccessTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-key",
                "WTF_CSRF_ENABLED": False,
            }
        )
        self.client = self.app.test_client()

    def test_public_pages_render_without_database(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"Find a flight.", home.data)
        self.assertIn(b"Search your next flight", home.data)
        self.assertIn(b'action="/flights"', home.data)
        self.assertIn(b"Popular destinations", home.data)
        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(self.client.get("/register").status_code, 200)

    def test_dashboard_redirects_when_signed_out(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_dashboard_renders_statistics_and_admin_shortcuts(self):
        cursor = FakeDashboardCursor([17, 7, 14, 37900])

        @contextmanager
        def fake_get_db():
            yield FakeUserStatusConnection(cursor)

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {
                "id": 1,
                "name": "AeroDesk Admin",
                "role": "admin",
            }

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Welcome back, AeroDesk Admin", response.data)
        self.assertIn(b"17", response.data)
        self.assertIn(b"Confirmed bookings", response.data)
        self.assertIn("₹37,900.00".encode(), response.data)
        self.assertIn(b"User access", response.data)
        self.assertIn(b'href="/reports"', response.data)

    def test_reports_render_analytics_and_formatted_revenue(self):
        cursor = FakeReportsCursor(
            37900,
            [
                [{
                    "flight_number": "AI101",
                    "origin": "DEL",
                    "destination": "BOM",
                    "capacity": 180,
                    "booked_seats": 4,
                    "available_seats": 176,
                    "occupancy_percent": 2.22,
                }],
                [{"month": "2026-12", "revenue": 5500}],
                [{"name": "Aarav Sharma", "bookings": 1, "spending": 5500}],
            ],
        )

        @contextmanager
        def fake_get_db():
            yield FakeUserStatusConnection(cursor)

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.get("/reports")

        self.assertEqual(response.status_code, 200)
        self.assertIn("₹37,900.00".encode(), response.data)
        self.assertIn(b"Monthly revenue", response.data)
        self.assertIn(b"AI101", response.data)
        self.assertIn(b"Aarav Sharma", response.data)

    def test_reports_show_error_state_when_database_is_unavailable(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", side_effect=RuntimeError("database unavailable")):
            response = self.client.get("/reports")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"Reports are unavailable", response.data)
        self.assertNotIn("₹0.00".encode(), response.data)

    def test_passenger_directory_renders_summary_and_contact_details(self):
        passengers = [{
            "passenger_id": 8,
            "name": "Aarav Sharma",
            "email": "aarav@example.test",
            "phone": "+91-9876543210",
            "booking_count": 2,
        }]
        cursor = FakeUserStatusCursor(passengers)

        @contextmanager
        def fake_get_db():
            yield FakeUserStatusConnection(cursor)

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.get("/passengers")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Passenger activity", response.data)
        self.assertIn(b"2", response.data)
        self.assertIn(b"Aarav Sharma", response.data)
        self.assertIn(b"aarav@example.test", response.data)
        self.assertIn(b"ID #8", response.data)

    def test_passenger_directory_shows_error_when_database_is_unavailable(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", side_effect=RuntimeError("database unavailable")):
            response = self.client.get("/passengers")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"Passenger directory unavailable", response.data)
        self.assertNotIn(b"No passenger records are available yet", response.data)

    def test_admin_navigation_includes_all_sections(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        for path in ("/flights", "/dashboard", "/bookings", "/reports", "/passengers", "/users"):
            with self.subTest(path=path):
                self.assertIn(f'href="{path}"'.encode(), response.data)

    def test_passenger_cannot_access_staff_views(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {
                "id": 3,
                "passenger_id": 8,
                "name": "Passenger",
                "email": "passenger@example.test",
                "role": "passenger",
            }
        self.assertEqual(self.client.get("/reports").status_code, 403)
        self.assertEqual(self.client.get("/passengers").status_code, 403)
        self.assertEqual(self.client.get("/users").status_code, 403)
        self.assertEqual(
            self.client.post("/users/7/status", data={"action": "deactivate"}).status_code,
            403,
        )

    def test_admin_can_deactivate_and_reactivate_passenger(self):
        user = {"role": "passenger", "is_active": True}
        cursor = FakeUserStatusCursor(user)
        connection = FakeUserStatusConnection(cursor)

        @contextmanager
        def fake_get_db():
            yield connection

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.post(
                "/users/7/status",
                data={"action": "deactivate"},
            )
            self.assertEqual(response.status_code, 302)
            self.assertFalse(user["is_active"])
            self.assertIn("UPDATE app_users SET is_active", cursor.statements[1][0])
            self.assertEqual(cursor.statements[1][1], (False, 7))

            response = self.client.post(
                "/users/7/status",
                data={"action": "activate"},
            )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(user["is_active"])
        self.assertEqual(cursor.statements[3][1], (True, 7))

    def test_admin_cannot_change_non_passenger_account(self):
        cursor = FakeUserStatusCursor({"role": "staff", "is_active": True})
        connection = FakeUserStatusConnection(cursor)

        @contextmanager
        def fake_get_db():
            yield connection

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.post(
                "/users/7/status",
                data={"action": "deactivate"},
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(cursor.statements), 1)

    def test_user_access_renders_passenger_status_actions(self):
        users = [
            {"user_id": 7, "name": "Active Passenger", "email": "active@example.test",
             "role": "passenger", "is_active": True},
            {"user_id": 8, "name": "Disabled Passenger", "email": "disabled@example.test",
             "role": "passenger", "is_active": False},
            {"user_id": 9, "name": "Staff", "email": "staff@example.test",
             "role": "staff", "is_active": True},
        ]
        cursor = FakeUserStatusCursor(users)
        connection = FakeUserStatusConnection(cursor)

        @contextmanager
        def fake_get_db():
            yield connection

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.get("/users")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Access overview", response.data)
        self.assertIn(b"Total accounts", response.data)
        self.assertIn(b"Deactivate", response.data)
        self.assertIn(b"Reactivate", response.data)

    def test_user_access_shows_unavailable_state_when_database_fails(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", side_effect=RuntimeError("database unavailable")):
            response = self.client.get("/users")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"Account list unavailable", response.data)

    def test_bookings_page_does_not_render_cancel_action(self):
        bookings = [{
            "booking_id": 1,
            "booking_reference": "AD-TEST01",
            "booking_status": "Confirmed",
            "seat_number": "12A",
            "total_fare": 5500,
            "created_at": "2026-12-03",
            "passenger_name": "Passenger",
            "flight_number": "AI101",
            "origin": "DEL",
            "destination": "BOM",
            "payment_status": "Paid",
        }]
        cursor = FakeUserStatusCursor(bookings)
        connection = FakeUserStatusConnection(cursor)

        @contextmanager
        def fake_get_db():
            yield connection

        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}

        with patch("app.routes.get_db", fake_get_db):
            response = self.client.get("/bookings")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"/cancel/", response.data)
        self.assertIn(b"Reservation activity", response.data)
        self.assertIn(b"1 booking", response.data)
        self.assertIn(b"Confirmed", response.data)
        self.assertIn(b"Paid", response.data)
        self.assertIn("₹5,500.00".encode(), response.data)
        self.assertIn(b"AD-TEST01", response.data)

    def test_logout_requires_post(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.client.post("/logout").status_code, 302)


if __name__ == "__main__":
    unittest.main()
