from flask import Flask, render_template, request, redirect, url_for, session, Response
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from fractions import Fraction

import sqlite3
import json
import random
import csv
import io

app = Flask(__name__)
app.secret_key = "my_secret_key"

DATABASE = "math_app.db"


# ---------------- DATABASE ----------------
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
            password_hash TEXT NOT NULL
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

    conn.commit()
    conn.close()


# ---------------- QUESTIONS ----------------
def load_questions():
    with open("questions.json", "r") as f:
        return json.load(f)


# ---------------- HOME ----------------
@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))

    questions = load_questions()
    topics = sorted(list(set(q["topic"] for q in questions)))
    return render_template("home.html", topics=topics, full_name=session.get("full_name"))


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
                    "INSERT INTO users (full_name, username, password_hash) VALUES (?, ?, ?)",
                    (full_name, username, password_hash)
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
    if "user_id" not in session:
        return redirect(url_for("login"))

    questions = load_questions()
    topic_questions = [q for q in questions if q["topic"] == topic]

    selected = random.sample(topic_questions, min(3, len(topic_questions)))

    session["topic"] = topic
    session["questions"] = selected
    session["current_index"] = 0
    session["score"] = 0
    session["answered"] = False
    session["feedback"] = ""
    session["correct_answer"] = ""
    session["result_saved"] = False
    session["wrong_questions"] = []

    return redirect(url_for("quiz"))

# ---------------- QUIZ ----------------
@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    if "user_id" not in session:
        return redirect(url_for("login"))

    questions = session.get("questions", [])
    current_index = session.get("current_index", 0)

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
        topic=session.get("topic", "")
    )


# ---------------- NEXT QUESTION ----------------
@app.route("/next")
def next_question():
    if "user_id" not in session:
        return redirect(url_for("login"))

    session["current_index"] = session.get("current_index", 0) + 1
    session["answered"] = False
    session["feedback"] = ""
    session["correct_answer"] = ""
    return redirect(url_for("quiz"))


# ---------------- RESULT ----------------
@app.route("/result")
def result():
    if "user_id" not in session:
        return redirect(url_for("login"))

    score = session.get("score", 0)
    questions = session.get("questions", [])
    total = len(questions)
    topic = session.get("topic", "unknown")

    if not session.get("result_saved", False):
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO results (user_id, topic, score, total, timestamp) VALUES (?, ?, ?, ?, ?)",
            (
                session["user_id"],
                topic,
                score,
                total,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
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
        has_wrong_questions=len(session.get("wrong_questions", [])) > 0
    )

# ------------- EQUIVALENT ANSWER ------------------
def answers_match(student_answer, real_answer):
    student_answer = student_answer.strip()
    real_answer = real_answer.strip()

    # First try exact text match
    if student_answer == real_answer:
        return True

    # Then try numeric equivalence
    try:
        student_value = float(Fraction(student_answer))
        real_value = float(Fraction(real_answer))
        return abs(student_value - real_value) < 0.0001
    except:
        return False

# ---------------- RETRY WRONG ----------------
@app.route("/retry_wrong")
def retry_wrong():
    if "user_id" not in session:
        return redirect(url_for("login"))

    wrong_questions = session.get("wrong_questions", [])

    if not wrong_questions:
        return redirect(url_for("home"))

    session["questions"] = wrong_questions
    session["current_index"] = 0
    session["score"] = 0
    session["answered"] = False
    session["feedback"] = ""
    session["correct_answer"] = ""
    session["result_saved"] = False
    session["wrong_questions"] = []

    return redirect(url_for("quiz"))


# ---------------- RESULTS DASHBOARD ----------------
@app.route("/results")
def view_results():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT results.topic, results.score, results.total, results.timestamp, users.full_name
        FROM results
        JOIN users ON results.user_id = users.id
        ORDER BY results.id DESC
    """)
    results = cur.fetchall()
    conn.close()

    return render_template("results.html", results=results)


# ---------------- EXPORT CSV ----------------
@app.route("/export")
def export_results():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT users.full_name, results.topic, results.score, results.total, results.timestamp
        FROM results
        JOIN users ON results.user_id = users.id
        ORDER BY results.id DESC
    """)
    results = cur.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Student Name", "Topic", "Score", "Total", "Timestamp"])

    for r in results:
        writer.writerow([
            r["full_name"],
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


# ---------------- ADD QUESTION TO DATABASE----------------
@app.route("/add", methods=["GET", "POST"])
def add_question():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        topic = request.form.get("topic")
        question = request.form.get("question")
        q_type = request.form.get("type")
        answer = request.form.get("answer")

        new_q = {
            "topic": topic,
            "type": q_type,
            "question": question,
            "answer": answer
        }

        if q_type == "multiple_choice":
            choices_raw = request.form.get("choices", "")
            new_q["choices"] = [c.strip() for c in choices_raw.split(",") if c.strip()]

        data = load_questions()
        data.append(new_q)

        with open("questions.json", "w") as f:
            json.dump(data, f, indent=2)

        return redirect(url_for("home"))

    return render_template("add.html")

# ------ SHOW STUDENT HISTORY ----------
@app.route("/history")
def student_history():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT topic, score, total, timestamp
        FROM results
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],))

    history = cur.fetchall()
    conn.close()

    return render_template(
        "history.html",
        history=history,
        full_name=session.get("full_name", "")
    )

# ---------------- RUN ----------------
if __name__ == "__main__":
    init_db()
    app.run(debug=True)