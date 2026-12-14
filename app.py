
import os
import uuid
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename
from database import get_db_connection, initialize_database

app = Flask(__name__)
app.secret_key = "employee_management_secret_key"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads", "employees")
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

initialize_database()


def is_allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def save_employee_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None

    safe_name = secure_filename(file_storage.filename)
    if not safe_name or not is_allowed_image(safe_name):
        raise ValueError("Please upload a valid image file (PNG, JPG, JPEG, GIF, or WEBP).")

    ext = safe_name.rsplit(".", 1)[1].lower()
    unique_filename = f"emp_{uuid.uuid4().hex}.{ext}"
    file_storage.save(os.path.join(UPLOAD_FOLDER, unique_filename))
    return unique_filename


def delete_employee_image_file(filename):
    if not filename:
        return

    file_path = os.path.join(UPLOAD_FOLDER, os.path.basename(filename))
    if os.path.isfile(file_path):
        os.remove(file_path)


@app.errorhandler(413)
def file_too_large(error):
    flash("Image file is too large. Maximum allowed size is 5 MB.", "error")
    return redirect(request.referrer or url_for("dashboard"))


# LOGIN
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()

        user = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password"], password):
            session["username"] = username
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


# DASHBOARD WITH EMPLOYEE SEARCH
@app.route("/dashboard")
def dashboard():
    if "username" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    department = request.args.get("department", "").strip()
    status = request.args.get("status", "").strip()
    if status not in ("", "Active", "Inactive"):
        flash("Invalid employee status filter.", "error")
        status = ""

    conn = get_db_connection()

    departments = conn.execute(
        """
        SELECT DISTINCT department
        FROM employees
        WHERE department IS NOT NULL AND department != ''
        ORDER BY department ASC
        """
    ).fetchall()

    where_clauses = []
    query_parameters = []

    if search:
        search_pattern = f"%{search}%"
        where_clauses.append("(name LIKE ? OR email LIKE ?)")
        query_parameters.extend([search_pattern, search_pattern])

    if department:
        where_clauses.append("department = ?")
        query_parameters.append(department)

    if status:
        where_clauses.append("status = ?")
        query_parameters.append(status)

    employees_query = "SELECT * FROM employees"

    if where_clauses:
        employees_query += " WHERE " + " AND ".join(where_clauses)

    employees_query += " ORDER BY id DESC"

    employees = conn.execute(
        employees_query,
        query_parameters
    ).fetchall()
    filtered_count = len(employees)

    total_employees = conn.execute(
        "SELECT COUNT(*) FROM employees"
    ).fetchone()[0]

    status_counts = {
        row["status"]: row["count"]
        for row in conn.execute(
            "SELECT status, COUNT(*) AS count FROM employees GROUP BY status"
        ).fetchall()
    }

    total_departments = conn.execute(
        """
        SELECT COUNT(DISTINCT department)
        FROM employees
        WHERE department IS NOT NULL AND department != ''
        """
    ).fetchone()[0]

    conn.close()

    return render_template(
        "dashboard.html",
        employees=employees,
        total_employees=total_employees,
        total_departments=total_departments,
        username=session["username"],
        search=search,
        department=department,
        status=status,
        departments=departments,
        filtered_count=filtered_count,
        active_employees=status_counts.get("Active", 0),
        inactive_employees=status_counts.get("Inactive", 0)
    )


@app.route("/employee-details/<int:employee_id>")
def employee_details(employee_id):
    if "username" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    employee = conn.execute(
        "SELECT * FROM employees WHERE id = ?",
        (employee_id,)
    ).fetchone()
    conn.close()

    if employee is None:
        flash("Employee not found.", "error")
        return redirect(url_for("dashboard"))

    return render_template(
        "employee_details.html",
        employee=employee,
        username=session["username"]
    )


@app.route("/employee-image/<int:employee_id>", methods=["POST"])
def update_employee_image(employee_id):
    if "username" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    employee = conn.execute(
        "SELECT id, image_filename FROM employees WHERE id = ?",
        (employee_id,)
    ).fetchone()

    if employee is None:
        conn.close()
        flash("Employee not found.", "error")
        return redirect(url_for("dashboard"))

    action = request.form.get("action", "upload")
    if action == "remove":
        delete_employee_image_file(employee["image_filename"])
        conn.execute(
            "UPDATE employees SET image_filename = NULL WHERE id = ?",
            (employee_id,)
        )
        conn.commit()
        conn.close()
        flash("Employee image removed.", "success")
        return redirect(url_for("employee_details", employee_id=employee_id))

    image_file = request.files.get("image")
    if not image_file or not image_file.filename:
        conn.close()
        flash("Please choose an image file to upload.", "error")
        return redirect(url_for("employee_details", employee_id=employee_id))

    try:
        new_filename = save_employee_image(image_file)
    except ValueError as err:
        conn.close()
        flash(str(err), "error")
        return redirect(url_for("employee_details", employee_id=employee_id))

    delete_employee_image_file(employee["image_filename"])
    conn.execute(
        "UPDATE employees SET image_filename = ? WHERE id = ?",
        (new_filename, employee_id)
    )
    conn.commit()
    conn.close()

    flash("Employee image updated successfully!", "success")
    return redirect(url_for("employee_details", employee_id=employee_id))


# ADD EMPLOYEE
@app.route("/add-employee", methods=["GET", "POST"])
def add_employee():
    if "username" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        department = request.form.get("department", "").strip()
        designation = request.form.get("designation", "").strip()
        salary_text = request.form.get("salary", "").strip()
        joining_date = request.form.get("joining_date", "").strip()

        if not all([
            name, email, department,
            designation, salary_text, joining_date
        ]):
            flash("Please fill in all required fields.", "error")
            return render_template("add_employee.html")

        try:
            salary = float(salary_text)

            if salary < 0:
                raise ValueError

        except ValueError:
            flash("Please enter a valid, non-negative salary.", "error")
            return render_template("add_employee.html")

        try:
            image_filename = save_employee_image(request.files.get("image"))
        except ValueError as err:
            flash(str(err), "error")
            return render_template("add_employee.html")

        conn = get_db_connection()

        try:
            conn.execute(
                """
                INSERT INTO employees
                (name, email, phone, department, designation, salary, joining_date, image_filename)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name, email, phone, department,
                    designation, salary, joining_date, image_filename
                )
            )

            conn.commit()

            flash("Employee added successfully!", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            delete_employee_image_file(image_filename)
            flash("That email address is already registered.", "error")

        finally:
            conn.close()

    return render_template("add_employee.html")


# EDIT EMPLOYEE
@app.route("/edit-employee/<int:employee_id>", methods=["GET", "POST"])
def edit_employee(employee_id):

    if "username" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    employee = conn.execute(
        "SELECT * FROM employees WHERE id = ?",
        (employee_id,)
    ).fetchone()

    if employee is None:
        conn.close()
        flash("Employee not found.", "error")
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        department = request.form.get("department", "").strip()
        designation = request.form.get("designation", "").strip()
        salary_text = request.form.get("salary", "").strip()
        joining_date = request.form.get("joining_date", "").strip()
        status = request.form.get("status", "").strip()

        if not all([
            name, email, department,
            designation, salary_text, joining_date, status
        ]):
            flash("Please fill in all required fields.", "error")
            conn.close()
            return render_template(
                "edit_employee.html",
                employee=employee
            )

        if status not in ("Active", "Inactive"):
            flash("Please select a valid employee status.", "error")
            conn.close()
            return render_template(
                "edit_employee.html",
                employee=employee
            )

        try:
            salary = float(salary_text)

            if salary < 0:
                raise ValueError

        except ValueError:
            flash("Please enter a valid, non-negative salary.", "error")
            conn.close()
            return render_template(
                "edit_employee.html",
                employee=employee
            )

        remove_image = request.form.get("remove_image") == "1"
        new_image_filename = None
        try:
            new_image_filename = save_employee_image(request.files.get("image"))
        except ValueError as err:
            flash(str(err), "error")
            conn.close()
            return render_template(
                "edit_employee.html",
                employee=employee
            )

        image_filename = employee["image_filename"]
        if new_image_filename:
            image_filename = new_image_filename
        elif remove_image:
            image_filename = None

        try:
            conn.execute(
                """
                UPDATE employees
                SET name = ?, email = ?, phone = ?, department = ?,
                    designation = ?, salary = ?, joining_date = ?, status = ?,
                    image_filename = ?
                WHERE id = ?
                """,
                (
                    name, email, phone, department,
                    designation, salary, joining_date,
                    status, image_filename,
                    employee_id
                )
            )

            conn.commit()
            if new_image_filename or remove_image:
                delete_employee_image_file(employee["image_filename"])
            flash("Employee details updated successfully!", "success")

            conn.close()
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            delete_employee_image_file(new_image_filename)
            conn.close()

            flash(
                "That email address is already used by another employee.",
                "error"
            )

            return redirect(
                url_for("edit_employee", employee_id=employee_id)
            )

    conn.close()

    return render_template(
        "edit_employee.html",
        employee=employee
    )


# DELETE EMPLOYEE
@app.route("/delete-employee/<int:employee_id>", methods=["POST"])
def delete_employee(employee_id):

    if "username" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    employee = conn.execute(
        "SELECT id, image_filename FROM employees WHERE id = ?",
        (employee_id,)
    ).fetchone()

    if employee is None:
        conn.close()
        flash("Employee not found.", "error")
        return redirect(url_for("dashboard"))

    conn.execute(
        "DELETE FROM employees WHERE id = ?",
        (employee_id,)
    )

    conn.commit()
    conn.close()

    delete_employee_image_file(employee["image_filename"])

    flash("Employee deleted successfully!", "success")

    return redirect(url_for("dashboard"))


@app.route("/employee-status/<int:employee_id>", methods=["POST"])
def toggle_employee_status(employee_id):
    if "username" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    employee = conn.execute(
        "SELECT status FROM employees WHERE id = ?",
        (employee_id,)
    ).fetchone()

    if employee is None:
        conn.close()
        flash("Employee not found.", "error")
        return redirect(url_for("dashboard"))

    if employee["status"] not in ("Active", "Inactive"):
        conn.close()
        flash("Employee has an invalid status and could not be updated.", "error")
        return redirect(url_for("dashboard"))

    new_status = "Inactive" if employee["status"] == "Active" else "Active"
    conn.execute(
        "UPDATE employees SET status = ? WHERE id = ?",
        (new_status, employee_id)
    )
    conn.commit()
    conn.close()

    flash(f"Employee marked as {new_status.lower()}.", "success")
    return redirect(url_for("dashboard"))


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
