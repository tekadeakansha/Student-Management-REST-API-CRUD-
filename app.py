from flask import Flask, request, jsonify, g
import sqlite3
import re

app = Flask(__name__)
DB_NAME = "students.db"

VALID_GRADES  = ["A+", "A", "B+", "B", "C+", "C", "D", "F"]
VALID_COURSES = [
    "Computer Science", "Mathematics", "Physics", "Chemistry",
    "Biology", "Commerce", "Arts", "Engineering", "MBA", "BCA", "BBA"
]

# ─────────────────────────────────────────────
# DB: open once per request, close automatically
# ─────────────────────────────────────────────
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_NAME, check_same_thread=False)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# ─────────────────────────────────────────────
# Create table on startup
# ─────────────────────────────────────────────
def init_db():
    with app.app_context():
        db = get_db()
        db.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                name      TEXT    NOT NULL,
                email     TEXT    NOT NULL UNIQUE,
                age       INTEGER NOT NULL,
                course    TEXT    NOT NULL,
                grade     TEXT,
                createdAt TEXT    DEFAULT (datetime('now'))
            )
        """)
        db.commit()
    print("✅ Database ready — students.db")

# ─────────────────────────────────────────────
# Input Validator
# ─────────────────────────────────────────────
def validate_student(data, is_update=False):
    errors = []
    name   = data.get("name")
    email  = data.get("email")
    age    = data.get("age")
    course = data.get("course")
    grade  = data.get("grade")

    if not is_update:
        if not name:        errors.append("'name' is required")
        if not email:       errors.append("'email' is required")
        if age is None:     errors.append("'age' is required")
        if not course:      errors.append("'course' is required")

    if name is not None:
        if not isinstance(name, str) or len(name.strip()) < 2:
            errors.append("'name' must be at least 2 characters")
        elif not re.match(r"^[A-Za-z\s]+$", name):
            errors.append("'name' must contain only letters and spaces")
        elif len(name) > 50:
            errors.append("'name' must be under 50 characters")

    if email is not None:
        if not re.match(r"^[\w\.-]+@[\w\.-]+\.\w{2,}$", str(email)):
            errors.append("'email' format is invalid  e.g. abc@gmail.com")

    if age is not None:
        if not isinstance(age, int) or isinstance(age, bool):
            errors.append("'age' must be a whole number")
        elif age < 5 or age > 100:
            errors.append("'age' must be between 5 and 100")

    if course is not None:
        if course not in VALID_COURSES:
            errors.append(f"'course' must be one of: {', '.join(VALID_COURSES)}")

    if grade is not None:
        if grade not in VALID_GRADES:
            errors.append(f"'grade' must be one of: {', '.join(VALID_GRADES)}")

    return errors

# ─────────────────────────────────────────────
# Welcome
# ─────────────────────────────────────────────
@app.route("/")
def home():
    return jsonify({
        "message": "Student Management API is running!",
        "endpoints": {
            "POST   /students":     "Add a student",
            "GET    /students":     "View all students",
            "GET    /students/:id": "View a specific student",
            "PUT    /students/:id": "Update student details",
            "DELETE /students/:id": "Delete a student"
        },
        "valid_courses": VALID_COURSES,
        "valid_grades":  VALID_GRADES
    })

# ─────────────────────────────────────────────
# POST /students  →  Add a student
# ─────────────────────────────────────────────
@app.route("/students", methods=["POST"])
def create_student():
    body = request.get_json()
    if not body:
        return jsonify({"success": False, "message": "Request body is missing or not JSON"}), 400

    errors = validate_student(body)
    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    try:
        db = get_db()
        cur = db.execute(
            "INSERT INTO students (name, email, age, course, grade) VALUES (?, ?, ?, ?, ?)",
            (body["name"].strip(), body["email"].strip().lower(),
             body["age"], body["course"], body.get("grade"))
        )
        db.commit()
        student = db.execute("SELECT * FROM students WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify({"success": True, "message": "Student added successfully",
                        "data": dict(student)}), 201
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "message": "This email is already registered"}), 400

# ─────────────────────────────────────────────
# GET /students  →  View all students
# ─────────────────────────────────────────────
@app.route("/students", methods=["GET"])
def get_all_students():
    db = get_db()
    rows = db.execute("SELECT * FROM students ORDER BY id").fetchall()
    return jsonify({"success": True, "count": len(rows),
                    "data": [dict(r) for r in rows]})

# ─────────────────────────────────────────────
# GET /students/<id>  →  View a specific student
# ─────────────────────────────────────────────
@app.route("/students/<int:id>", methods=["GET"])
def get_student(id):
    row = get_db().execute("SELECT * FROM students WHERE id = ?", (id,)).fetchone()
    if not row:
        return jsonify({"success": False, "message": f"No student found with id {id}"}), 404
    return jsonify({"success": True, "data": dict(row)})

# ─────────────────────────────────────────────
# PUT /students/<id>  →  Update student details
# ─────────────────────────────────────────────
@app.route("/students/<int:id>", methods=["PUT"])
def update_student(id):
    db  = get_db()
    row = db.execute("SELECT * FROM students WHERE id = ?", (id,)).fetchone()
    if not row:
        return jsonify({"success": False, "message": f"No student found with id {id}"}), 404

    body = request.get_json() or {}
    if not body:
        return jsonify({"success": False, "message": "No data provided to update"}), 400

    errors = validate_student(body, is_update=True)
    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    old = dict(row)
    upd = {
        "name":   body.get("name",   old["name"]),
        "email":  body.get("email",  old["email"]),
        "age":    body.get("age",    old["age"]),
        "course": body.get("course", old["course"]),
        "grade":  body.get("grade",  old["grade"]),
    }
    db.execute(
        "UPDATE students SET name=?, email=?, age=?, course=?, grade=? WHERE id=?",
        (upd["name"], upd["email"], upd["age"], upd["course"], upd["grade"], id)
    )
    db.commit()
    updated = db.execute("SELECT * FROM students WHERE id = ?", (id,)).fetchone()
    return jsonify({"success": True, "message": "Student updated successfully",
                    "data": dict(updated)})

# ─────────────────────────────────────────────
# DELETE /students/<id>  →  Delete a student
# ─────────────────────────────────────────────
@app.route("/students/<int:id>", methods=["DELETE"])
def delete_student(id):
    db  = get_db()
    row = db.execute("SELECT * FROM students WHERE id = ?", (id,)).fetchone()
    if not row:
        return jsonify({"success": False, "message": f"No student found with id {id}"}), 404

    db.execute("DELETE FROM students WHERE id = ?", (id,))
    db.commit()
    return jsonify({"success": True,
                    "message": f'Student "{row["name"]}" deleted successfully'})

# ─────────────────────────────────────────────
# Start
# ─────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    print("Running at http://localhost:5000")
    app.run(debug=True, port=5000)