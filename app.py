import os
import secrets
import logging
from pathlib import Path
from datetime import datetime, date
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, abort, jsonify)
from werkzeug.security import check_password_hash
from database import initialize_database, get_connection

BASE_DIR = Path(__file__).resolve().parent


def load_local_env():
    """Load a local .env if present. Production platforms should use env vars."""
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_local_env()

IS_PRODUCTION = os.environ.get("FLASK_ENV", "").lower() == "production" or os.environ.get("RENDER", "").lower() == "true"
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY and IS_PRODUCTION:
    raise RuntimeError("SECRET_KEY must be configured in the hosting environment.")

app = Flask(__name__)
app.secret_key = SECRET_KEY or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
    PERMANENT_SESSION_LIFETIME=1800,
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "").strip()
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "").strip()
logging.basicConfig(level=logging.INFO)

initialize_database()


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.before_request
def protect_post_requests():
    if request.method == "POST" and (request.path.startswith("/admin") or request.path == "/submit-complaint"):
        token = session.get("csrf_token")
        submitted = request.form.get("csrf_token", "")
        if not token or not submitted or not secrets.compare_digest(token, submitted):
            abort(400, description="Your session security token expired. Refresh the page and try again.")


@app.context_processor
def inject_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return {"csrf_token": session["csrf_token"]}


def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin"))
        return function(*args, **kwargs)
    return wrapper


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/complaint")
def complaint():
    return render_template("complaint.html", today=date.today().isoformat())


@app.route("/submit-complaint", methods=["POST"])
def submit_complaint():
    category = request.form.get("category", "").strip()
    incident_date = request.form.get("incident_date", "").strip()
    department = request.form.get("department", "").strip()
    description = request.form.get("description", "").strip()
    additional_details = request.form.get("additional_details", "").strip()
    allowed_categories = {"Verbal Harassment", "Physical Harassment", "Sexual Harassment", "Online Harassment", "Other"}

    if not category or not incident_date or not description:
        return render_template("complaint.html", today=date.today().isoformat(), error="Please complete all required fields."), 400
    if category not in allowed_categories:
        return render_template("complaint.html", today=date.today().isoformat(), error="Please select a valid category."), 400
    try:
        parsed_date = date.fromisoformat(incident_date)
        if parsed_date > date.today():
            raise ValueError
    except ValueError:
        return render_template("complaint.html", today=date.today().isoformat(), error="Please enter a valid incident date that is not in the future."), 400
    if len(department) > 100 or len(description) > 5000 or len(additional_details) > 2000:
        return render_template("complaint.html", today=date.today().isoformat(), error="One or more fields exceed the allowed length."), 400

    complaint_id = "POSH-" + secrets.token_hex(4).upper()
    connection = get_connection()
    try:
        connection.execute("""INSERT INTO complaints
            (complaint_id, category, incident_date, department, description,
             additional_details, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (complaint_id, category, incident_date, department, description,
             additional_details, "Submitted", datetime.now().isoformat(timespec="seconds")))
        connection.commit()
    finally:
        connection.close()
    return render_template("success.html", complaint_id=complaint_id)


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        username_ok = bool(ADMIN_USERNAME) and secrets.compare_digest(username, ADMIN_USERNAME)
        try:
            password_ok = bool(ADMIN_PASSWORD_HASH) and check_password_hash(ADMIN_PASSWORD_HASH, password)
        except (ValueError, TypeError):
            password_ok = False
            app.logger.exception("Admin password hash verification error")
        if username_ok and password_ok:
            session.clear()
            session.permanent = True
            session["admin_logged_in"] = True
            session["csrf_token"] = secrets.token_hex(32)
            return redirect(url_for("admin_dashboard"))
        app.logger.warning("Admin login rejected")
        error = "Invalid username or password."
    return render_template("admin_login.html", error=error, admin_configured=bool(ADMIN_USERNAME and ADMIN_PASSWORD_HASH))


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    connection = get_connection()
    try:
        complaints = connection.execute("SELECT * FROM complaints ORDER BY created_at DESC").fetchall()
    finally:
        connection.close()
    return render_template("admin_dashboard.html", complaints=complaints)


@app.route("/admin/update-status", methods=["POST"])
@admin_required
def update_status():
    complaint_id = request.form.get("complaint_id", "").strip()
    status = request.form.get("status", "").strip()
    if status not in {"Submitted", "Under Review", "Resolved"}:
        abort(400, description="Invalid complaint status.")
    connection = get_connection()
    try:
        cursor = connection.execute("UPDATE complaints SET status = ? WHERE complaint_id = ?", (status, complaint_id))
        connection.commit()
        if cursor.rowcount == 0:
            abort(404, description="Complaint not found.")
    finally:
        connection.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin"))


@app.route("/health")
def health():
    try:
        connection = get_connection()
        connection.execute("SELECT 1").fetchone()
        connection.close()
        return jsonify(status="ok", database="connected"), 200
    except Exception:
        app.logger.exception("Health check failed")
        return jsonify(status="error", database="unavailable"), 503


@app.route("/offline")
def offline():
    return render_template("offline.html"), 200


@app.route("/manifest.webmanifest")
def manifest():
    return app.send_static_file("manifest.webmanifest")


@app.route("/service-worker.js")
def service_worker():
    response = app.send_static_file("service-worker.js")
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, error_message=getattr(error, "description", "Bad request.")), 400


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, error_message="The page you are looking for could not be found."), 404


@app.errorhandler(500)
def server_error(error):
    app.logger.exception("Unhandled server error")
    return render_template("error.html", code=500, error_message="Something went wrong on our side. Please try again later."), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
