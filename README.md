# AssignmentHub – Assignment Submission & Evaluation System

AssignmentHub is a full-stack web application designed to simplify and automate the academic assignment submission and evaluation process.

The platform provides separate dashboards for administrators, teachers, and students. Administrators manage academic records and users, teachers create assignments and evaluate submissions, and students submit assignments, track submission history, and view their results.

**Live Application:** https://assignment-submission-evaluation-system.onrender.com

**GitHub Repository:** https://github.com/haripatel260105/Assignment_Submission_Evaluation_System

---

## Features

### Admin Module
- Admin dashboard.
- Manage courses, classes, and subjects.
- Manage student and teacher records.
- Assign subjects to teachers.
- Manage user accounts and roles.
- Access academic reports.

### Teacher Module
- Teacher dashboard.
- View assigned classes and subjects.
- Create, edit, and manage assignments.
- Upload assignment attachments.
- View student submissions.
- Download submitted assignment files.
- Evaluate submissions and assign marks.
- Provide feedback to students.
- View notifications and reports.

### Student Module
- Student dashboard.
- View enrolled courses, classes, and subjects.
- View available assignments.
- Download assignment attachments.
- Submit and resubmit assignments.
- Track submission history and previous versions.
- Download current and previous submissions.
- View marks, results, and teacher feedback.
- Receive notifications.

### File Management
- Persistent document storage using Cloudinary.
- Separate storage folders for assignments and submissions.
- Private authenticated file storage.
- Temporary signed download URLs.
- Support for assignment and submission file uploads.
- Maximum upload size: 50 MB.

---

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML5, CSS3, JavaScript |
| UI Framework | Bootstrap 5 |
| Backend | Python Flask |
| Database | MySQL / TiDB Cloud |
| Database Connector | MySQL Connector/Python |
| Authentication | Flask-Login |
| Form Handling | Flask-WTF |
| Email Validation | Email Validator |
| File Storage | Cloudinary |
| Excel Reports | OpenPyXL |
| PDF Reports | ReportLab |
| Production Server | Gunicorn |
| Deployment | Render |

---

## Project Structure

```text
Assignment_Submission_Evaluation_System/
│
├── app.py
├── config.py
├── database.py
├── cloudinary_storage.py
├── create_admin.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
│
├── database/
├── models/
├── routes/
├── reports/
├── tests/
├── uploads/
│
├── static/
│   ├── css/
│   ├── images/
│   └── js/
│
└── templates/
    ├── admin/
    ├── auth/
    ├── student/
    ├── teacher/
    ├── base.html
    ├── dashboard.html
    └── home.html
```

---

## Installation and Local Setup

### Prerequisites

Install the following software:

- Python 3.13 or compatible Python version.
- MySQL Server 8.0 or compatible database.
- Git.
- Visual Studio Code (recommended).

### 1. Clone the Repository

```bash
git clone https://github.com/haripatel260105/Assignment_Submission_Evaluation_System.git
```

Navigate to the project directory:

```bash
cd Assignment_Submission_Evaluation_System
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Create the Database

Open MySQL Workbench and execute:

```sql
CREATE DATABASE assignment_submission_system;
```

Select the newly created database.

Next, import the database schema:

1. Open `database/reordered_schema.sql` in MySQL Workbench.
2. Select the `assignment_submission_system` database as the default schema.
3. Execute the SQL script.
4. Verify that all 13 tables have been created successfully.

The project also includes:
- `database/assignment_schema.sql` – Original database schema.
- `database/reordered_schema.sql` – Schema arranged in dependency order.
- `database/reorder_schema.py` – Python utility for generating the reordered schema.

### 4. Configure Environment Variables

Create a `.env` file in the project root.

You can copy `.env.example` and replace the placeholder values with your own configuration.

Required environment variables:

```env
SECRET_KEY=your_secure_secret_key
DEBUG=False

DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_database_password
DB_NAME=assignment_submission_system
DB_SSL=False

CLOUDINARY_CLOUD_NAME=your_cloudinary_cloud_name
CLOUDINARY_API_KEY=your_cloudinary_api_key
CLOUDINARY_API_SECRET=your_cloudinary_api_secret
```

**Important:**
- Use your own database credentials.
- Configure your Cloudinary account credentials.
- Generate a strong Flask secret key.
- Never upload your `.env` file or actual credentials to GitHub.
- Keep `DEBUG=False` in production.

### 5. Run the Application

```bash
python app.py
```

Open your browser:

```text
http://127.0.0.1:5000
```

---

## Database

The application uses a relational database with 13 tables to manage academic information and assignment workflows.

The database handles:

- User accounts and roles.
- Courses and classes.
- Student and teacher information.
- Subjects and teacher-subject assignments.
- Student enrollments.
- Assignment details.
- Student submissions.
- Evaluations and marks.
- Notifications.
- Submission history.

---

## Cloudinary File Storage

AssignmentHub uses Cloudinary for persistent storage of assignment attachments and student submissions.

The integration provides:

- Separate `assignments` and `submissions` storage folders.
- Authenticated private raw-file uploads.
- Secure file references stored in the database.
- Temporary signed download links.
- Automatic cleanup of replaced or deleted assignment attachments where applicable.
- Preservation of previous student submission versions for submission history.

This approach avoids relying on Render's temporary local filesystem for uploaded documents.

---

## Deployment Architecture

The production application uses the following services:

| Component | Service |
|---|---|
| Web Application | Render |
| Backend | Flask |
| Production Server | Gunicorn |
| Database | TiDB Cloud |
| File Storage | Cloudinary |
| Source Code | GitHub |

**Live Application:**

https://assignment-submission-evaluation-system.onrender.com

---

## Security

The application includes:

- Role-based access control for Admin, Teacher, and Student.
- User-specific submission access restrictions.
- File upload extension validation.
- Maximum file upload size restrictions.
- Protected environment configuration.
- Private authenticated Cloudinary storage.
- Temporary signed download URLs.
- Ownership and authorization checks for protected downloads.

---

## Project Testing

The application has been tested in both local and production environments.

Verified workflows include:

- Admin account and academic management.
- Teacher assignment creation and management.
- Student assignment submission and resubmission.
- Assignment attachment uploads and downloads.
- Student submission history and previous-version downloads.
- Teacher evaluation and feedback.
- Cloudinary persistent file storage.
- Production database connectivity.

---

## Project Purpose

AssignmentHub was developed as an MCA full-stack development project to demonstrate practical knowledge of:

- Full-stack web development.
- Python Flask application development.
- Relational database design and management.
- Authentication and role-based authorization.
- File upload and cloud storage integration.
- Academic workflow automation.
- Excel and PDF report generation.
- Application deployment and production testing.

---

## Author

**Hari Patel**

GitHub: https://github.com/haripatel260105

---

## License

This project is intended for academic and educational purposes.
