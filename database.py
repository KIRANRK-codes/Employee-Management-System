
import sqlite3
from werkzeug.security import generate_password_hash

DATABASE = "employee.db"


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database():
    conn = get_db_connection()

    # Create users table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    # Create employees table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            department TEXT,
            designation TEXT,
            salary REAL,
            joining_date TEXT,
            status TEXT NOT NULL DEFAULT 'Active'
                CHECK (status IN ('Active', 'Inactive')),
            image_filename TEXT
        )
    """)

    employee_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(employees)")
    }
    if "status" not in employee_columns:
        conn.execute("""
            ALTER TABLE employees
            ADD COLUMN status TEXT NOT NULL DEFAULT 'Active'
                CHECK (status IN ('Active', 'Inactive'))
        """)
    if "image_filename" not in employee_columns:
        conn.execute("""
            ALTER TABLE employees
            ADD COLUMN image_filename TEXT
        """)

    # Create default admin account if it doesn't exist
    admin = conn.execute(
        "SELECT id FROM users WHERE username = ?",
        ("admin",)
    ).fetchone()

    if admin is None:
        password_hash = generate_password_hash("Admin@123")

        conn.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            ("admin", password_hash)
        )

    conn.commit()
    conn.close()
