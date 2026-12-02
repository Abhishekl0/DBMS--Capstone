from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from app.db import get_db

load_dotenv(Path(__file__).resolve().parent / ".env")


def main():
    email = input("Admin email to reset: ").strip().lower()
    password = getpass("New admin password (10+ characters): ")
    confirmation = getpass("Confirm new password: ")

    if not email:
        raise SystemExit("Admin email is required.")
    if len(password) < 10:
        raise SystemExit("Password must contain at least 10 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    with get_db() as connection, connection.cursor() as cursor:
        cursor.execute(
            """UPDATE app_users SET password_hash=%s
               WHERE email=%s AND role='admin'""",
            (generate_password_hash(password), email),
        )
        if cursor.rowcount != 1:
            raise SystemExit("No administrator account found for that email.")

    print("Administrator password updated.")


if __name__ == "__main__":
    main()
