from getpass import getpass
from pathlib import Path

import pymysql
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from app.db import get_db

load_dotenv(Path(__file__).resolve().parent / ".env")


def main():
    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip().lower()
    password = getpass("Admin password (10+ characters): ")
    confirmation = getpass("Confirm password: ")
    if not name or not email:
        raise SystemExit("Name and email are required.")
    if len(password) < 10:
        raise SystemExit("Password must contain at least 10 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        with get_db() as connection, connection.cursor() as cursor:
            cursor.execute(
                """INSERT INTO app_users(name,email,password_hash,role)
                   VALUES(%s,%s,%s,'admin')""",
                (name, email, generate_password_hash(password)),
            )
    except pymysql.err.IntegrityError as error:
        raise SystemExit("That email already has an account.") from error
    print("Administrator created.")


if __name__ == "__main__":
    main()
