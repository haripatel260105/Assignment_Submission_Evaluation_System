from database import get_db_connection
from cloudinary_storage import (
    get_cloudinary_download_url,
    upload_to_cloudinary,
    delete_cloudinary_file,
    is_cloudinary_file,
)
from werkzeug.security import generate_password_hash
from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort, current_app,
    send_from_directory,send_file
)
from io import BytesIO
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak
)
from xml.sax.saxutils import escape
import os
import uuid

from werkzeug.utils import secure_filename
from datetime import datetime

from flask_login import (
    login_user, logout_user,
    login_required, current_user
)


from functools import wraps
from email_validator import validate_email, EmailNotValidError

from models.user import User


auth = Blueprint("auth", __name__)



# ==========================================
# GLOBAL UNREAD NOTIFICATION COUNT
# ==========================================

@auth.app_context_processor
def inject_unread_notification_count():

    unread_notification_count = 0

    if current_user.is_authenticated:

        connection = None
        cursor = None

        try:
            connection = get_db_connection()

            if connection is not None:
                cursor = connection.cursor()

                cursor.execute("""
                    SELECT COUNT(*)
                    FROM notifications
                    WHERE user_id = %s
                      AND is_read = 0
                """, (current_user.id,))

                result = cursor.fetchone()

                if result:
                    unread_notification_count = result[0]

        except Exception as error:
            print("Unread Notification Count Error:", error)

        finally:
            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return {
        "unread_notification_count": unread_notification_count
    }


# ==========================================
# NOTIFICATION HELPER
# ==========================================

def create_notification(user_id, title, message):
    """
    Create a notification for a specific user.
    """

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO notifications
                (user_id, title, message)
            VALUES (%s, %s, %s)
        """, (user_id, title, message))

        connection.commit()

        return True

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()



def role_required(*roles):

    def decorator(function):

        @wraps(function)
        @login_required
        def wrapper(*args, **kwargs):

            if current_user.role not in roles:
                abort(403)

            return function(*args, **kwargs)

        return wrapper

    return decorator


@auth.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        enrollment_no = request.form.get("enrollment_no", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([full_name, email, enrollment_no, password, confirm_password]):
            flash("Please fill in all fields.", "danger")
            return render_template("auth/register.html")

        if len(full_name) > 100:
            flash("Name must not exceed 100 characters.", "danger")
            return render_template("auth/register.html")

        if len(enrollment_no) > 50:
            flash("Enrollment number is too long.", "danger")
            return render_template("auth/register.html")

        try:
            validate_email(email)
        except EmailNotValidError:
            flash("Please enter a valid email address.", "danger")
            return render_template("auth/register.html")

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
            return render_template("auth/register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/register.html")

        try:
            if User.get_by_email(email):
                flash("This email is already registered.", "warning")
                return render_template("auth/register.html")

            User.register_student(
                full_name,
                email,
                enrollment_no,
                password
            )

            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("auth.login"))

        except Exception as error:
            print("Registration Error:", error)
            flash(
                "Registration could not be completed. Check whether the email or enrollment number already exists.",
                "danger"
            )

    return render_template("auth/register.html")


@auth.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter your email and password.", "danger")
            return render_template("auth/login.html")

        user = User.get_by_email(email)

        if user and user.check_password(password)and user.status == "active":

            login_user(user)

            flash(
                f"Welcome back, {user.full_name}!",
                "success"
            )

            next_page = request.args.get("next")

            # Only allow local application paths.
            if next_page and next_page.startswith("/") and not next_page.startswith("//"):
                return redirect(next_page)

            return redirect(url_for("auth.dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("auth/login.html")



def get_student_dashboard_stats(user_id):
    """Return dashboard statistics for one student."""

    stats = {
        "available_assignments": 0,
        "submitted_assignments": 0,
        "pending_assignments": 0,
        "evaluated_assignments": 0
    }

    connection = get_db_connection()

    if connection is None:
        return stats

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        # Available assignments for the student's assigned/enrolled classes
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM assignments a
            WHERE a.status = 'published'
              AND a.due_date >= NOW()
              AND (
                    a.class_id = (
                        SELECT s.class_id
                        FROM students s
                        WHERE s.user_id = %s
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM enrollments e
                        JOIN students s ON s.student_id = e.student_id
                        WHERE s.user_id = %s
                          AND e.class_id = a.class_id
                    )
              )
        """, (user_id, user_id))

        stats["available_assignments"] = cursor.fetchone()["total"]

        # Total submissions made by the student
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM submissions sub
            JOIN students s ON s.student_id = sub.student_id
            WHERE s.user_id = %s
        """, (user_id,))

        stats["submitted_assignments"] = cursor.fetchone()["total"]

        # Assignments still awaiting submission
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM assignments a
            WHERE a.status = 'published'
              AND a.due_date >= NOW()
              AND (
                    a.class_id = (
                        SELECT s.class_id
                        FROM students s
                        WHERE s.user_id = %s
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM enrollments e
                        JOIN students s ON s.student_id = e.student_id
                        WHERE s.user_id = %s
                          AND e.class_id = a.class_id
                    )
              )
              AND NOT EXISTS (
                    SELECT 1
                    FROM submissions sub
                    JOIN students s ON s.student_id = sub.student_id
                    WHERE s.user_id = %s
                      AND sub.assignment_id = a.assignment_id
              )
        """, (user_id, user_id, user_id))

        stats["pending_assignments"] = cursor.fetchone()["total"]

        # Submissions that have been evaluated
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM evaluations ev
            JOIN submissions sub ON sub.submission_id = ev.submission_id
            JOIN students s ON s.student_id = sub.student_id
            WHERE s.user_id = %s
        """, (user_id,))

        stats["evaluated_assignments"] = cursor.fetchone()["total"]

        return stats

    except Exception as error:
        print("Student Dashboard Statistics Error:", error)
        return stats

    finally:
        if cursor:
            cursor.close()
        connection.close()


@auth.route("/dashboard")
@login_required
def dashboard():

    if current_user.role == "admin":
        return redirect(url_for("auth.admin_dashboard"))

    if current_user.role == "teacher":
        return redirect(url_for("auth.teacher_dashboard"))

    if current_user.role == "student":
        return redirect(url_for("auth.student_dashboard"))

    abort(403)




@auth.route("/student/dashboard")
@role_required("student")
def student_dashboard():

    stats = get_student_dashboard_stats(current_user.id)

    recent_notifications = []

    connection = None
    cursor = None

    try:
        connection = get_db_connection()

        if connection is not None:

            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT
                    notification_id,
                    title,
                    message,
                    is_read,
                    created_at
                FROM notifications
                WHERE user_id = %s
                ORDER BY created_at DESC, notification_id DESC
                LIMIT 5
            """, (current_user.id,))

            recent_notifications = cursor.fetchall()

    except Exception as error:
        print("Dashboard Notification Error:", error)

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()

    return render_template(
        "dashboard.html",
        title="Student Dashboard",
        dashboard_role="student",
        dashboard_stats=stats,
        recent_notifications=recent_notifications
    )



@auth.route("/teacher/dashboard")
@role_required("teacher")
def teacher_dashboard():

    connection = get_db_connection()

    dashboard_stats = {
        "my_assignments": 0,
        "submissions_received": 0,
        "pending_evaluation": 0,
        "evaluated": 0
    }

    if connection is None:
        flash("Database connection failed.", "danger")

        return render_template(
            "dashboard.html",
            title="Teacher Dashboard",
            dashboard_role="teacher",
            dashboard_stats=dashboard_stats
        )

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        # Find the logged-in teacher's teacher_id.
        cursor.execute("""
            SELECT teacher_id
            FROM teachers
            WHERE user_id = %s
        """, (current_user.id,))

        teacher = cursor.fetchone()

        if not teacher:
            flash("Teacher profile not found.", "danger")

        else:
            teacher_id = teacher["teacher_id"]

            # Count assignments, submissions and evaluations.
            cursor.execute("""
                SELECT

                    (
                        SELECT COUNT(*)
                        FROM assignments a
                        WHERE a.teacher_id = %s
                    ) AS my_assignments,

                    (
                        SELECT COUNT(*)
                        FROM submissions sub
                        JOIN assignments a
                            ON a.assignment_id = sub.assignment_id
                        WHERE a.teacher_id = %s
                    ) AS submissions_received,

                    (
                        SELECT COUNT(*)
                        FROM submissions sub
                        JOIN assignments a
                            ON a.assignment_id = sub.assignment_id
                        LEFT JOIN evaluations ev
                            ON ev.submission_id = sub.submission_id
                        WHERE a.teacher_id = %s
                          AND ev.evaluation_id IS NULL
                    ) AS pending_evaluation,

                    (
                        SELECT COUNT(*)
                        FROM evaluations ev
                        JOIN submissions sub
                            ON sub.submission_id = ev.submission_id
                        JOIN assignments a
                            ON a.assignment_id = sub.assignment_id
                        WHERE a.teacher_id = %s
                    ) AS evaluated

            """, (
                teacher_id,
                teacher_id,
                teacher_id,
                teacher_id
            ))

            dashboard_stats = cursor.fetchone()

    except Exception as error:
        print("Teacher Dashboard Statistics Error:", error)
        flash("Unable to load dashboard statistics.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    return render_template(
        "dashboard.html",
        title="Teacher Dashboard",
        dashboard_role="teacher",
        dashboard_stats=dashboard_stats
    )





@auth.route("/admin/dashboard")
@role_required("admin")
def admin_dashboard():

    dashboard_stats = {
        "total_students": 0,
        "total_teachers": 0,
        "total_assignments": 0,
        "total_submissions": 0
    }

    analytics = {
        "students": 0,
        "teachers": 0,
        "published": 0,
        "draft": 0,
        "closed": 0,
        "submitted": 0,
        "late": 0,
        "evaluated": 0
    }

    connection = get_db_connection()

    if connection:
        cursor = connection.cursor()

        try:
            # Dashboard statistics
            cursor.execute("""
                SELECT COUNT(*) FROM users
                WHERE role = 'student'
            """)
            dashboard_stats["total_students"] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM teachers t
                JOIN users u ON t.user_id = u.user_id
                WHERE u.role = 'teacher'
            """)
            dashboard_stats["total_teachers"] = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM assignments")
            dashboard_stats["total_assignments"] = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM submissions")
            dashboard_stats["total_submissions"] = cursor.fetchone()[0]

            # User distribution
            analytics["students"] = dashboard_stats["total_students"]
            analytics["teachers"] = dashboard_stats["total_teachers"]

            # Assignment status
            cursor.execute("""
                SELECT
                    SUM(status = 'published') AS published,
                    SUM(status = 'draft') AS draft,
                    SUM(status = 'closed') AS closed
                FROM assignments
            """)
            assignment_data = cursor.fetchone()

            if assignment_data:
                analytics["published"] = assignment_data[0] or 0
                analytics["draft"] = assignment_data[1] or 0
                analytics["closed"] = assignment_data[2] or 0

            # Submission status
            cursor.execute("""
                SELECT
                    SUM(status = 'submitted') AS submitted,
                    SUM(status = 'late') AS late,
                    SUM(status = 'evaluated') AS evaluated
                FROM submissions
            """)
            submission_data = cursor.fetchone()

            if submission_data:
                analytics["submitted"] = submission_data[0] or 0
                analytics["late"] = submission_data[1] or 0
                analytics["evaluated"] = submission_data[2] or 0

        except Exception as e:
            print("Admin dashboard analytics error:", e)

        finally:
            cursor.close()
            connection.close()

    return render_template(
        "dashboard.html",
        title="Admin Dashboard",
        dashboard_role="admin",
        dashboard_stats=dashboard_stats,
        analytics=analytics
    )



@auth.route("/admin/courses", methods=["GET", "POST"])
@role_required("admin")
def admin_courses():

    if request.method == "POST":
        course_name = request.form.get("course_name", "").strip()
        course_code = request.form.get("course_code", "").strip().upper()
        description = request.form.get("description", "").strip()

        if not course_name or not course_code:
            flash("Course name and course code are required.", "danger")
            return redirect(url_for("auth.admin_courses"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return redirect(url_for("auth.admin_courses"))

        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO courses
                (course_name, course_code, description)
                VALUES (%s, %s, %s)
            """, (course_name, course_code, description))

            connection.commit()
            flash("Course added successfully!", "success")

        except Exception as error:
            connection.rollback()
            print("Course Creation Error:", error)

            if "Duplicate entry" in str(error):
                flash("This course code already exists.", "warning")
            else:
                flash("Unable to add course. Please try again.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

        return redirect(url_for("auth.admin_courses"))

    courses = []
    connection = get_db_connection()

    if connection is not None:
        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT course_id, course_name, course_code,
                       description, created_at
                FROM courses
                ORDER BY course_id DESC
            """)
            courses = cursor.fetchall()

        except Exception as error:
            print("Course Loading Error:", error)
            flash("Unable to load courses.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

    return render_template(
        "admin/courses.html",
        courses=courses
    )



# ==========================================
# ADMIN CLASS MANAGEMENT
# ==========================================

@auth.route("/admin/classes", methods=["GET", "POST"])
@role_required("admin")
def admin_classes():

    if request.method == "POST":

        course_id = request.form.get("course_id", type=int)
        class_name = request.form.get("class_name", "").strip()
        section = request.form.get("section", "").strip()
        academic_year = request.form.get("academic_year", "").strip()

        if not course_id or not class_name:
            flash("Course and class name are required.", "danger")
            return redirect(url_for("auth.admin_classes"))

        if len(class_name) > 100 or len(section) > 30 or len(academic_year) > 20:
            flash("One or more fields exceed the allowed length.", "danger")
            return redirect(url_for("auth.admin_classes"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return redirect(url_for("auth.admin_classes"))

        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                "SELECT course_id FROM courses WHERE course_id = %s",
                (course_id,)
            )

            if cursor.fetchone() is None:
                flash("Please select a valid course.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO classes
                    (course_id, class_name, section, academic_year)
                    VALUES (%s, %s, %s, %s)
                """, (course_id, class_name, section or None,
                      academic_year or None))

                connection.commit()
                flash("Class created successfully!", "success")

        except Exception as error:
            connection.rollback()
            print("Class Creation Error:", error)
            flash("Unable to create class. Please try again.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

        return redirect(url_for("auth.admin_classes"))

    classes = []
    courses = []

    connection = get_db_connection()

    if connection is not None:
        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT c.class_id, c.course_id, c.class_name,
                       c.section, c.academic_year,
                       co.course_name, co.course_code
                FROM classes c
                JOIN courses co ON co.course_id = c.course_id
                ORDER BY c.class_id DESC
            """)

            classes = cursor.fetchall()

            cursor.execute("""
                SELECT course_id, course_name, course_code
                FROM courses
                ORDER BY course_name
            """)

            courses = cursor.fetchall()

        except Exception as error:
            print("Class Loading Error:", error)
            flash("Unable to load class information.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

    return render_template(
        "admin/classes.html",
        classes=classes,
        courses=courses,
        edit_class=None
    )


@auth.route("/admin/classes/edit/<int:class_id>", methods=["GET", "POST"])
@role_required("admin")
def edit_class(class_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_classes"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT class_id, course_id, class_name,
                   section, academic_year
            FROM classes
            WHERE class_id = %s
        """, (class_id,))

        edit_class_data = cursor.fetchone()

        if not edit_class_data:
            flash("Class not found.", "warning")
            return redirect(url_for("auth.admin_classes"))

        if request.method == "POST":

            course_id = request.form.get("course_id", type=int)
            class_name = request.form.get("class_name", "").strip()
            section = request.form.get("section", "").strip()
            academic_year = request.form.get("academic_year", "").strip()

            if not course_id or not class_name:
                flash("Course and class name are required.", "danger")
            elif (
                len(class_name) > 100
                or len(section) > 30
                or len(academic_year) > 20
            ):
                flash("One or more fields exceed the allowed length.", "danger")
            else:
                cursor.execute(
                    "SELECT course_id FROM courses WHERE course_id = %s",
                    (course_id,)
                )

                if cursor.fetchone() is None:
                    flash("Please select a valid course.", "danger")
                else:
                    cursor.execute("""
                        UPDATE classes
                        SET course_id = %s,
                            class_name = %s,
                            section = %s,
                            academic_year = %s
                        WHERE class_id = %s
                    """, (
                        course_id,
                        class_name,
                        section or None,
                        academic_year or None,
                        class_id
                    ))

                    connection.commit()
                    flash("Class updated successfully!", "success")
                    return redirect(url_for("auth.admin_classes"))

        cursor.execute("""
            SELECT course_id, course_name, course_code
            FROM courses
            ORDER BY course_name
        """)

        courses = cursor.fetchall()

        cursor.execute("""
            SELECT c.class_id, c.course_id, c.class_name,
                   c.section, c.academic_year,
                   co.course_name, co.course_code
            FROM classes c
            JOIN courses co ON co.course_id = c.course_id
            ORDER BY c.class_id DESC
        """)

        classes = cursor.fetchall()

        return render_template(
            "admin/classes.html",
            classes=classes,
            courses=courses,
            edit_class=edit_class_data
        )

    except Exception as error:
        connection.rollback()
        print("Class Update Error:", error)
        flash("Unable to process class details.", "danger")
        return redirect(url_for("auth.admin_classes"))

    finally:
        if cursor:
            cursor.close()
        connection.close()


@auth.route("/admin/classes/delete/<int:class_id>", methods=["POST"])
@role_required("admin")
def delete_class(class_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_classes"))

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            "DELETE FROM classes WHERE class_id = %s",
            (class_id,)
        )

        if cursor.rowcount == 0:
            flash("Class not found.", "warning")
        else:
            connection.commit()
            flash("Class deleted successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Class Deletion Error:", error)
        flash(
            "This class cannot be deleted because it may be linked to students, "
            "assignments or other academic records.",
            "warning"
        )

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return redirect(url_for("auth.admin_classes"))



@auth.route("/admin/subjects", methods=["GET", "POST"])
@role_required("admin")
def admin_subjects():
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":
        subject_name = request.form.get("subject_name", "").strip()
        subject_code = request.form.get("subject_code", "").strip().upper()
        description = request.form.get("description", "").strip()
        course_id = request.form.get("course_id", "").strip()

        if not subject_name or not course_id:
            flash("Subject name and course are required.", "danger")
        else:
            try:
                cursor.execute(
                    """
                    INSERT INTO subjects
                    (course_id, subject_name, subject_code, description)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        course_id,
                        subject_name,
                        subject_code or None,
                        description or None
                    )
                )
                connection.commit()
                flash("Subject added successfully!", "success")

            except Exception as e:
                connection.rollback()
                if getattr(e, "errno", None) == 1062:
                    flash("This subject code already exists.", "warning")
                else:
                    flash("Unable to add subject. Please check the selected course.", "danger")

        cursor.close()
        connection.close()
        return redirect(url_for("auth.admin_subjects"))

    cursor.execute("SELECT * FROM courses ORDER BY course_name")
    courses = cursor.fetchall()

    cursor.execute("""
        SELECT
            s.subject_id,
            s.course_id,
            s.subject_name,
            s.subject_code,
            s.description,
            c.course_name,
            c.course_code
        FROM subjects s
        JOIN courses c ON s.course_id = c.course_id
        ORDER BY s.subject_id DESC
    """)
    subjects = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/subjects.html",
        courses=courses,
        subjects=subjects
    )


@auth.route("/admin/subjects/edit/<int:subject_id>", methods=["GET", "POST"])
@role_required("admin")
def edit_subject(subject_id):
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_subjects"))

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":
        subject_name = request.form.get("subject_name", "").strip()
        subject_code = request.form.get("subject_code", "").strip().upper()
        description = request.form.get("description", "").strip()
        course_id = request.form.get("course_id", "").strip()

        if not subject_name or not course_id:
            flash("Subject name and course are required.", "danger")
        else:
            try:
                cursor.execute(
                    """
                    UPDATE subjects
                    SET course_id=%s,
                        subject_name=%s,
                        subject_code=%s,
                        description=%s
                    WHERE subject_id=%s
                    """,
                    (
                        course_id,
                        subject_name,
                        subject_code or None,
                        description or None,
                        subject_id
                    )
                )
                connection.commit()
                flash("Subject updated successfully!", "success")

            except Exception as e:
                connection.rollback()
                if getattr(e, "errno", None) == 1062:
                    flash("This subject code is already in use.", "warning")
                else:
                    flash("Unable to update subject. Please check the details.", "danger")

        cursor.close()
        connection.close()
        return redirect(url_for("auth.admin_subjects"))

    cursor.execute(
        "SELECT * FROM subjects WHERE subject_id=%s",
        (subject_id,)
    )
    subject = cursor.fetchone()

    cursor.execute("SELECT * FROM courses ORDER BY course_name")
    courses = cursor.fetchall()

    cursor.close()
    connection.close()

    if not subject:
        flash("Subject not found.", "danger")
        return redirect(url_for("auth.admin_subjects"))

    return render_template(
        "admin/subjects.html",
        subject=subject,
        courses=courses,
        subjects=[],
        edit_mode=True
    )


@auth.route("/admin/subjects/delete/<int:subject_id>", methods=["POST"])
@role_required("admin")
def delete_subject(subject_id):
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_subjects"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            "DELETE FROM subjects WHERE subject_id=%s",
            (subject_id,)
        )
        connection.commit()

        if cursor.rowcount:
            flash("Subject deleted successfully.", "success")
        else:
            flash("Subject not found.", "warning")

    except Exception as e:
        connection.rollback()
        if getattr(e, "errno", None) == 1451:
            flash(
                "This subject cannot be deleted because it is linked to existing academic records.",
                "warning"
            )
        else:
            flash("Unable to delete subject.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("auth.admin_subjects"))



# ==========================================
# ADMIN - TEACHER MANAGEMENT
# ==========================================

@auth.route("/admin/teachers", methods=["GET", "POST"])
@role_required("admin")
def admin_teachers():
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        employee_id = request.form.get("employee_id", "").strip().upper()
        department = request.form.get("department", "").strip()

        if not all([full_name, email, password, employee_id]):
            flash("Please fill in all required fields.", "danger")

        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")

        else:
            try:
                hashed_password = generate_password_hash(password)

                cursor.execute(
                    """
                    INSERT INTO users
                    (full_name, email, password, role, status)
                    VALUES (%s, %s, %s, 'teacher', 'active')
                    """,
                    (full_name, email, hashed_password)
                )

                user_id = cursor.lastrowid

                cursor.execute(
                    """
                    INSERT INTO teachers
                    (user_id, employee_id, department)
                    VALUES (%s, %s, %s)
                    """,
                    (user_id, employee_id, department or None)
                )

                connection.commit()
                flash("Teacher account created successfully!", "success")

            except Exception as e:
                connection.rollback()

                if getattr(e, "errno", None) == 1062:
                    flash(
                        "Email or Employee ID already exists.",
                        "warning"
                    )
                else:
                    print("Teacher creation error:", e)
                    flash("Unable to create teacher account.", "danger")

        cursor.close()
        connection.close()
        return redirect(url_for("auth.admin_teachers"))

    cursor.execute("""
        SELECT
            t.teacher_id,
            t.user_id,
            t.employee_id,
            t.department,
            u.full_name,
            u.email,
            u.status,
            u.created_at
        FROM teachers t
        JOIN users u ON t.user_id = u.user_id
        ORDER BY t.teacher_id DESC
    """)

    teachers = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/teachers.html",
        teachers=teachers
    )


@auth.route("/admin/teachers/edit/<int:teacher_id>",
            methods=["GET", "POST"])
@role_required("admin")
def edit_teacher(teacher_id):
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_teachers"))

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        employee_id = request.form.get("employee_id", "").strip().upper()
        department = request.form.get("department", "").strip()

        if not all([full_name, email, employee_id]):
            flash("Please fill in all required fields.", "danger")
        else:
            try:
                cursor.execute(
                    """
                    SELECT user_id
                    FROM teachers
                    WHERE teacher_id = %s
                    """,
                    (teacher_id,)
                )
                teacher_record = cursor.fetchone()

                if not teacher_record:
                    flash("Teacher not found.", "danger")
                else:
                    user_id = teacher_record["user_id"]

                    cursor.execute(
                        """
                        UPDATE users
                        SET full_name=%s, email=%s
                        WHERE user_id=%s AND role='teacher'
                        """,
                        (full_name, email, user_id)
                    )

                    cursor.execute(
                        """
                        UPDATE teachers
                        SET employee_id=%s, department=%s
                        WHERE teacher_id=%s
                        """,
                        (
                            employee_id,
                            department or None,
                            teacher_id
                        )
                    )

                    connection.commit()
                    flash("Teacher details updated successfully!", "success")

            except Exception as e:
                connection.rollback()

                if getattr(e, "errno", None) == 1062:
                    flash("Email or Employee ID is already in use.", "warning")
                else:
                    print("Teacher update error:", e)
                    flash("Unable to update teacher details.", "danger")

        cursor.close()
        connection.close()
        return redirect(url_for("auth.admin_teachers"))

    cursor.execute("""
        SELECT
            t.teacher_id,
            t.employee_id,
            t.department,
            u.full_name,
            u.email
        FROM teachers t
        JOIN users u ON t.user_id = u.user_id
        WHERE t.teacher_id=%s
    """, (teacher_id,))

    teacher = cursor.fetchone()

    cursor.close()
    connection.close()

    if not teacher:
        flash("Teacher not found.", "danger")
        return redirect(url_for("auth.admin_teachers"))

    return render_template(
        "admin/teachers.html",
        teachers=[],
        teacher=teacher,
        edit_mode=True
    )


@auth.route("/admin/teachers/status/<int:user_id>",
            methods=["POST"])
@role_required("admin")
def toggle_teacher_status(user_id):
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_teachers"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT status
            FROM users
            WHERE user_id=%s AND role='teacher'
            """,
            (user_id,)
        )
        teacher = cursor.fetchone()

        if not teacher:
            flash("Teacher account not found.", "danger")
        else:
            new_status = (
                "inactive"
                if teacher["status"] == "active"
                else "active"
            )

            cursor.execute(
                """
                UPDATE users
                SET status=%s
                WHERE user_id=%s AND role='teacher'
                """,
                (new_status, user_id)
            )

            connection.commit()
            flash(
                f"Teacher account {new_status} successfully.",
                "success"
            )

    except Exception as e:
        connection.rollback()
        print("Teacher status error:", e)
        flash("Unable to change teacher status.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("auth.admin_teachers"))


@auth.route("/admin/teachers/delete/<int:teacher_id>",
            methods=["POST"])
@role_required("admin")
def delete_teacher(teacher_id):
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_teachers"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT user_id FROM teachers WHERE teacher_id=%s",
            (teacher_id,)
        )
        teacher = cursor.fetchone()

        if not teacher:
            flash("Teacher not found.", "warning")
        else:
            user_id = teacher["user_id"]

            # Prevent deletion if the teacher has academic records.
            cursor.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM teacher_subjects
                     WHERE teacher_id=%s) AS subject_count,
                    (SELECT COUNT(*) FROM assignments
                     WHERE teacher_id=%s) AS assignment_count,
                    (SELECT COUNT(*) FROM evaluations
                     WHERE teacher_id=%s) AS evaluation_count
                """,
                (teacher_id, teacher_id, teacher_id)
            )

            linked_records = cursor.fetchone()

            if any(linked_records.values()):
                flash(
                    "Cannot delete this teacher because academic records are linked. "
                    "You can deactivate the account instead.",
                    "warning"
                )
            else:
                cursor.execute(
                    "DELETE FROM teachers WHERE teacher_id=%s",
                    (teacher_id,)
                )

                cursor.execute(
                    """
                    DELETE FROM users
                    WHERE user_id=%s AND role='teacher'
                    """,
                    (user_id,)
                )

                connection.commit()
                flash("Teacher account deleted successfully.", "success")

    except Exception as e:
        connection.rollback()
        print("Teacher deletion error:", e)
        flash("Unable to delete teacher account.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("auth.admin_teachers"))



# ==========================================
# ADMIN - TEACHER SUBJECT ASSIGNMENT
# ==========================================

@auth.route("/admin/teacher-subjects", methods=["GET", "POST"])
@role_required("admin")
def admin_teacher_subjects():
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":
        teacher_id = request.form.get("teacher_id", "").strip()
        subject_id = request.form.get("subject_id", "").strip()
        class_id = request.form.get("class_id", "").strip()

        if not all([teacher_id, subject_id, class_id]):
            flash("Please select teacher, subject and class.", "danger")
        else:
            try:
                # Verify active teacher.
                cursor.execute("""
                    SELECT t.teacher_id
                    FROM teachers t
                    JOIN users u ON t.user_id = u.user_id
                    WHERE t.teacher_id = %s
                    AND u.status = 'active'
                    AND u.role = 'teacher'
                """, (teacher_id,))

                teacher = cursor.fetchone()

                if not teacher:
                    flash("Please select a valid active teacher.", "danger")
                else:
                    # Verify that the subject belongs to the
                    # course associated with the selected class.
                    cursor.execute("""
                        SELECT s.subject_id
                        FROM subjects s
                        JOIN classes c ON s.course_id = c.course_id
                        WHERE s.subject_id = %s
                        AND c.class_id = %s
                    """, (subject_id, class_id))

                    valid_subject = cursor.fetchone()

                    if not valid_subject:
                        flash(
                            "Selected subject does not belong to the class course.",
                            "danger"
                        )
                    else:
                        cursor.execute("""
                            INSERT INTO teacher_subjects
                            (teacher_id, subject_id, class_id)
                            VALUES (%s, %s, %s)
                        """, (teacher_id, subject_id, class_id))

                        connection.commit()
                        flash(
                            "Teacher assigned to subject successfully!",
                            "success"
                        )

            except Exception as e:
                connection.rollback()

                if getattr(e, "errno", None) == 1062:
                    flash(
                        "This teacher is already assigned to this subject and class.",
                        "warning"
                    )
                else:
                    print("Teacher assignment error:", e)
                    flash("Unable to create teacher assignment.", "danger")

        cursor.close()
        connection.close()
        return redirect(url_for("auth.admin_teacher_subjects"))

    # Fetch active teachers.
    cursor.execute("""
        SELECT
            t.teacher_id,
            t.employee_id,
            u.full_name
        FROM teachers t
        JOIN users u ON t.user_id = u.user_id
        WHERE u.role = 'teacher'
        AND u.status = 'active'
        ORDER BY u.full_name
    """)
    teachers = cursor.fetchall()

    # Fetch subjects.
    cursor.execute("""
        SELECT
            s.subject_id,
            s.subject_name,
            s.subject_code,
            s.course_id,
            c.course_name
        FROM subjects s
        JOIN courses c ON s.course_id = c.course_id
        ORDER BY s.subject_name
    """)
    subjects = cursor.fetchall()

    # Fetch classes.
    cursor.execute("""
        SELECT
            cl.class_id,
            cl.class_name,
            cl.section,
            cl.academic_year,
            cl.course_id,
            co.course_name
        FROM classes cl
        JOIN courses co ON cl.course_id = co.course_id
        ORDER BY cl.class_name
    """)
    classes = cursor.fetchall()

    # Fetch existing assignments.
    cursor.execute("""
        SELECT
            ts.teacher_subject_id,
            t.teacher_id,
            t.employee_id,
            u.full_name AS teacher_name,
            s.subject_name,
            s.subject_code,
            cl.class_name,
            cl.section,
            cl.academic_year,
            co.course_name
        FROM teacher_subjects ts
        JOIN teachers t ON ts.teacher_id = t.teacher_id
        JOIN users u ON t.user_id = u.user_id
        JOIN subjects s ON ts.subject_id = s.subject_id
        JOIN classes cl ON ts.class_id = cl.class_id
        JOIN courses co ON cl.course_id = co.course_id
        ORDER BY ts.teacher_subject_id DESC
    """)
    assignments = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/teacher_subjects.html",
        teachers=teachers,
        subjects=subjects,
        classes=classes,
        assignments=assignments
    )


@auth.route(
    "/admin/teacher-subjects/delete/<int:assignment_id>",
    methods=["POST"]
)
@role_required("admin")
def delete_teacher_subject(assignment_id):
    connection = get_db_connection()

    if not connection:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_teacher_subjects"))

    cursor = connection.cursor()

    try:
        cursor.execute("""
            DELETE FROM teacher_subjects
            WHERE teacher_subject_id = %s
        """, (assignment_id,))

        connection.commit()

        if cursor.rowcount:
            flash("Teacher assignment removed successfully.", "success")
        else:
            flash("Assignment not found.", "warning")

    except Exception as e:
        connection.rollback()
        print("Assignment deletion error:", e)
        flash("Unable to remove teacher assignment.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("auth.admin_teacher_subjects"))



# ==========================================
# ADMIN - STUDENT MANAGEMENT
# ==========================================

@auth.route("/admin/students", methods=["GET", "POST"])
@role_required("admin")
def admin_students():

    if request.method == "POST":

        student_id = request.form.get("student_id", type=int)
        class_id = request.form.get("class_id", type=int)

        if not student_id or not class_id:
            flash("Please select a student and class.", "danger")
            return redirect(url_for("auth.admin_students"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return redirect(url_for("auth.admin_students"))

        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            # Verify student exists.
            cursor.execute("""
                SELECT student_id
                FROM students
                WHERE student_id = %s
            """, (student_id,))

            student = cursor.fetchone()

            if not student:
                flash("Student not found.", "warning")
                return redirect(url_for("auth.admin_students"))

            # Verify class exists.
            cursor.execute("""
                SELECT class_id
                FROM classes
                WHERE class_id = %s
            """, (class_id,))

            selected_class = cursor.fetchone()

            if not selected_class:
                flash("Please select a valid class.", "danger")
                return redirect(url_for("auth.admin_students"))

            # Replace the student's current enrollment.
            cursor.execute("""
                DELETE FROM enrollments
                WHERE student_id = %s
            """, (student_id,))

            cursor.execute("""
                INSERT INTO enrollments (student_id, class_id)
                VALUES (%s, %s)
            """, (student_id, class_id))

            cursor.execute("""
                UPDATE students
                SET class_id = %s
                WHERE student_id = %s
            """, (class_id, student_id))

            connection.commit()

            flash("Student assigned to class successfully!", "success")

        except Exception as error:
            connection.rollback()
            print("Student Enrollment Error:", error)
            flash("Unable to assign student to class.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

        return redirect(url_for("auth.admin_students"))

    # Search functionality.
    search = request.args.get("search", "").strip()

    students = []
    classes = []

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_dashboard"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        student_query = """
            SELECT
                s.student_id,
                s.user_id,
                s.enrollment_no,
                s.class_id,
                u.full_name,
                u.email,
                u.status,
                u.created_at,
                c.class_name,
                c.section,
                c.academic_year,
                co.course_name
            FROM students s
            JOIN users u ON s.user_id = u.user_id
            LEFT JOIN classes c ON s.class_id = c.class_id
            LEFT JOIN courses co ON c.course_id = co.course_id
        """

        if search:
            student_query += """
                WHERE u.full_name LIKE %s
                   OR u.email LIKE %s
                   OR s.enrollment_no LIKE %s
            """

            search_value = f"%{search}%"

            cursor.execute(
                student_query + " ORDER BY s.student_id DESC",
                (search_value, search_value, search_value)
            )
        else:
            cursor.execute(
                student_query + " ORDER BY s.student_id DESC"
            )

        students = cursor.fetchall()

        cursor.execute("""
            SELECT
                c.class_id,
                c.class_name,
                c.section,
                c.academic_year,
                co.course_name
            FROM classes c
            JOIN courses co ON c.course_id = co.course_id
            ORDER BY co.course_name, c.class_name
        """)

        classes = cursor.fetchall()

    except Exception as error:
        print("Student Loading Error:", error)
        flash("Unable to load student information.", "danger")

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return render_template(
        "admin/students.html",
        students=students,
        classes=classes,
        search=search
    )


@auth.route(
    "/admin/students/enrollment/delete/<int:student_id>",
    methods=["POST"]
)
@role_required("admin")
def remove_student_enrollment(student_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.admin_students"))

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM enrollments
            WHERE student_id = %s
        """, (student_id,))

        cursor.execute("""
            UPDATE students
            SET class_id = NULL
            WHERE student_id = %s
        """, (student_id,))

        if cursor.rowcount == 0:
            connection.rollback()
            flash("Student not found.", "warning")
        else:
            connection.commit()
            flash("Student class enrollment removed successfully.", "success")

    except Exception as error:
        connection.rollback()
        print("Enrollment Removal Error:", error)
        flash("Unable to remove student enrollment.", "danger")

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return redirect(url_for("auth.admin_students"))



# ==========================================
# TEACHER - ASSIGNMENT MANAGEMENT
# ==========================================

def get_current_teacher_id():
    """Get the teacher record belonging to the logged-in user."""

    connection = get_db_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT teacher_id
            FROM teachers
            WHERE user_id = %s
        """, (current_user.id,))

        result = cursor.fetchone()
        return result[0] if result else None

    finally:
        if cursor:
            cursor.close()
        connection.close()


def get_teacher_assignment_options(teacher_id):
    """Return only subjects and classes assigned to this teacher."""

    connection = get_db_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                ts.subject_id,
                ts.class_id,
                sub.subject_name,
                sub.subject_code,
                c.class_name,
                c.section,
                co.course_name
            FROM teacher_subjects ts
            JOIN subjects sub ON ts.subject_id = sub.subject_id
            JOIN classes c ON ts.class_id = c.class_id
            JOIN courses co ON c.course_id = co.course_id
            WHERE ts.teacher_id = %s
            ORDER BY sub.subject_name, c.class_name
        """, (teacher_id,))

        return cursor.fetchall()

    finally:
        if cursor:
            cursor.close()
        connection.close()



def assignment_file_upload():
    """Validate and upload an optional assignment attachment to Cloudinary."""

    uploaded_file = request.files.get("attachment")

    if not uploaded_file or not uploaded_file.filename:
        return None

    original_name = secure_filename(uploaded_file.filename)

    if not original_name or "." not in original_name:
        raise ValueError("Invalid attachment filename.")

    extension = original_name.rsplit(".", 1)[1].lower()

    allowed_extensions = current_app.config.get(
        "ALLOWED_EXTENSIONS",
        {"pdf", "doc", "docx", "zip", "txt", "jpg", "jpeg", "png"}
    )

    if extension not in allowed_extensions:
        raise ValueError(
            "File type not allowed. Upload PDF, DOC, DOCX, ZIP, TXT, JPG or PNG."
        )

    return upload_to_cloudinary(uploaded_file, "assignments")


def delete_assignment_attachment(filename):
    """Delete a Cloudinary attachment or a legacy local attachment safely."""

    if not filename:
        return

    # New Cloudinary attachment
    if is_cloudinary_file(filename):
        delete_cloudinary_file(filename)
        return

    # Legacy local attachment compatibility
    upload_directory = os.path.realpath(
        os.path.join(current_app.config["UPLOAD_FOLDER"], "assignments")
    )

    file_path = os.path.realpath(
        os.path.join(upload_directory, filename)
    )

    if (
        os.path.commonpath([upload_directory, file_path]) == upload_directory
        and os.path.isfile(file_path)
    ):
        os.remove(file_path)


@auth.route("/teacher/assignments")
@role_required("teacher")
def teacher_assignments():

    teacher_id = get_current_teacher_id()

    if teacher_id is None:
        flash("Your teacher profile was not found.", "danger")
        return redirect(url_for("auth.teacher_dashboard"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_dashboard"))

    cursor = None
    assignments = []

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                a.assignment_id,
                a.title,
                a.description,
                a.attachment,
                a.total_marks,
                a.due_date,
                a.allow_resubmission,
                a.status,
                a.created_at,
                sub.subject_name,
                sub.subject_code,
                c.class_name,
                c.section,
                co.course_name,
                (
                    SELECT COUNT(*)
                    FROM submissions s
                    WHERE s.assignment_id = a.assignment_id
                ) AS submission_count
            FROM assignments a
            JOIN subjects sub ON a.subject_id = sub.subject_id
            JOIN classes c ON a.class_id = c.class_id
            JOIN courses co ON c.course_id = co.course_id
            WHERE a.teacher_id = %s
            ORDER BY a.created_at DESC
        """, (teacher_id,))

        assignments = cursor.fetchall()

    except Exception as error:
        print("Teacher Assignments Error:", error)
        flash("Unable to load assignments.", "danger")

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return render_template(
        "teacher/assignments.html",
        assignments=assignments
    )


@auth.route("/teacher/assignments/create", methods=["GET", "POST"])
@role_required("teacher")
def create_assignment():

    teacher_id = get_current_teacher_id()

    if teacher_id is None:
        flash("Your teacher profile was not found.", "danger")
        return redirect(url_for("auth.teacher_dashboard"))

    options = get_teacher_assignment_options(teacher_id)

    if not options:
        flash(
            "No subjects or classes are assigned to your teacher account.",
            "warning"
        )
        return redirect(url_for("auth.teacher_assignments"))

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        subject_id = request.form.get("subject_id", type=int)
        class_id = request.form.get("class_id", type=int)
        total_marks = request.form.get("total_marks", type=float)
        due_date_text = request.form.get("due_date", "").strip()
        allow_resubmission = (
            1 if request.form.get("allow_resubmission") == "1" else 0
        )
        status = request.form.get("status", "draft")

        if not title or len(title) > 200:
            flash("Enter a title (maximum 200 characters).", "danger")
            return render_template(
                "teacher/assignment_form.html",
                options=options,
                assignment=None
            )

        if not subject_id or not class_id:
            flash("Select a valid subject and class.", "danger")
            return render_template(
                "teacher/assignment_form.html",
                options=options,
                assignment=None
            )

        if total_marks is None or total_marks <= 0 or total_marks > 9999.99:
            flash("Enter valid total marks greater than zero.", "danger")
            return render_template(
                "teacher/assignment_form.html",
                options=options,
                assignment=None
            )

        try:
            due_date = datetime.strptime(
                due_date_text, "%Y-%m-%dT%H:%M"
            )
        except ValueError:
            flash("Please enter a valid submission deadline.", "danger")
            return render_template(
                "teacher/assignment_form.html",
                options=options,
                assignment=None
            )

        if status not in ("draft", "published"):
            status = "draft"

        # Confirm the selected subject/class belongs to this teacher.
        valid_option = any(
            item["subject_id"] == subject_id
            and item["class_id"] == class_id
            for item in options
        )

        if not valid_option:
            flash("You are not assigned to this subject and class.", "danger")
            return render_template(
                "teacher/assignment_form.html",
                options=options,
                assignment=None
            )

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return redirect(url_for("auth.teacher_assignments"))

        cursor = None
        saved_attachment = None

        try:
            saved_attachment = assignment_file_upload()

            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO assignments (
                    teacher_id,
                    subject_id,
                    class_id,
                    title,
                    description,
                    attachment,
                    total_marks,
                    due_date,
                    allow_resubmission,
                    status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                teacher_id,
                subject_id,
                class_id,
                title,
                description,
                saved_attachment,
                total_marks,
                due_date,
                allow_resubmission,
                status
            ))

           
            # Notify students when a new assignment is published.
            if status == "published":

                cursor.execute("""
                    SELECT DISTINCT u.user_id
                    FROM students s
                    JOIN users u
                        ON u.user_id = s.user_id
                    LEFT JOIN enrollments e
                        ON e.student_id = s.student_id
                       AND e.class_id = %s
                    WHERE u.role = 'student'
                      AND u.status = 'active'
                      AND (
                          s.class_id = %s
                          OR e.student_id IS NOT NULL
                      )
                """, (class_id, class_id))

                student_user_ids = [
                    row[0] for row in cursor.fetchall()
                ]

                if student_user_ids:
                    deadline_text = due_date.strftime(
                        "%d %b %Y, %I:%M %p"
                    )

                    notification_message = (
                        f"Your teacher has published a new assignment: "
                        f"{title}. Submission deadline: {deadline_text}."
                    )

                    cursor.executemany("""
                        INSERT INTO notifications
                            (user_id, title, message)
                        VALUES (%s, %s, %s)
                    """, [
                        (
                            student_user_id,
                            "New Assignment Published",
                            notification_message
                        )
                        for student_user_id in student_user_ids
                    ])

            connection.commit()

            flash("Assignment created successfully!", "success")

            return redirect(url_for("auth.teacher_assignments"))

        except Exception as error:
            connection.rollback()

            if saved_attachment:
                try:
                    delete_assignment_attachment(saved_attachment)
                except Exception as cleanup_error:
                    print(
                        "Create Assignment Attachment Cleanup Error:",
                        cleanup_error
                    )

            print("Create Assignment Error:", error)
            flash("Unable to create assignment.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

    return render_template(
        "teacher/assignment_form.html",
        options=options,
        assignment=None
    )


@auth.route(
    "/teacher/assignments/edit/<int:assignment_id>",
    methods=["GET", "POST"]
)
@role_required("teacher")
def edit_assignment(assignment_id):

    teacher_id = get_current_teacher_id()

    if teacher_id is None:
        abort(403)

    options = get_teacher_assignment_options(teacher_id)

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_assignments"))

    cursor = None
    assignment = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM assignments
            WHERE assignment_id = %s AND teacher_id = %s
        """, (assignment_id, teacher_id))

        assignment = cursor.fetchone()

    finally:
        if cursor:
            cursor.close()
        connection.close()

    if not assignment:
        abort(404)

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        subject_id = request.form.get("subject_id", type=int)
        class_id = request.form.get("class_id", type=int)
        total_marks = request.form.get("total_marks", type=float)
        due_date_text = request.form.get("due_date", "").strip()
        allow_resubmission = (
            1 if request.form.get("allow_resubmission") == "1" else 0
        )
        status = request.form.get("status", "draft")

        valid_option = any(
            item["subject_id"] == subject_id
            and item["class_id"] == class_id
            for item in options
        )

        try:
            due_date = datetime.strptime(
                due_date_text, "%Y-%m-%dT%H:%M"
            )
        except ValueError:
            due_date = None

        if (
            not title
            or len(title) > 200
            or not valid_option
            or total_marks is None
            or total_marks <= 0
            or total_marks > 9999.99
            or due_date is None
            or status not in ("draft", "published", "closed")
        ):
            flash("Please check all assignment fields.", "danger")
            return render_template(
                "teacher/assignment_form.html",
                options=options,
                assignment=assignment
            )

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return redirect(url_for("auth.teacher_assignments"))

        cursor = None
        new_attachment = None

        try:
            new_attachment = assignment_file_upload()

            attachment = new_attachment or assignment["attachment"]

            cursor = connection.cursor()

            cursor.execute("""
                UPDATE assignments
                SET subject_id = %s,
                    class_id = %s,
                    title = %s,
                    description = %s,
                    attachment = %s,
                    total_marks = %s,
                    due_date = %s,
                    allow_resubmission = %s,
                    status = %s
                WHERE assignment_id = %s
                  AND teacher_id = %s
            """, (
                subject_id,
                class_id,
                title,
                description,
                attachment,
                total_marks,
                due_date,
                allow_resubmission,
                status,
                assignment_id,
                teacher_id
            ))

            connection.commit()

            # Delete the old attachment only after the database update succeeds.
            # Cleanup failure must not delete the newly saved attachment.
            if new_attachment and assignment["attachment"]:
                try:
                    delete_assignment_attachment(assignment["attachment"])
                except Exception as cleanup_error:
                    print(
                        "Old Assignment Attachment Cleanup Error:",
                        cleanup_error
                    )

                flash("Assignment updated successfully!", "success")
                return redirect(url_for("auth.teacher_assignments"))

        except Exception as error:
            connection.rollback()

            if new_attachment:
                try:
                    delete_assignment_attachment(new_attachment)
                except Exception as cleanup_error:
                    print(
                        "New Assignment Attachment Cleanup Error:",
                        cleanup_error
                    )

            print("Edit Assignment Error:", error)
            flash("Unable to update assignment.", "danger")

        finally:
            if cursor:
                cursor.close()
            connection.close()

    return render_template(
        "teacher/assignment_form.html",
        options=options,
        assignment=assignment
    )


@auth.route(
    "/teacher/assignments/status/<int:assignment_id>",
    methods=["POST"]
)
@role_required("teacher")
def update_assignment_status(assignment_id):

    teacher_id = get_current_teacher_id()
    new_status = request.form.get("status", "")

    if teacher_id is None or new_status not in (
        "draft", "published", "closed"
    ):
        abort(400)

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_assignments"))

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE assignments
            SET status = %s
            WHERE assignment_id = %s
              AND teacher_id = %s
        """, (new_status, assignment_id, teacher_id))

        if cursor.rowcount:
            connection.commit()
            flash("Assignment status updated.", "success")
        else:
            connection.rollback()
            flash("Assignment not found.", "warning")

    except Exception as error:
        connection.rollback()
        print("Assignment Status Error:", error)
        flash("Unable to update assignment status.", "danger")

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return redirect(url_for("auth.teacher_assignments"))


@auth.route(
    "/teacher/assignments/delete/<int:assignment_id>",
    methods=["POST"]
)
@role_required("teacher")
def delete_assignment(assignment_id):

    teacher_id = get_current_teacher_id()

    if teacher_id is None:
        abort(403)

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_assignments"))

    cursor = None
    attachment = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT attachment
            FROM assignments
            WHERE assignment_id = %s
              AND teacher_id = %s
        """, (assignment_id, teacher_id))

        assignment = cursor.fetchone()

        if not assignment:
            flash("Assignment not found.", "warning")
            return redirect(url_for("auth.teacher_assignments"))

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM submissions
            WHERE assignment_id = %s
        """, (assignment_id,))

        if cursor.fetchone()["total"] > 0:
            flash(
                "This assignment has submissions and cannot be deleted. Close it instead.",
                "warning"
            )
            return redirect(url_for("auth.teacher_assignments"))

        attachment = assignment["attachment"]

        cursor.execute("""
            DELETE FROM assignments
            WHERE assignment_id = %s
              AND teacher_id = %s
        """, (assignment_id, teacher_id))

        connection.commit()

        if attachment:
            try:
                delete_assignment_attachment(attachment)
            except Exception as cleanup_error:
                print(
                    "Deleted Assignment Attachment Cleanup Error:",
                    cleanup_error
                )

        flash("Assignment deleted successfully.", "success")

    except Exception as error:
        connection.rollback()
        print("Delete Assignment Error:", error)
        flash("Unable to delete assignment.", "danger")

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return redirect(url_for("auth.teacher_assignments"))



# ==========================================
# STUDENT - VIEW AVAILABLE ASSIGNMENTS
# ==========================================

@auth.route("/student/assignments")
@role_required("student")
def student_assignments():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.student_dashboard"))

    cursor = None
    assignments = []

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                a.assignment_id,
                a.title,
                a.description,
                a.attachment,
                a.total_marks,
                a.due_date,
                a.allow_resubmission,
                s.subject_name,
                s.subject_code,
                u.full_name AS teacher_name,
                c.class_name,
                c.section,
                sub.submission_id,
                sub.submitted_at,
                sub.status AS submission_status

            FROM assignments a

            JOIN subjects s
                ON a.subject_id = s.subject_id

            JOIN teachers t
                ON a.teacher_id = t.teacher_id

            JOIN users u
                ON t.user_id = u.user_id

            JOIN classes c
                ON a.class_id = c.class_id

            JOIN students st
                ON st.user_id = %s

            LEFT JOIN submissions sub
                ON sub.assignment_id = a.assignment_id
                AND sub.student_id = st.student_id

            WHERE a.status = 'published'
              AND (
                    a.class_id = st.class_id

                    OR EXISTS (
                        SELECT 1
                        FROM enrollments e
                        WHERE e.student_id = st.student_id
                          AND e.class_id = a.class_id
                    )
              )

            ORDER BY a.due_date ASC
        """, (current_user.id,))

        assignments = cursor.fetchall()

    except Exception as error:
        print("Student Assignment Loading Error:", error)
        flash("Unable to load assignments.", "danger")

    finally:
        if cursor:
            cursor.close()
        connection.close()

    return render_template(
        "student/assignments.html",
        title="My Assignments",
        assignments=assignments
    )


# ==========================================
# STUDENT - DOWNLOAD ASSIGNMENT ATTACHMENT
# ==========================================

@auth.route(
    "/student/assignments/attachment/<int:assignment_id>"
)
@role_required("student")
def download_assignment_attachment(assignment_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.student_assignments"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT a.attachment

            FROM assignments a

            JOIN students st
                ON st.user_id = %s

            WHERE a.assignment_id = %s
              AND a.status = 'published'
              AND (
                    a.class_id = st.class_id

                    OR EXISTS (
                        SELECT 1
                        FROM enrollments e
                        WHERE e.student_id = st.student_id
                          AND e.class_id = a.class_id
                    )
              )

            LIMIT 1
        """, (current_user.id, assignment_id))

        assignment = cursor.fetchone()

        if not assignment or not assignment["attachment"]:
            abort(404)

        attachment = assignment["attachment"]

        if is_cloudinary_file(attachment):
            return redirect(
                get_cloudinary_download_url(attachment)
            )

        # Support attachments uploaded before Cloudinary migration.
        return send_from_directory(
            os.path.join(
                current_app.config["UPLOAD_FOLDER"],
                "assignments"
            ),
            attachment,
            as_attachment=True
        )

    except Exception as error:
        print("Assignment Attachment Download Error:", error)
        raise

    finally:
        if cursor:
            cursor.close()

        connection.close()



# ==========================================
# STUDENT - SUBMIT ASSIGNMENT
# ==========================================

@auth.route(
    "/student/assignments/submit/<int:assignment_id>",
    methods=["GET", "POST"]
)
@role_required("student")
def submit_assignment(assignment_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.student_assignments"))

    cursor = None
    saved_path = None
    new_cloudinary_file = None

    try:
        cursor = connection.cursor(dictionary=True)

        # Find the logged-in student's record.
        cursor.execute("""
            SELECT student_id, class_id
            FROM students
            WHERE user_id = %s
        """, (current_user.id,))

        student = cursor.fetchone()

        if not student:
            flash("Student profile not found.", "danger")
            return redirect(url_for("auth.student_dashboard"))

        # Verify that the assignment is published and belongs
        # to one of the student's enrolled/assigned classes.
        cursor.execute("""
            SELECT
                a.assignment_id,
                a.title,
                a.total_marks,
                a.due_date,
                a.allow_resubmission,
                a.status,
                t.user_id AS teacher_user_id,
                s.subject_name,
                c.class_name,
                c.section
            FROM assignments a
            LEFT JOIN teachers t ON t.teacher_id = a.teacher_id
            JOIN subjects s ON s.subject_id = a.subject_id
            JOIN classes c ON c.class_id = a.class_id
            WHERE a.assignment_id = %s
              AND a.status = 'published'
              AND (
                    a.class_id = %s
                    OR EXISTS (
                        SELECT 1
                        FROM enrollments e
                        WHERE e.student_id = %s
                          AND e.class_id = a.class_id
                    )
              )
        """, (
            assignment_id,
            student["class_id"],
            student["student_id"]
        ))

        assignment = cursor.fetchone()

        if not assignment:
            flash("Assignment not found or not available to you.", "danger")
            return redirect(url_for("auth.student_assignments"))

        # Check whether the student has already submitted.
        cursor.execute("""
            SELECT submission_id, file_name, stored_file
            FROM submissions
            WHERE assignment_id = %s
              AND student_id = %s
        """, (assignment_id, student["student_id"]))

        existing_submission = cursor.fetchone()

        if request.method == "POST":

            if (
                existing_submission
                and not assignment["allow_resubmission"]
            ):
                flash(
                    "Resubmission is not allowed for this assignment.",
                    "warning"
                )
                return redirect(url_for("auth.student_assignments"))

            uploaded_file = request.files.get("submission_file")
            remarks = request.form.get("remarks", "").strip()

            if not uploaded_file or not uploaded_file.filename:
                flash("Please select a file to submit.", "danger")

            elif len(remarks) > 5000:
                flash("Remarks must not exceed 5000 characters.", "danger")

            else:
                original_name = secure_filename(uploaded_file.filename)
                extension = (
                    original_name.rsplit(".", 1)[1].lower()
                    if "." in original_name else ""
                )

                allowed_extensions = current_app.config.get(
                    "ALLOWED_EXTENSIONS", set()
                )

                if not original_name or extension not in allowed_extensions:
                    flash("This file type is not allowed.", "danger")

                else:
                    new_cloudinary_file = upload_to_cloudinary(
                    uploaded_file,
                    "submissions"
                    )

                    stored_name = new_cloudinary_file


                    submission_status = (
                        "late"
                        if datetime.now() > assignment["due_date"]
                        else "submitted"
                    )

                    try:
                        if existing_submission:

                            # Preserve the previous file in submission history.
                            cursor.execute("""
                                INSERT INTO submission_history
                                (submission_id, file_name, stored_file)
                                VALUES (%s, %s, %s)
                            """, (
                                existing_submission["submission_id"],
                                existing_submission["file_name"],
                                existing_submission["stored_file"]
                            ))

                            # Update the existing submission.
                            cursor.execute("""
                                UPDATE submissions
                                SET file_name = %s,
                                    stored_file = %s,
                                    remarks = %s,
                                    submitted_at = NOW(),
                                    status = %s
                                WHERE submission_id = %s
                            """, (
                                original_name,
                                stored_name,
                                remarks or None,
                                submission_status,
                                existing_submission["submission_id"]
                            ))

                        else:

                            cursor.execute("""
                                INSERT INTO submissions
                                (
                                    assignment_id,
                                    student_id,
                                    file_name,
                                    stored_file,
                                    remarks,
                                    status
                                )
                                VALUES (%s, %s, %s, %s, %s, %s)
                            """, (
                                assignment_id,
                                student["student_id"],
                                original_name,
                                stored_name,
                                remarks or None,
                                submission_status
                            ))

                        connection.commit()
                        saved_path = None

                        # Notify the teacher after the submission is safely saved.
                        # A notification failure must not undo a successful submission.
                        teacher_user_id = assignment.get("teacher_user_id")
                        if teacher_user_id:
                            try:
                                notification_title = (
                                    "Student Resubmitted Assignment"
                                    if existing_submission
                                    else "New Student Submission"
                                )

                                notification_message = (
                                    f"{current_user.full_name} "
                                    f"{'resubmitted' if existing_submission else 'submitted'} "
                                    f"the assignment '{assignment['title']}'."
                                )

                                create_notification(
                                    teacher_user_id,
                                    notification_title,
                                    notification_message
                                )

                            except Exception as notification_error:
                                print(
                                    "Teacher Submission Notification Error:",
                                    notification_error
                                )

                        # Notify all active administrators after the submission
                        # is committed. Notification errors must not undo it.
                        try:
                            cursor.execute("""
                                SELECT user_id
                                FROM users
                                WHERE role = 'admin'
                                  AND status = 'active'
                            """)
                            admin_users = cursor.fetchall()

                            admin_notification_title = (
                                "Student Assignment Resubmitted"
                                if existing_submission
                                else "Student Assignment Submitted"
                            )

                            admin_notification_message = (
                                f"{current_user.full_name} "
                                f"{'resubmitted' if existing_submission else 'submitted'} "
                                f"the assignment '{assignment['title']}'."
                            )

                            for admin in admin_users:
                                try:
                                    create_notification(
                                        admin["user_id"],
                                        admin_notification_title,
                                        admin_notification_message
                                    )
                                except Exception as notification_error:
                                    print(
                                        "Admin Submission Notification Error:",
                                        notification_error
                                    )

                        except Exception as notification_error:
                            print(
                                "Admin List Notification Error:",
                                notification_error
                            )

                        flash(
                            "Assignment submitted successfully!",
                            "success"
                        )

                        return redirect(
                            url_for("auth.student_assignments")
                        )

                    except Exception:
                        connection.rollback()

                        if new_cloudinary_file:
                            try:
                                delete_cloudinary_file(new_cloudinary_file)
                            except Exception as cleanup_error:
                                print(
                                    "Cloudinary Submission Cleanup Error:",
                                    cleanup_error
                                )

                        if saved_path and os.path.exists(saved_path):
                            os.remove(saved_path)

                        saved_path = None
                        new_cloudinary_file = None
                        raise


        return render_template(
            "student/submit_assignment.html",
            title="Submit Assignment",
            assignment=assignment,
            existing_submission=existing_submission
        )
    except Exception as error:
        connection.rollback()

        # Clean up an uploaded file if processing failed
        # before the database transaction was completed.
        if new_cloudinary_file:
            try:
                delete_cloudinary_file(new_cloudinary_file)
            except Exception as cleanup_error:
                print(
                    "Cloudinary Submission Cleanup Error:",
                    cleanup_error
                )

            new_cloudinary_file = None

        print("Assignment Submission Error:", error)
        flash("Unable to process your submission.", "danger")
        return redirect(url_for("auth.student_assignments"))

    finally:
        if saved_path and os.path.exists(saved_path):
            os.remove(saved_path)

        if cursor:
            cursor.close()

        connection.close()



# ==========================================
# STUDENT - SUBMISSION HISTORY
# ==========================================

@auth.route("/student/submission-history")
@role_required("student")
def student_submission_history():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()

        if connection is None:
            flash("Unable to connect to the database.", "danger")
            return redirect(url_for("auth.student_dashboard"))

        cursor = connection.cursor(dictionary=True)

        # Get the logged-in student's current submissions.
        cursor.execute("""
            SELECT
                sub.submission_id,
                sub.file_name,
                sub.stored_file,
                sub.remarks,
                sub.submitted_at,
                sub.status AS submission_status,
                a.title AS assignment_title,
                s.subject_name

            FROM submissions sub

            INNER JOIN assignments a
                ON a.assignment_id = sub.assignment_id

            INNER JOIN subjects s
                ON s.subject_id = a.subject_id

            INNER JOIN students st
                ON st.student_id = sub.student_id

            WHERE st.user_id = %s

            ORDER BY sub.submitted_at DESC
        """, (current_user.id,))

        submissions = cursor.fetchall()

        # Get previous versions for this student's submissions.
        cursor.execute("""
            SELECT
                sh.history_id,
                sh.submission_id,
                sh.file_name,
                sh.stored_file,
                sh.submitted_at

            FROM submission_history sh

            INNER JOIN submissions sub
                ON sub.submission_id = sh.submission_id

            INNER JOIN students st
                ON st.student_id = sub.student_id

            WHERE st.user_id = %s

            ORDER BY sh.submitted_at DESC
        """, (current_user.id,))

        history_records = cursor.fetchall()

        # Organize previous versions by submission ID.
        history_by_submission = {}

        for record in history_records:
            submission_id = record["submission_id"]

            if submission_id not in history_by_submission:
                history_by_submission[submission_id] = []

            history_by_submission[submission_id].append(record)

        # Attach previous versions to each current submission.
        for submission in submissions:
            submission["previous_versions"] = history_by_submission.get(
                submission["submission_id"], []
            )

        return render_template(
            "student/submission_history.html",
            title="My Submission History",
            submissions=submissions
        )

    except Exception as e:
        print("Student Submission History Error:", e)
        flash("An error occurred while loading your submission history.", "danger")
        return redirect(url_for("auth.student_dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()



# ==========================================
# STUDENT - DOWNLOAD CURRENT SUBMISSION
# ==========================================

@auth.route("/student/submissions/download/<int:submission_id>")
@role_required("student")
def download_own_submission(submission_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.student_submission_history"))

    cursor = None
    submission = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sub.file_name,
                sub.stored_file

            FROM submissions sub

            INNER JOIN students st
                ON st.student_id = sub.student_id

            WHERE sub.submission_id = %s
              AND st.user_id = %s
        """, (submission_id, current_user.id))

        submission = cursor.fetchone()

    except Exception as error:
        print("Student Submission Download Error:", error)
        flash("Unable to find your submitted file.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    if not submission:
        abort(404)

    stored_file = submission["stored_file"]

    if is_cloudinary_file(stored_file):
        return redirect(get_cloudinary_download_url(stored_file))

    # Legacy local-file fallback
    upload_folder = os.path.join(
        current_app.config["UPLOAD_FOLDER"],
        "submissions"
    )

    return send_from_directory(
        upload_folder,
        stored_file,
        as_attachment=True,
        download_name=submission["file_name"]
    )



# ==========================================
# STUDENT - DOWNLOAD PREVIOUS SUBMISSION VERSION
# ==========================================

@auth.route("/student/submission-history/download/<int:history_id>")
@role_required("student")
def download_previous_submission(history_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.student_submission_history"))

    cursor = None
    previous_version = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sh.file_name,
                sh.stored_file

            FROM submission_history sh

            INNER JOIN submissions sub
                ON sub.submission_id = sh.submission_id

            INNER JOIN students st
                ON st.student_id = sub.student_id

            WHERE sh.history_id = %s
              AND st.user_id = %s
        """, (history_id, current_user.id))

        previous_version = cursor.fetchone()

    except Exception as error:
        print("Previous Submission Download Error:", error)
        flash("Unable to find the previous submission file.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    if not previous_version:
        abort(404)

    stored_file = previous_version["stored_file"]

    if is_cloudinary_file(stored_file):
        return redirect(get_cloudinary_download_url(stored_file))

    # Legacy local-file fallback
    upload_folder = os.path.join(
        current_app.config["UPLOAD_FOLDER"],
        "submissions"
    )

    return send_from_directory(
        upload_folder,
        stored_file,
        as_attachment=True,
        download_name=previous_version["file_name"]
    )


# ==========================================
# TEACHER - VIEW STUDENT SUBMISSIONS
# ==========================================

@auth.route("/teacher/submissions")
@role_required("teacher")
def teacher_submissions():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_dashboard"))

    cursor = None
    submissions = []

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sub.submission_id,
                sub.assignment_id,
                sub.file_name,
                sub.stored_file,
                sub.remarks,
                sub.submitted_at,
                sub.status AS submission_status,

                a.title AS assignment_title,
                a.total_marks,

                s.subject_name,
                s.subject_code,

                st.student_id,
                st.enrollment_no,

                u.full_name AS student_name,

                ev.evaluation_id,
                ev.marks_obtained,
                ev.grade

            FROM submissions sub

            JOIN assignments a
                ON a.assignment_id = sub.assignment_id

            JOIN teachers t
                ON t.teacher_id = a.teacher_id

            JOIN subjects s
                ON s.subject_id = a.subject_id

            JOIN students st
                ON st.student_id = sub.student_id

            JOIN users u
                ON u.user_id = st.user_id

            LEFT JOIN evaluations ev
                ON ev.submission_id = sub.submission_id

            WHERE t.user_id = %s

            ORDER BY sub.submitted_at DESC
        """, (current_user.id,))

        submissions = cursor.fetchall()

    except Exception as error:
        print("Teacher Submissions Loading Error:", error)
        flash("Unable to load student submissions.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    return render_template(
        "teacher/submissions.html",
        title="Student Submissions",
        submissions=submissions
    )


# ==========================================
# TEACHER - DOWNLOAD STUDENT SUBMISSION
# ==========================================

@auth.route("/teacher/submissions/download/<int:submission_id>")
@role_required("teacher")
def download_student_submission(submission_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_submissions"))

    cursor = None
    submission = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sub.file_name,
                sub.stored_file

            FROM submissions sub

            JOIN assignments a
                ON a.assignment_id = sub.assignment_id

            JOIN teachers t
                ON t.teacher_id = a.teacher_id

            WHERE sub.submission_id = %s
              AND t.user_id = %s
        """, (submission_id, current_user.id))

        submission = cursor.fetchone()

    except Exception as error:
        print("Submission Download Lookup Error:", error)
        flash("Unable to find the submitted file.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    if not submission:
        abort(404)

    stored_file = submission["stored_file"]

    if is_cloudinary_file(stored_file):
        return redirect(get_cloudinary_download_url(stored_file))


    # Legacy local-file fallback
    upload_folder = os.path.join(
        current_app.config["UPLOAD_FOLDER"],
        "submissions"
    )

    return send_from_directory(
        upload_folder,
        stored_file,
        as_attachment=True,
        download_name=submission["file_name"]
    )



# ==========================================
# TEACHER - EVALUATE STUDENT SUBMISSION
# ==========================================

@auth.route(
    "/teacher/submissions/evaluate/<int:submission_id>",
    methods=["GET", "POST"]
)
@role_required("teacher")
def evaluate_submission(submission_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.teacher_submissions"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        teacher_id = get_current_teacher_id()

        if not teacher_id:
            flash("Teacher profile not found.", "danger")
            return redirect(url_for("auth.teacher_dashboard"))

        # Verify that this submission belongs to the teacher.
        cursor.execute("""
            SELECT
                sub.submission_id,
                sub.file_name,
                sub.remarks,
                sub.submitted_at,
                sub.status AS submission_status,

                a.title AS assignment_title,
                a.total_marks,

                s.subject_name,

                u.full_name AS student_name,
                st.user_id AS student_user_id,
                st.enrollment_no

            FROM submissions sub

            JOIN assignments a
                ON a.assignment_id = sub.assignment_id

            JOIN subjects s
                ON s.subject_id = a.subject_id

            JOIN students st
                ON st.student_id = sub.student_id

            JOIN users u
                ON u.user_id = st.user_id

            WHERE sub.submission_id = %s
              AND a.teacher_id = %s
        """, (submission_id, teacher_id))

        submission = cursor.fetchone()

        if not submission:
            flash("Submission not found or access denied.", "danger")
            return redirect(url_for("auth.teacher_submissions"))

        # Load any existing evaluation.
        cursor.execute("""
            SELECT *
            FROM evaluations
            WHERE submission_id = %s
        """, (submission_id,))

        evaluation = cursor.fetchone()

        if request.method == "POST":

            marks_value = request.form.get("marks_obtained", "").strip()
            feedback = request.form.get("feedback", "").strip()

            try:
                marks = float(marks_value)
                maximum_marks = float(submission["total_marks"])

                if marks < 0 or marks > maximum_marks:
                    raise ValueError(
                        f"Marks must be between 0 and {maximum_marks}."
                    )

                if not marks_value:
                    raise ValueError("Please enter marks.")

            except ValueError as error:
                flash(str(error), "danger")

                return render_template(
                    "teacher/evaluate_submission.html",
                    title="Evaluate Submission",
                    submission=submission,
                    evaluation=evaluation
                )

            # Grade calculation.
            percentage = (marks / maximum_marks) * 100

            if percentage >= 90:
                grade = "A+"
            elif percentage >= 80:
                grade = "A"
            elif percentage >= 70:
                grade = "B"
            elif percentage >= 60:
                grade = "C"
            elif percentage >= 50:
                grade = "D"
            else:
                grade = "F"

            if evaluation:

                # Update existing evaluation.
                cursor.execute("""
                    UPDATE evaluations
                    SET teacher_id = %s,
                        marks_obtained = %s,
                        grade = %s,
                        feedback = %s,
                        evaluated_at = NOW()
                    WHERE submission_id = %s
                """, (
                    teacher_id,
                    marks,
                    grade,
                    feedback or None,
                    submission_id
                ))

            else:

                # Insert new evaluation.
                cursor.execute("""
                    INSERT INTO evaluations
                    (
                        submission_id,
                        teacher_id,
                        marks_obtained,
                        grade,
                        feedback
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    submission_id,
                    teacher_id,
                    marks,
                    grade,
                    feedback or None
                ))

            # Update submission status.
            cursor.execute("""
                UPDATE submissions
                SET status = 'evaluated'
                WHERE submission_id = %s
            """, (submission_id,))

            connection.commit()

            # Notify the student after the evaluation is committed.
            # Notification errors must not undo the saved evaluation.
            try:
                notification_title = (
                    "Assignment Evaluation Updated"
                    if evaluation
                    else "Assignment Evaluated"
                )

                notification_message = (
                    f"Your assignment '{submission['assignment_title']}' "
                    f"has been {'re-evaluated' if evaluation else 'evaluated'}. "
                    f"Marks: {marks:g}/{maximum_marks:g}. Grade: {grade}."
                )

                if feedback:
                    notification_message += f" Feedback: {feedback}"

                create_notification(
                    submission["student_user_id"],
                    notification_title,
                    notification_message
                )

            except Exception as notification_error:
                print(
                    "Student Evaluation Notification Error:",
                    notification_error
                )

            flash(
                f"Evaluation saved successfully! Grade: {grade}",
                "success"
            )

            return redirect(url_for("auth.teacher_submissions"))

        return render_template(
            "teacher/evaluate_submission.html",
            title="Evaluate Submission",
            submission=submission,
            evaluation=evaluation
        )

    except Exception as error:
        connection.rollback()
        print("Submission Evaluation Error:", error)
        flash("Unable to save evaluation.", "danger")
        return redirect(url_for("auth.teacher_submissions"))

    finally:
        if cursor:
            cursor.close()

        connection.close()



# ==========================================
# STUDENT - VIEW RESULTS AND FEEDBACK
# ==========================================

@auth.route("/student/results")
@role_required("student")
def student_results():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.student_dashboard"))

    cursor = None
    results = []

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                e.evaluation_id,
                e.marks_obtained,
                e.grade,
                e.feedback,
                e.evaluated_at,

                a.title AS assignment_title,
                a.total_marks,

                s.subject_name,

                sub.submitted_at,
                sub.status AS submission_status

            FROM evaluations e

            JOIN submissions sub
                ON sub.submission_id = e.submission_id

            JOIN assignments a
                ON a.assignment_id = sub.assignment_id

            JOIN subjects s
                ON s.subject_id = a.subject_id

            JOIN students st
                ON st.student_id = sub.student_id

            WHERE st.user_id = %s

            ORDER BY e.evaluated_at DESC
        """, (current_user.id,))

        results = cursor.fetchall()

    except Exception as error:
        print("Student Results Loading Error:", error)
        flash("Unable to load your results.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    return render_template(
        "student/results.html",
        title="My Results",
        results=results
    )



# ==========================================
# ADMIN REPORTS
# ==========================================

@auth.route("/admin/reports")
@role_required("admin")
def admin_reports():

    student_reports = []
    teacher_reports = []
    assignment_reports = []
    submission_reports = []
    evaluation_reports = []

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return render_template(
            "admin/reports.html",
            title="Admin Reports",
            student_reports=student_reports,
            teacher_reports=teacher_reports,
            assignment_reports=assignment_reports,
            submission_reports=submission_reports,
            evaluation_reports=evaluation_reports
        )

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        # 1. Student Report
        cursor.execute("""
            SELECT
                st.student_id,
                u.full_name,
                u.email,
                st.enrollment_no,
                c.class_name,
                c.section,
                co.course_name,
                u.status
            FROM students st
            JOIN users u ON st.user_id = u.user_id
            LEFT JOIN classes c ON st.class_id = c.class_id
            LEFT JOIN courses co ON c.course_id = co.course_id
            ORDER BY u.full_name
        """)
        student_reports = cursor.fetchall()

        # 2. Teacher Report
        cursor.execute("""
            SELECT
                t.teacher_id,
                u.full_name,
                u.email,
                t.employee_id,
                t.department,
                u.status
            FROM teachers t
            JOIN users u ON t.user_id = u.user_id
            ORDER BY u.full_name
        """)
        teacher_reports = cursor.fetchall()

        # 3. Assignment Report
        cursor.execute("""
            SELECT
                a.assignment_id,
                a.title,
                s.subject_name,
                s.subject_code,
                c.class_name,
                c.section,
                u.full_name AS teacher_name,
                a.total_marks,
                a.due_date,
                a.status,
                a.created_at
            FROM assignments a
            JOIN teachers t ON a.teacher_id = t.teacher_id
            JOIN users u ON t.user_id = u.user_id
            JOIN subjects s ON a.subject_id = s.subject_id
            JOIN classes c ON a.class_id = c.class_id
            ORDER BY a.created_at DESC
        """)
        assignment_reports = cursor.fetchall()

        # 4. Submission Report
        cursor.execute("""
            SELECT
                sub.submission_id,
                u.full_name AS student_name,
                st.enrollment_no,
                a.title AS assignment_title,
                sub.file_name,
                sub.submitted_at,
                sub.status
            FROM submissions sub
            JOIN assignments a
                ON sub.assignment_id = a.assignment_id
            JOIN students st
                ON sub.student_id = st.student_id
            JOIN users u
                ON st.user_id = u.user_id
            ORDER BY sub.submitted_at DESC
        """)
        submission_reports = cursor.fetchall()

        # 5. Evaluation Report
        cursor.execute("""
            SELECT
                ev.evaluation_id,
                u.full_name AS student_name,
                st.enrollment_no,
                a.title AS assignment_title,
                ev.marks_obtained,
                a.total_marks,
                ev.grade,
                ev.feedback,
                tu.full_name AS teacher_name,
                ev.evaluated_at
            FROM evaluations ev
            JOIN submissions sub
                ON ev.submission_id = sub.submission_id
            JOIN assignments a
                ON sub.assignment_id = a.assignment_id
            JOIN students st
                ON sub.student_id = st.student_id
            JOIN users u
                ON st.user_id = u.user_id
            JOIN teachers t
                ON ev.teacher_id = t.teacher_id
            JOIN users tu
                ON t.user_id = tu.user_id
            ORDER BY ev.evaluated_at DESC
        """)
        evaluation_reports = cursor.fetchall()

    except Exception as error:
        print("Admin Reports Error:", error)
        flash("Unable to load reports. Please check the server console.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

        reports = {
        "students": student_reports,
        "teachers": teacher_reports,
        "assignments": assignment_reports,
        "submissions": submission_reports,
        "evaluations": evaluation_reports
    }

    return render_template(
        "admin/reports.html",
        title="Admin Reports",
        reports=reports,
        student_reports=student_reports,
        teacher_reports=teacher_reports,
        assignment_reports=assignment_reports,
        submission_reports=submission_reports,
        evaluation_reports=evaluation_reports
    )



@auth.route("/admin/reports/export/excel")
@role_required("admin")
def export_admin_reports_excel():

    connection = get_db_connection()

    if not connection:
        flash("Database connection failed. Unable to export reports.", "danger")
        return redirect(url_for("auth.admin_reports"))

    cursor = None

    try:
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        # Create Excel workbook
        workbook = Workbook()
        default_sheet = workbook.active
        workbook.remove(default_sheet)

        # Five report queries
        report_queries = [
            (
                "Students",
                """
                SELECT
                    s.student_id,
                    u.full_name,
                    u.email,
                    s.enrollment_no,
                    c.class_name,
                    c.section,
                    co.course_name
                FROM students s
                JOIN users u ON s.user_id = u.user_id
                LEFT JOIN classes c ON s.class_id = c.class_id
                LEFT JOIN courses co ON c.course_id = co.course_id
                ORDER BY u.full_name
                """
            ),
            (
                "Teachers",
                """
                SELECT
                    t.teacher_id,
                    u.full_name,
                    u.email,
                    t.employee_id,
                    t.department
                FROM teachers t
                JOIN users u ON t.user_id = u.user_id
                ORDER BY u.full_name
                """
            ),
            (
                "Assignments",
                """
                SELECT
                    a.assignment_id,
                    a.title,
                    sub.subject_name,
                    c.class_name,
                    c.section,
                    u.full_name AS teacher_name,
                    a.total_marks,
                    a.due_date,
                    a.status
                FROM assignments a
                JOIN teachers t ON a.teacher_id = t.teacher_id
                JOIN users u ON t.user_id = u.user_id
                JOIN subjects sub ON a.subject_id = sub.subject_id
                JOIN classes c ON a.class_id = c.class_id
                ORDER BY a.created_at DESC
                """
            ),
            (
                "Submissions",
                """
                SELECT
                    sub.submission_id,
                    u.full_name AS student_name,
                    s.enrollment_no,
                    a.title AS assignment_title,
                    sub.file_name,
                    sub.submitted_at,
                    sub.status
                FROM submissions sub
                JOIN students s ON sub.student_id = s.student_id
                JOIN users u ON s.user_id = u.user_id
                JOIN assignments a ON sub.assignment_id = a.assignment_id
                ORDER BY sub.submitted_at DESC
                """
            ),
            (
                "Evaluations",
                """
                SELECT
                    ev.evaluation_id,
                    u.full_name AS student_name,
                    a.title AS assignment_title,
                    ev.marks_obtained,
                    a.total_marks,
                    ev.grade,
                    ev.feedback,
                    ev.evaluated_at
                FROM evaluations ev
                JOIN submissions sub ON ev.submission_id = sub.submission_id
                JOIN students s ON sub.student_id = s.student_id
                JOIN users u ON s.user_id = u.user_id
                JOIN assignments a ON sub.assignment_id = a.assignment_id
                ORDER BY ev.evaluated_at DESC
                """
            )
        ]

        cursor = connection.cursor(dictionary=True)

        # Excel header styling
        header_fill = PatternFill(
            fill_type="solid",
            fgColor="4F46E5"
        )

        header_font = Font(
            bold=True,
            color="FFFFFF",
            size=11
        )

        # Generate all five worksheets
        for sheet_name, query in report_queries:

            cursor.execute(query)

            rows = cursor.fetchall()

            headers = [
                column[0] for column in cursor.description
            ]

            worksheet = workbook.create_sheet(
                title=sheet_name
            )

            # Add column headings
            worksheet.append(headers)

            for cell in worksheet[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(
                    horizontal="center",
                    vertical="center"
                )

            # Add report records
            for row in rows:
                worksheet.append([
                    row.get(header) for header in headers
                ])

            # Worksheet formatting
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            worksheet.row_dimensions[1].height = 25

            # Automatically adjust column widths
            for column_cells in worksheet.columns:

                max_length = 0
                column_letter = get_column_letter(
                    column_cells[0].column
                )

                for cell in column_cells:
                    cell.alignment = Alignment(
                        vertical="center",
                        wrap_text=True
                    )

                    if cell.value is not None:
                        max_length = max(
                            max_length,
                            len(str(cell.value))
                        )

                worksheet.column_dimensions[
                    column_letter
                ].width = min(max(max_length + 4, 14), 40)

        # Generate Excel file in memory
        excel_file = BytesIO()

        workbook.save(excel_file)
        excel_file.seek(0)

        filename = (
            "AssignmentHub_Reports_"
            + datetime.now().strftime("%Y%m%d_%H%M%S")
            + ".xlsx"
        )

        return send_file(
            excel_file,
            as_attachment=True,
            download_name=filename,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    except Exception as e:
        print("Excel Report Export Error:", e)

        flash(
            "Unable to export Excel reports. Please check the server terminal.",
            "danger"
        )

        return redirect(url_for("auth.admin_reports"))

    finally:
        if cursor:
            cursor.close()

        connection.close()


@auth.route("/admin/reports/export/pdf")
@role_required("admin")
def export_admin_reports_pdf():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # ---------------------------------
        # 1. Fetch Student Reports
        # ---------------------------------
        cursor.execute("""
            SELECT
                s.student_id,
                u.full_name,
                u.email,
                s.enrollment_no,
                c.class_name,
                c.section,
                co.course_name
            FROM students s
            JOIN users u ON s.user_id = u.user_id
            LEFT JOIN classes c ON s.class_id = c.class_id
            LEFT JOIN courses co ON c.course_id = co.course_id
            ORDER BY u.full_name
        """)
        student_reports = cursor.fetchall()

        # ---------------------------------
        # 2. Fetch Teacher Reports
        # ---------------------------------
        cursor.execute("""
            SELECT
                t.teacher_id,
                u.full_name,
                u.email,
                t.employee_id,
                t.department
            FROM teachers t
            JOIN users u ON t.user_id = u.user_id
            ORDER BY u.full_name
        """)
        teacher_reports = cursor.fetchall()

        # ---------------------------------
        # 3. Fetch Assignment Reports
        # ---------------------------------
        cursor.execute("""
            SELECT
                a.assignment_id,
                a.title,
                sub.subject_name,
                c.class_name,
                c.section,
                u.full_name AS teacher_name,
                a.total_marks,
                a.due_date,
                a.status
            FROM assignments a
            JOIN teachers t ON a.teacher_id = t.teacher_id
            JOIN users u ON t.user_id = u.user_id
            JOIN subjects sub ON a.subject_id = sub.subject_id
            JOIN classes c ON a.class_id = c.class_id
            ORDER BY a.created_at DESC
        """)
        assignment_reports = cursor.fetchall()

        # ---------------------------------
        # 4. Fetch Submission Reports
        # ---------------------------------
        cursor.execute("""
            SELECT
                sub.submission_id,
                u.full_name AS student_name,
                s.enrollment_no,
                a.title AS assignment_title,
                sub.file_name,
                sub.submitted_at,
                sub.status
            FROM submissions sub
            JOIN students s ON sub.student_id = s.student_id
            JOIN users u ON s.user_id = u.user_id
            JOIN assignments a ON sub.assignment_id = a.assignment_id
            ORDER BY sub.submitted_at DESC
        """)
        submission_reports = cursor.fetchall()

        # ---------------------------------
        # 5. Fetch Evaluation Reports
        # ---------------------------------
        cursor.execute("""
            SELECT
                ev.evaluation_id,
                u.full_name AS student_name,
                a.title AS assignment_title,
                ev.marks_obtained,
                a.total_marks,
                ev.grade,
                ev.feedback,
                ev.evaluated_at
            FROM evaluations ev
            JOIN submissions sub ON ev.submission_id = sub.submission_id
            JOIN students s ON sub.student_id = s.student_id
            JOIN users u ON s.user_id = u.user_id
            JOIN assignments a ON sub.assignment_id = a.assignment_id
            ORDER BY ev.evaluated_at DESC
        """)
        evaluation_reports = cursor.fetchall()

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()

    # ---------------------------------
    # Create PDF in memory
    # ---------------------------------
    pdf_buffer = BytesIO()

    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=landscape(A4),
        rightMargin=25,
        leftMargin=25,
        topMargin=35,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=19,
        textColor=colors.HexColor("#4338CA"),
        alignment=TA_CENTER,
        spaceAfter=8
    )

    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
        alignment=TA_CENTER,
        spaceAfter=18
    )

    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        textColor=colors.HexColor("#312E81"),
        spaceBefore=8,
        spaceAfter=8
    )

    cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7,
        leading=9,
        wordWrap="CJK"
    )

    header_style = ParagraphStyle(
        "TableHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white
    )

    story = []

    story.append(Paragraph("AssignmentHub", title_style))
    story.append(
        Paragraph("Administrative Reports & Academic Data", subtitle_style)
    )

    # ---------------------------------
    # Reusable PDF table function
    # ---------------------------------
    def add_report_section(section_title, records, columns, column_widths):

        story.append(
            Paragraph(
                escape(section_title),
                section_style
            )
        )

        story.append(
            Paragraph(
                f"Total Records: {len(records)}",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 8))

        table_data = []

        # Table headings
        table_data.append([
            Paragraph(escape(str(label)), header_style)
            for label, key in columns
        ])

        # Table records
        if records:
            for record in records:
                row = []

                for label, key in columns:
                    value = record.get(key)

                    if value is None or value == "":
                        value = "-"

                    row.append(
                        Paragraph(
                            escape(str(value)),
                            cell_style
                        )
                    )

                table_data.append(row)

        else:
            empty_row = [
                Paragraph("No records found.", cell_style)
            ]

            empty_row.extend([""] * (len(columns) - 1))
            table_data.append(empty_row)

        report_table = Table(
            table_data,
            colWidths=column_widths,
            repeatRows=1,
            hAlign="LEFT"
        )

        report_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0),
             colors.HexColor("#4338CA")),

            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),

            ("GRID", (0, 0), (-1, -1), 0.4,
             colors.HexColor("#CBD5E1")),

            ("VALIGN", (0, 0), (-1, -1), "TOP"),

            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),

            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                colors.white,
                colors.HexColor("#F1F5F9")
            ])
        ]))

        story.append(report_table)

    # ---------------------------------
    # Student Report
    # ---------------------------------
    add_report_section(
        "Student Report",
        student_reports,
        [
            ("Name", "full_name"),
            ("Enrollment No.", "enrollment_no"),
            ("Email", "email"),
            ("Class", "class_name"),
            ("Section", "section"),
            ("Course", "course_name")
        ],
        [130, 100, 170, 110, 75, 150]
    )

    story.append(PageBreak())

    # ---------------------------------
    # Teacher Report
    # ---------------------------------
    add_report_section(
        "Teacher Report",
        teacher_reports,
        [
            ("Name", "full_name"),
            ("Employee ID", "employee_id"),
            ("Email", "email"),
            ("Department", "department")
        ],
        [180, 120, 220, 210]
    )

    story.append(PageBreak())

    # ---------------------------------
    # Assignment Report
    # ---------------------------------
    add_report_section(
        "Assignment Report",
        assignment_reports,
        [
            ("Assignment", "title"),
            ("Subject", "subject_name"),
            ("Class", "class_name"),
            ("Teacher", "teacher_name"),
            ("Marks", "total_marks"),
            ("Due Date", "due_date"),
            ("Status", "status")
        ],
        [145, 110, 95, 125, 55, 130, 110]
    )

    story.append(PageBreak())

    # ---------------------------------
    # Submission Report
    # ---------------------------------
    add_report_section(
        "Submission Report",
        submission_reports,
        [
            ("Student", "student_name"),
            ("Enrollment No.", "enrollment_no"),
            ("Assignment", "assignment_title"),
            ("File Name", "file_name"),
            ("Submitted At", "submitted_at"),
            ("Status", "status")
        ],
        [120, 105, 145, 155, 145, 100]
    )

    story.append(PageBreak())

    # ---------------------------------
    # Evaluation Report
    # ---------------------------------
    add_report_section(
        "Evaluation Report",
        evaluation_reports,
        [
            ("Student", "student_name"),
            ("Assignment", "assignment_title"),
            ("Marks", "marks_obtained"),
            ("Maximum", "total_marks"),
            ("Grade", "grade"),
            ("Feedback", "feedback"),
            ("Evaluated At", "evaluated_at")
        ],
        [115, 140, 60, 65, 60, 230, 140]
    )

    # ---------------------------------
    # PDF Footer
    # ---------------------------------
    def add_page_number(canvas, doc):
        canvas.saveState()

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))

        canvas.drawString(
            25,
            18,
            "AssignmentHub - Administrative Reports"
        )

        canvas.drawRightString(
            landscape(A4)[0] - 25,
            18,
            f"Page {doc.page}"
        )

        canvas.restoreState()

    # Generate PDF
    document.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number
    )

    pdf_buffer.seek(0)

    filename = (
        f"AssignmentHub_Reports_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    )

    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename
    )


# ==========================================
# NOTIFICATION ROUTES
# ==========================================

@auth.route("/notifications")
@login_required
def notifications():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.dashboard"))

    cursor = None
    notification_list = []
    unread_count = 0

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                notification_id,
                title,
                message,
                is_read,
                created_at
            FROM notifications
            WHERE user_id = %s
            ORDER BY created_at DESC, notification_id DESC
        """, (current_user.id,))

        notification_list = cursor.fetchall()

        unread_count = sum(
            1 for item in notification_list
            if not item["is_read"]
        )

    except Exception as error:
        print("Notification Loading Error:", error)
        flash("Unable to load notifications.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    return render_template(
        "notifications.html",
        title="My Notifications",
        notifications=notification_list,
        unread_count=unread_count
    )


# ------------------------------------------
# Mark One Notification as Read
# ------------------------------------------

@auth.route(
    "/notifications/<int:notification_id>/read",
    methods=["POST"]
)
@login_required
def mark_notification_read(notification_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.notifications"))

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE notification_id = %s
              AND user_id = %s
        """, (notification_id, current_user.id))

        connection.commit()

        if cursor.rowcount == 0:
            flash("Notification not found.", "warning")
        else:
            flash("Notification marked as read.", "success")

    except Exception as error:
        connection.rollback()
        print("Mark Notification Read Error:", error)
        flash("Unable to update notification.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    return redirect(url_for("auth.notifications"))


# ------------------------------------------
# Mark All Notifications as Read
# ------------------------------------------

@auth.route(
    "/notifications/read-all",
    methods=["POST"]
)
@login_required
def mark_all_notifications_read():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("auth.notifications"))

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE user_id = %s
              AND is_read = 0
        """, (current_user.id,))

        connection.commit()

        flash("All notifications marked as read.", "success")

    except Exception as error:
        connection.rollback()
        print("Mark All Notifications Read Error:", error)
        flash("Unable to update notifications.", "danger")

    finally:
        if cursor:
            cursor.close()

        connection.close()

    return redirect(url_for("auth.notifications"))


@auth.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    flash("You have been logged out successfully.", "success")

    return redirect(url_for("home"))
