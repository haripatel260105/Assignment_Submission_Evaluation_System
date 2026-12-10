
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db_connection


class User(UserMixin):

    def __init__(self, user_id, full_name, email, password, role, status):
        self.id = user_id
        self.full_name = full_name
        self.email = email
        self.password_hash = password
        self.role = role
        self.status = status

    @staticmethod
    def get_by_id(user_id):
        connection = get_db_connection()

        if connection is None:
            return None

        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT user_id, full_name, email, password, role, status
                FROM users
                WHERE user_id = %s
            """, (user_id,))

            data = cursor.fetchone()

            if data and data["status"] == "active":
                return User(
                    data["user_id"],
                    data["full_name"],
                    data["email"],
                    data["password"],
                    data["role"],
                    data["status"]
                )

            return None

        finally:
            if cursor:
                cursor.close()
            connection.close()

    @staticmethod
    def get_by_email(email):
        connection = get_db_connection()

        if connection is None:
            return None

        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT user_id, full_name, email, password, role, status
                FROM users
                WHERE email = %s
            """, (email,))

            data = cursor.fetchone()

            if data and data["status"] == "active":
                return User(
                    data["user_id"],
                    data["full_name"],
                    data["email"],
                    data["password"],
                    data["role"],
                    data["status"]
                )

            return None

        finally:
            if cursor:
                cursor.close()
            connection.close()

    @staticmethod
    def register_student(full_name, email, enrollment_no, password):
        connection = get_db_connection()

        if connection is None:
            raise RuntimeError("Database connection failed.")

        cursor = None

        try:
            cursor = connection.cursor()

            hashed_password = generate_password_hash(password)

            connection.start_transaction()

            cursor.execute("""
                INSERT INTO users
                (full_name, email, password, role, status)
                VALUES (%s, %s, %s, 'student', 'active')
            """, (full_name, email, hashed_password))

            user_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO students
                (user_id, enrollment_no, class_id)
                VALUES (%s, %s, NULL)
            """, (user_id, enrollment_no))

            connection.commit()

            return user_id

        except Exception:
            connection.rollback()
            raise

        finally:
            if cursor:
                cursor.close()
            connection.close()

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
