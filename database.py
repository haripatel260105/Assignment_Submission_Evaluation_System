import certifi
import mysql.connector
from mysql.connector import Error
from config import Config


def get_db_connection():
    try:
        print("1. Attempting database connection...", flush=True)

        connection_options = {
            "host": Config.DB_HOST,
            "port": Config.DB_PORT,
            "user": Config.DB_USER,
            "password": Config.DB_PASSWORD,
            "database": Config.DB_NAME,
            "connection_timeout": 15,
            "use_pure": True
        }

        # Enable TLS for TiDB Cloud
        if Config.DB_SSL:
         connection_options["ssl_ca"] = certifi.where()
         connection_options["ssl_verify_cert"] = True
         connection_options["ssl_verify_identity"] = True

        connection = mysql.connector.connect(**connection_options)

        print("2. Connection attempt completed.", flush=True)

        if connection.is_connected():
            print("3. Database connected successfully.", flush=True)
            return connection

        connection.close()
        return None

    except Error as e:
        print("Database Connection Error:", e, flush=True)
        return None


def test_db_connection():
    print("4. Starting database test...", flush=True)

    connection = get_db_connection()

    if connection is None:
        return {
            "status": "error",
            "message": "Database connection failed!"
        }

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("SELECT DATABASE() AS database_name")
        result = cursor.fetchone()

        cursor.execute("SELECT VERSION() AS mysql_version")
        version = cursor.fetchone()

        cursor.execute("""
            SELECT COUNT(*) AS total_tables
            FROM information_schema.tables
            WHERE table_schema = DATABASE()
            AND table_type = 'BASE TABLE'
        """)
        table_result = cursor.fetchone()

        return {
            "status": "success",
            "message": "Database connection successful!",
            "database": result["database_name"],
            "mysql_version": version["mysql_version"],
            "total_tables": table_result["total_tables"]
        }

    except Error as e:
        return {
            "status": "error",
            "message": str(e)
        }

    finally:
        if cursor is not None:
            cursor.close()

        if connection.is_connected():
            connection.close()
