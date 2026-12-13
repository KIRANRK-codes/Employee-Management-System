
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import check_password_hash
from database import get_db_connection, initialize_database

app = Flask(__name__)
app.secret_key = "employee_management_secret_key"

initialize_database()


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
        departments=departments,
        filtered_count=filtered_count
    )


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

        conn = get_db_connection()

        try:
            conn.execute(
                """
                INSERT INTO employees
                (name, email, phone, department, designation, salary, joining_date)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name, email, phone, department,
                    designation, salary, joining_date
                )
            )

            conn.commit()

            flash("Employee added successfully!", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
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

        if not all([
            name, email, department,
            designation, salary_text, joining_date
        ]):
            flash("Please fill in all required fields.", "error")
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

        try:
            conn.execute(
                """
                UPDATE employees
                SET name = ?, email = ?, phone = ?, department = ?,
                    designation = ?, salary = ?, joining_date = ?
                WHERE id = ?
                """,
                (
                    name, email, phone, department,
                    designation, salary, joining_date,
                    employee_id
                )
            )

            conn.commit()
            flash("Employee details updated successfully!", "success")

            conn.close()
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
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
        "SELECT id FROM employees WHERE id = ?",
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

    flash("Employee deleted successfully!", "success")

    return redirect(url_for("dashboard"))


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
