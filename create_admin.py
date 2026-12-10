
from getpass import getpass
from werkzeug.security import generate_password_hash
from database import get_db_connection

print("\n========== AssignmentHub Admin Setup ==========\n")

full_name = input("Enter admin full name: ").strip()
email = input("Enter admin email: ").strip().lower()
password = getpass("Create admin password: ")
confirm_password = getpass("Confirm admin password: ")

if not full_name or not email:
    print("Name and email are required.")
    raise SystemExit

if len(password) < 8:
    print("Password must contain at least 8 characters.")
    raise SystemExit

if password != confirm_password:
    print("Passwords do not match.")
    raise SystemExit

connection = get_db_connection()

if connection is None:
    print("Database connection failed.")
    raise SystemExit

cursor = None

try:
    cursor = connection.cursor()

    cursor.execute(
        "SELECT user_id FROM users WHERE email = %s",
        (email,)
    )

    if cursor.fetchone():
        print("This email is already registered.")
        raise SystemExit

    hashed_password = generate_password_hash(password)

    cursor.execute("""
        INSERT INTO users
        (full_name, email, password, role, status)
        VALUES (%s, %s, %s, 'admin', 'active')
    """, (full_name, email, hashed_password))

    connection.commit()

    print("\nAdmin account created successfully!")
    print("Admin email:", email)
    print("Role: admin")

except Exception as error:
    connection.rollback()
    print("Admin creation failed:", error)

finally:
    if cursor:
        cursor.close()
    connection.close()
