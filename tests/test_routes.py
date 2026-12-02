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
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(self.client.get("/register").status_code, 200)

    def test_dashboard_redirects_when_signed_out(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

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
        self.assertIn(b"Deactivate", response.data)
        self.assertIn(b"Reactivate", response.data)

    def test_logout_requires_post(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user"] = {"id": 1, "role": "admin"}
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.client.post("/logout").status_code, 302)


if __name__ == "__main__":
    unittest.main()
