
from flask import Flask, render_template, jsonify
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from config import Config
from database import test_db_connection
from models.user import User
from routes.auth import auth

import os


app = Flask(__name__)
app.config.from_object(Config)

# Security protection
csrf = CSRFProtect(app)

# Flask-Login configuration
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    try:
        return User.get_by_id(int(user_id))
    except (ValueError, TypeError):
        return None


# Register authentication routes
app.register_blueprint(auth)


# Create upload directories
os.makedirs(
    os.path.join(app.config["UPLOAD_FOLDER"], "assignments"),
    exist_ok=True
)

os.makedirs(
    os.path.join(app.config["UPLOAD_FOLDER"], "submissions"),
    exist_ok=True
)


@app.route("/")
def home():
    return render_template("home.html", title="Home")


@app.route("/db-status")
def db_status():
    result = test_db_connection()

    status_code = 200 if result["status"] == "success" else 500

    return jsonify(result), status_code


@app.errorhandler(404)
def page_not_found(error):
    return render_template(
        "home.html",
        title="Page Not Found",
        page_error=True
    ), 404


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=app.config["DEBUG"]
    )
