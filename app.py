from flask import Flask, render_template, request, redirect, url_for, session, Response, flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from fractions import Fraction
import sqlite3
import json
import random
import csv
import io
import os

app = Flask(__name__)
app.secret_key = "my_secret_key"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
QUESTIONS_FILE = os.path.join(BASE_DIR, "questions.json")
APP_READY = False


# ---------------- DATABASE ----------------
def can_use_database_path(path):
    conn = None

    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)

        conn = sqlite3.connect(path)
        cur = conn.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS _db_healthcheck (id INTEGER PRIMARY KEY)")
        conn.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            conn.close()


def resolve_database_path():
    preferred_path = os.path.join(BASE_DIR, "math_app.db")

    if can_use_database_path(preferred_path):
        return preferred_path

    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        fallback_path = os.path.join(local_appdata, "math_mvp", "math_app.db")
        if can_use_database_path(fallback_path):
            return fallback_path

    return preferred_path


DATABASE = resolve_database_path()


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            topic TEXT NOT NULL,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            topic TEXT NOT NULL,
            questions_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            completed_at TEXT,
            result_id INTEGER,
            FOREIGN KEY (teacher_id) REFERENCES users (id),
            FOREIGN KEY (student_id) REFERENCES users (id),
            FOREIGN KEY (result_id) REFERENCES results (id)
        )
    """)

    conn.commit()
    conn.close()


def create_default_teacher():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM users WHERE username = ?", ("teacher",))
    existing_teacher = cur.fetchone()

    if not existing_teacher:
        password_hash = generate_password_hash("teach123")
        cur.execute(
            "INSERT INTO users (full_name, username, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Teacher Account", "teacher", password_hash, "teacher")
        )
        conn.commit()

    conn.close()


# ---------------- HELPERS ----------------
def load_questions():
    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_questions(questions):
    with open(QUESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(questions, f, indent=2)


def build_question_from_form(form):
    topic = form.get("topic", "").strip()
    question = form.get("question", "").strip()
    q_type = form.get("type", "").strip()
    answer = form.get("answer", "").strip()

    if not topic or not question or not answer:
        return None, "Topic, question, and answer are required."

    if q_type not in {"multiple_choice", "short_answer"}:
        return None, "Choose a valid question type."

    new_question = {
        "topic": topic,
        "type": q_type,
        "question": question,
        "answer": answer
    }

    if q_type == "multiple_choice":
        choices_raw = form.get("choices", "")
        choices = [c.strip() for c in choices_raw.split(",") if c.strip()]

        if len(choices) < 2:
            return None, "Multiple-choice questions need at least two choices."

        if answer not in choices:
            return None, "The correct answer must match one of the provided choices."

        new_question["choices"] = choices

    return new_question, None


def get_question_by_index(question_index):
    questions = load_questions()

    if question_index < 0 or question_index >= len(questions):
        return questions, None

    return questions, questions[question_index]


def answers_match(student_answer, real_answer):
    student_answer = student_answer.strip()
    real_answer = real_answer.strip()

    if student_answer == real_answer:
        return True

    try:
        student_value = float(Fraction(student_answer))
        real_value = float(Fraction(real_answer))
        return abs(student_value - real_value) < 0.0001
    except:
        return False


def start_quiz_session(questions, topic, assignment_id=None, assignment_title=""):
    session["topic"] = topic
    session["questions"] = questions
    session["current_index"] = 0
    session["score"] = 0
    session["answered"] = False
    session["feedback"] = ""
    session["correct_answer"] = ""
    session["result_saved"] = False
    session["wrong_questions"] = []
    session["assignment_id"] = assignment_id
    session["assignment_title"] = assignment_title


def get_student(student_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM users WHERE id = ? AND role = 'student'",
        (student_id,)
    )
    student = cur.fetchone()
    conn.close()
    return student


def get_student_assignments(student_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT
            assignments.id,
            assignments.title,
            assignments.topic,
            assignments.created_at,
            assignments.completed_at,
            results.score,
            results.total,
            results.timestamp AS graded_at
        FROM assignments
        LEFT JOIN results ON results.id = assignments.result_id
        WHERE assignments.student_id = ?
        ORDER BY assignments.id DESC
    """, (student_id,))
    assignments = cur.fetchall()
    conn.close()
    return assignments


def get_assignment_topic(questions):
    topics = {question["topic"] for question in questions}

    if len(topics) == 1:
        return topics.pop()

    return "mixed_review"


def get_default_assignment_title(questions):
    if not questions:
        return "Assignment"

    assignment_topic = get_assignment_topic(questions)

    if assignment_topic == "mixed_review":
        return f"Mixed Review ({len(questions)} questions)"

    return f"{assignment_topic.replace('_', ' ').title()} Assignment"


def is_logged_in():
    return "user_id" in session


def is_teacher():
    return session.get("role") == "teacher"


# ---------------- HOME ----------------
@app.before_request
def ensure_app_ready():
    global APP_READY

    if APP_READY:
        return

    init_db()
    create_default_teacher()
    APP_READY = True


@app.route("/")
def home():
    if not is_logged_in():
        return redirect(url_for("login"))

    questions = load_questions()
    topics = sorted(list(set(q["topic"] for q in questions)))
    assigned_work = []

    if not is_teacher():
        assigned_work = get_student_assignments(session["user_id"])

    return render_template(
        "home.html",
        topics=topics,
        full_name=session.get("full_name", "User"),
        role=session.get("role", "student"),
        assigned_work=assigned_work
    )


# ---------------- REGISTER ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    message = ""

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not full_name or not username or not password:
            message = "All fields are required."
        else:
            conn = get_db_connection()
            cur = conn.cursor()

            cur.execute("SELECT * FROM users WHERE username = ?", (username,))
            existing_user = cur.fetchone()

            if existing_user:
                message = "Username already exists."
            else:
                password_hash = generate_password_hash(password)
                cur.execute(
                    "INSERT INTO users (full_name, username, password_hash, role) VALUES (?, ?, ?, ?)",
                    (full_name, username, password_hash, "student")
                )
                conn.commit()
                conn.close()
                return redirect(url_for("login"))

            conn.close()

    return render_template("register.html", message=message)


# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cur.fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["full_name"] = user["full_name"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect(url_for("home"))
        else:
            message = "Invalid username or password."

    return render_template("login.html", message=message)


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------- START QUIZ ----------------
@app.route("/start/<topic>")
def start(topic):
    if not is_logged_in():
        return redirect(url_for("login"))

    questions = load_questions()
    topic_questions = [q for q in questions if q["topic"] == topic]

    if not topic_questions:
        flash("That topic does not have any available questions yet.")
        return redirect(url_for("home"))

    selected = random.sample(topic_questions, min(3, len(topic_questions)))
    start_quiz_session(selected, topic)

    return redirect(url_for("quiz"))


@app.route("/assignments/<int:assignment_id>/start")
def start_assignment(assignment_id):
    if not is_logged_in():
        return redirect(url_for("login"))

    if is_teacher():
        return redirect(url_for("home"))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, title, topic, questions_json, completed_at
        FROM assignments
        WHERE id = ? AND student_id = ?
    """, (assignment_id, session["user_id"]))
    assignment = cur.fetchone()
    conn.close()

    if assignment is None:
        flash("That assignment could not be found.")
        return redirect(url_for("home"))

    if assignment["completed_at"]:
        flash("That assignment has already been completed.")
        return redirect(url_for("home"))

    questions = json.loads(assignment["questions_json"])

    if not questions:
        flash("That assignment does not have any questions.")
        return redirect(url_for("home"))

    start_quiz_session(
        questions,
        assignment["topic"],
        assignment_id=assignment["id"],
        assignment_title=assignment["title"]
    )
    flash(f"Started assignment: {assignment['title']}")
    return redirect(url_for("quiz"))


# ---------------- QUIZ ----------------
@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    if not is_logged_in():
        return redirect(url_for("login"))

    questions = session.get("questions", [])
    current_index = session.get("current_index", 0)

    if not questions:
        flash("Start a quiz from the home page first.")
        return redirect(url_for("home"))

    if current_index >= len(questions):
        return redirect(url_for("result"))

    current_question = questions[current_index]

    if request.method == "POST" and not session.get("answered", False):
        student_answer = request.form.get("answer", "").strip()
        real_answer = str(current_question["answer"]).strip()

        if answers_match(student_answer, real_answer):
            session["feedback"] = "Correct!"
            session["correct_answer"] = ""
            session["score"] = session.get("score", 0) + 1
        else:
            session["feedback"] = "Incorrect."
            session["correct_answer"] = real_answer

            wrong_questions = session.get("wrong_questions", [])
            wrong_questions.append(current_question)
            session["wrong_questions"] = wrong_questions

        session["answered"] = True
        return redirect(url_for("quiz"))

    return render_template(
        "quiz.html",
        question=current_question,
        question_number=current_index + 1,
        total_questions=len(questions),
        feedback=session.get("feedback", ""),
        correct_answer=session.get("correct_answer", ""),
        answered=session.get("answered", False),
        full_name=session.get("full_name", ""),
        topic=session.get("topic", ""),
        assignment_title=session.get("assignment_title", ""),
        role=session.get("role")
    )


# ---------------- NEXT ----------------
@app.route("/next", methods=["POST"])
def next_question():
    if not is_logged_in():
        return redirect(url_for("login"))

    questions = session.get("questions", [])
    current_index = session.get("current_index", 0)

    if not questions:
        flash("Start a quiz from the home page first.")
        return redirect(url_for("home"))

    if current_index >= len(questions):
        return redirect(url_for("result"))

    if not session.get("answered", False):
        flash("Submit an answer before moving to the next question.")
        return redirect(url_for("quiz"))

    session["current_index"] = session.get("current_index", 0) + 1
    session["answered"] = False
    session["feedback"] = ""
    session["correct_answer"] = ""
    return redirect(url_for("quiz"))


# ---------------- RESULT ----------------
@app.route("/result")
def result():
    if not is_logged_in():
        return redirect(url_for("login"))

    score = session.get("score", 0)
    questions = session.get("questions", [])
    total = len(questions)
    topic = session.get("topic", "unknown")
    assignment_id = session.get("assignment_id")
    assignment_title = session.get("assignment_title", "")

    if total == 0:
        flash("There is no completed quiz to score yet.")
        return redirect(url_for("home"))

    if not session.get("result_saved", False):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO results (user_id, topic, score, total, timestamp) VALUES (?, ?, ?, ?, ?)",
            (
                session["user_id"],
                topic,
                score,
                total,
                timestamp
            )
        )
        result_id = cur.lastrowid

        if assignment_id:
            cur.execute(
                "UPDATE assignments SET completed_at = ?, result_id = ? WHERE id = ?",
                (timestamp, result_id, assignment_id)
            )

        conn.commit()
        conn.close()
        session["result_saved"] = True

    return render_template(
        "result.html",
        score=score,
        total=total,
        full_name=session.get("full_name", ""),
        topic=topic,
        assignment_title=assignment_title,
        has_wrong_questions=len(session.get("wrong_questions", [])) > 0,
        role=session.get("role")
    )


# ---------------- RETRY WRONG ----------------
@app.route("/retry_wrong")
def retry_wrong():
    if not is_logged_in():
        return redirect(url_for("login"))

    wrong_questions = session.get("wrong_questions", [])

    if not wrong_questions:
        return redirect(url_for("home"))

    start_quiz_session(wrong_questions, session.get("topic", "retry"))
    session["assignment_id"] = None
    session["assignment_title"] = ""

    return redirect(url_for("quiz"))


# ---------------- STUDENT HISTORY ----------------
@app.route("/history")
def student_history():
    if not is_logged_in():
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            results.topic,
            results.score,
            results.total,
            results.timestamp,
            assignments.title AS assignment_title
        FROM results
        LEFT JOIN assignments ON assignments.result_id = results.id
        WHERE user_id = ?
        ORDER BY results.id DESC
    """, (session["user_id"],))

    history = cur.fetchall()
    conn.close()

    return render_template(
        "history.html",
        history=history,
        full_name=session.get("full_name", ""),
        role=session.get("role")
    )


# ---------------- TEACHER ONLY: RESULTS DASHBOARD ----------------
@app.route("/results")
def view_results():
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            results.topic,
            results.score,
            results.total,
            results.timestamp,
            users.full_name,
            assignments.title AS assignment_title
        FROM results
        JOIN users ON results.user_id = users.id
        LEFT JOIN assignments ON assignments.result_id = results.id
        ORDER BY results.id DESC
    """)
    results = cur.fetchall()
    conn.close()

    return render_template("results.html", results=results, role=session.get("role"))


# ---------------- TEACHER ONLY: EXPORT ----------------
@app.route("/export")
def export_results():
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            users.full_name,
            assignments.title AS assignment_title,
            results.topic,
            results.score,
            results.total,
            results.timestamp
        FROM results
        JOIN users ON results.user_id = users.id
        LEFT JOIN assignments ON assignments.result_id = results.id
        ORDER BY results.id DESC
    """)
    results = cur.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Student Name", "Assignment", "Topic", "Score", "Total", "Timestamp"])

    for r in results:
        writer.writerow([
            r["full_name"],
            r["assignment_title"] or "",
            r["topic"],
            r["score"],
            r["total"],
            r["timestamp"]
        ])

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=results.csv"}
    )


# ---------------- TEACHER ONLY: MANAGE STUDENTS ----------------
@app.route("/students")
def manage_students():
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT
            users.id,
            users.full_name,
            users.username,
            (
                SELECT COUNT(*)
                FROM assignments
                WHERE assignments.student_id = users.id
            ) AS assignment_count,
            (
                SELECT COUNT(*)
                FROM results
                WHERE results.user_id = users.id
            ) AS result_count
        FROM users
        WHERE users.role = 'student'
        ORDER BY users.full_name COLLATE NOCASE, users.username COLLATE NOCASE
    """)
    students = cur.fetchall()
    conn.close()

    return render_template("manage_students.html", students=students, role=session.get("role"))


@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
def edit_student(student_id):
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    student = get_student(student_id)

    if student is None:
        flash("That student account could not be found.")
        return redirect(url_for("manage_students"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        new_password = request.form.get("new_password", "").strip()

        if not full_name or not username:
            flash("Full name and username are required.")
            return render_template("edit_student.html", student=student, role=session.get("role"))

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM users WHERE username = ? AND id != ?",
            (username, student_id)
        )
        existing_user = cur.fetchone()

        if existing_user:
            conn.close()
            flash("That username is already in use.")
            return render_template("edit_student.html", student=student, role=session.get("role"))

        if new_password:
            cur.execute("""
                UPDATE users
                SET full_name = ?, username = ?, password_hash = ?
                WHERE id = ? AND role = 'student'
            """, (full_name, username, generate_password_hash(new_password), student_id))
        else:
            cur.execute("""
                UPDATE users
                SET full_name = ?, username = ?
                WHERE id = ? AND role = 'student'
            """, (full_name, username, student_id))

        conn.commit()
        conn.close()
        flash("Student account updated successfully.")
        return redirect(url_for("manage_students"))

    return render_template("edit_student.html", student=student, role=session.get("role"))


@app.route("/students/<int:student_id>/delete", methods=["POST"])
def delete_student(student_id):
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    student = get_student(student_id)

    if student is None:
        flash("That student account could not be found.")
        return redirect(url_for("manage_students"))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM results WHERE user_id = ?", (student_id,))
    cur.execute("DELETE FROM assignments WHERE student_id = ?", (student_id,))
    cur.execute("DELETE FROM users WHERE id = ? AND role = 'student'", (student_id,))
    conn.commit()
    conn.close()

    flash(f"Deleted student account for {student['full_name']}.")
    return redirect(url_for("manage_students"))


# ---------------- TEACHER ONLY: ASSIGN WORK ----------------
@app.route("/assignments", methods=["GET", "POST"])
def manage_assignments():
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    students = []
    questions = load_questions()
    assignments = []

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, full_name, username
        FROM users
        WHERE role = 'student'
        ORDER BY full_name COLLATE NOCASE, username COLLATE NOCASE
    """)
    students = cur.fetchall()

    if request.method == "POST":
        student_id_raw = request.form.get("student_id", "").strip()
        assignment_title = request.form.get("title", "").strip()
        selected_indices = request.form.getlist("question_indices")

        if not student_id_raw:
            flash("Choose a student for the assignment.")
        elif not selected_indices:
            flash("Select at least one question to assign.")
        else:
            student = get_student(int(student_id_raw)) if student_id_raw.isdigit() else None

            if student is None:
                flash("That student account could not be found.")
            else:
                assigned_questions = []

                for index_raw in selected_indices:
                    if not index_raw.isdigit():
                        continue

                    question_index = int(index_raw)

                    if 0 <= question_index < len(questions):
                        assigned_questions.append(questions[question_index])

                if not assigned_questions:
                    flash("The selected questions could not be loaded.")
                else:
                    topic = get_assignment_topic(assigned_questions)
                    if not assignment_title:
                        assignment_title = get_default_assignment_title(assigned_questions)

                    cur.execute("""
                        INSERT INTO assignments (
                            teacher_id,
                            student_id,
                            title,
                            topic,
                            questions_json,
                            created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        session["user_id"],
                        student["id"],
                        assignment_title,
                        topic,
                        json.dumps(assigned_questions),
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    ))
                    conn.commit()
                    flash(f"Assigned {len(assigned_questions)} question(s) to {student['full_name']}.")

    cur.execute("""
        SELECT
            assignments.id,
            assignments.title,
            assignments.topic,
            assignments.questions_json,
            assignments.created_at,
            assignments.completed_at,
            students.full_name AS student_name,
            results.score,
            results.total,
            results.timestamp AS graded_at
        FROM assignments
        JOIN users AS students ON assignments.student_id = students.id
        LEFT JOIN results ON results.id = assignments.result_id
        ORDER BY assignments.id DESC
    """)
    assignment_rows = cur.fetchall()
    conn.close()

    for row in assignment_rows:
        assignment = dict(row)
        assignment["question_count"] = len(json.loads(row["questions_json"]))
        assignments.append(assignment)

    indexed_questions = list(enumerate(questions))

    return render_template(
        "assignments.html",
        students=students,
        questions=indexed_questions,
        assignments=assignments,
        role=session.get("role")
    )


# ---------------- TEACHER ONLY: ADD QUESTION ----------------
@app.route("/add", methods=["GET", "POST"])
def add_question():
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    if request.method == "POST":
        new_q, error = build_question_from_form(request.form)

        if error:
            flash(error)
            return render_template("add.html", role=session.get("role"))

        data = load_questions()
        data.append(new_q)
        save_questions(data)

        flash("Question added successfully.")
        return redirect(url_for("home"))

    return render_template("add.html", role=session.get("role"))


# ---------------- TEACHER ONLY: MANAGE QUESTIONS ----------------
@app.route("/questions")
def manage_questions():
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    questions = load_questions()
    indexed_questions = list(enumerate(questions))

    return render_template(
        "manage_questions.html",
        questions=indexed_questions,
        role=session.get("role")
    )


@app.route("/questions/<int:question_index>/edit", methods=["GET", "POST"])
def edit_question(question_index):
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    questions, question = get_question_by_index(question_index)

    if question is None:
        flash("That question could not be found.")
        return redirect(url_for("manage_questions"))

    if request.method == "POST":
        updated_question, error = build_question_from_form(request.form)

        if error:
            flash(error)
            return render_template(
                "edit_question.html",
                question=question,
                question_index=question_index,
                role=session.get("role")
            )

        questions[question_index] = updated_question
        save_questions(questions)
        flash("Question updated successfully.")
        return redirect(url_for("manage_questions"))

    return render_template(
        "edit_question.html",
        question=question,
        question_index=question_index,
        role=session.get("role")
    )


@app.route("/questions/<int:question_index>/delete", methods=["POST"])
def delete_question(question_index):
    if not is_logged_in():
        return redirect(url_for("login"))

    if not is_teacher():
        return redirect(url_for("home"))

    questions, question = get_question_by_index(question_index)

    if question is None:
        flash("That question could not be found.")
        return redirect(url_for("manage_questions"))

    questions.pop(question_index)
    save_questions(questions)
    flash("Question deleted successfully.")
    return redirect(url_for("manage_questions"))


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)
