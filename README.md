# AssignmentHub – Assignment Submission & Evaluation System

AssignmentHub is a web-based application developed to simplify and manage the academic assignment process. It allows administrators to manage academic information, teachers to create assignments and evaluate submissions, and students to submit assignments and track their academic performance.

## Features

### Admin Module
- Manage courses, classes, and subjects.
- Manage student and teacher records.
- Assign subjects to teachers.
- Manage user accounts and roles.
- Access academic reports.

### Teacher Module
- View assigned subjects.
- Create and manage assignments.
- View student submissions.
- Download submitted assignment files.
- Evaluate assignments and provide marks and feedback.
- View notifications and reports.

### Student Module
- View available assignments.
- Submit and resubmit assignments.
- Track submission history and previous versions.
- Download current and previous submissions.
- View results, grades, and teacher feedback.
- Receive notifications.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML5, CSS3, JavaScript |
| UI Framework | Bootstrap 5 |
| Backend | Python Flask |
| Database | MySQL |
| Database Connector | MySQL Connector/Python |
| Authentication | Flask-Login |
| Form Validation | Flask-WTF, Email Validator |

## Project Structure

```text
Assignment_Submission_Evaluation_System/
│
├── app.py
├── config.py
├── database.py
├── create_admin.py
├── requirements.txt
├── .gitignore
├── README.md
│
├── database/
├── models/
├── routes/
├── reports/
├── tests/
│
├── static/
│   ├── css/
│   ├── images/
│   └── js/
│
├── templates/
│   ├── admin/
│   ├── auth/
│   ├── student/
│   ├── teacher/
│   ├── base.html
│   ├── dashboard.html
│   └── home.html
│
└── uploads/
    ├── assignments/
    └── submissions/
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd Assignment_Submission_Evaluation_System
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Create the MySQL Database

Create a MySQL database named:

```sql
CREATE DATABASE assignment_submission_system;
```

Import or execute the project's database schema to create the required tables.

### 4. Configure Environment Variables

Create a `.env` file in the project root and configure the required database credentials and application secret key.

Do not upload `.env` to GitHub.

### 5. Run the Application

```bash
python app.py
```

Open your browser:

```text
http://127.0.0.1:5000
```

## Database

The application uses MySQL with 13 tables for managing:

- Users
- Courses
- Classes
- Students
- Teachers
- Subjects
- Teacher-subject assignments
- Enrollments
- Assignments
- Submissions
- Evaluations
- Notifications
- Submission history

## Security

- Role-based access control.
- User-specific submission access.
- File upload size restrictions.
- Protected application configuration.
- Environment variables for sensitive settings.

## Project Purpose

This project was developed as an MCA academic project to demonstrate full-stack web development, database management, authentication, file handling, and academic workflow automation.

## Author

**Hari Patel**

## License

This project is intended for academic and educational purposes.
