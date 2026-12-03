import os
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor


def connect():
    host = os.getenv("DB_HOST") or os.getenv("MYSQLHOST")
    port = os.getenv("DB_PORT") or os.getenv("MYSQLPORT") or "3306"
    database = os.getenv("DB_NAME") or os.getenv("MYSQLDATABASE")
    user = os.getenv("DB_USER") or os.getenv("MYSQLUSER")
    password = os.getenv("DB_PASSWORD") or os.getenv("MYSQLPASSWORD")

    required = {
        "DB_HOST/MYSQLHOST": host,
        "DB_NAME/MYSQLDATABASE": database,
        "DB_USER/MYSQLUSER": user,
        "DB_PASSWORD/MYSQLPASSWORD": password,
    }
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise RuntimeError(
            "Missing database configuration: " + ", ".join(missing) + ". Set these in .env."
        )
    return pymysql.connect(
        host=host,
        port=int(port),
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
        connect_timeout=5,
    )


@contextmanager
def get_db():
    connection = connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
