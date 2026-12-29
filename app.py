import json, os, random, secrets, sqlite3
import base64
import binascii
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from evaluator import evaluate_answer, extract_text_from_file, detect_plagiarism

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
DB_PATH = os.path.join(app.root_path, "answer_checker.db")
QUESTION_FILE = os.path.join(app.root_path, "data", "questions.json")
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_HANDWRITING_EXTENSIONS = {"png", "jpg", "jpeg", "bmp", "tiff", "tif", "pdf"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

@app.template_filter("from_json")
def from_json(value):
    return json.loads(value) if value else []

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student')""")
        con.execute("""CREATE TABLE IF NOT EXISTS questions(
            id INTEGER PRIMARY KEY, category TEXT, question TEXT, answer TEXT, marks INTEGER)""")
        columns = {row["name"] for row in con.execute("PRAGMA table_info(questions)").fetchall()}
        if "options" not in columns:
            con.execute("ALTER TABLE questions ADD COLUMN options TEXT")
        con.execute("UPDATE questions SET marks=2 WHERE options IS NOT NULL AND marks!=2")
        con.execute("""CREATE TABLE IF NOT EXISTS results(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, score REAL,
            total REAL, details TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        admin_username = os.environ.get("ADMIN_USERNAME", "admin")
        admin_password = os.environ.get("ADMIN_PASSWORD")
        admin = con.execute("SELECT id FROM users WHERE username=?", (admin_username,)).fetchone()
        if not admin and admin_password:
            con.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                        (admin_username, generate_password_hash(admin_password), "admin"))
        count = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        if count == 0:
            with open(QUESTION_FILE, encoding="utf-8") as f:
                for q in json.load(f):
                    options = json.dumps(q["options"]) if q.get("options") else None
                    con.execute("INSERT INTO questions(id,category,question,answer,marks,options) VALUES(?,?,?,?,?,?)",
                        (q["id"], q["category"], q["question"], q["answer"], q["marks"], options))
        else:
            with open(QUESTION_FILE, encoding="utf-8") as f:
                for q in json.load(f):
                    if q.get("options") and not con.execute(
                        "SELECT 1 FROM questions WHERE id=?", (q["id"],)
                    ).fetchone():
                        con.execute(
                            "INSERT INTO questions(id,category,question,answer,marks,options) VALUES(?,?,?,?,?,?)",
                            (q["id"], q["category"], q["question"], q["answer"], q["marks"], json.dumps(q["options"]))
                        )

def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("You do not have permission to view that page.", "error")
                return redirect(url_for("home"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        if len(username) < 3 or len(password) < 6:
            flash("Username must be at least 3 characters and password at least 6 characters.", "error")
        else:
            try:
                with db() as con:
                    con.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                                (username, generate_password_hash(password), "student"))
                flash("Registration successful. Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That username is already taken.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.update(user_id=user["id"], username=user["username"], role=user["role"])
            return redirect(url_for("admin_dashboard" if user["role"]=="admin" else "student_dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    with db() as con:
        questions = con.execute("SELECT * FROM questions ORDER BY id").fetchall()
        results = con.execute("""SELECT results.*, users.username FROM results
            JOIN users ON users.id=results.user_id ORDER BY results.id DESC""").fetchall()
    flagged_results = []
    webcam_verified_count = 0
    for result in results:
        try:
            details = json.loads(result["details"])
        except (TypeError, json.JSONDecodeError):
            details = []
        if details and details[0].get("webcam_status") == "verified":
            webcam_verified_count += 1
        alerts = [
            {"question": detail["question"], "matches": detail.get("plagiarism_matches", [])}
            for detail in details
            if detail.get("plagiarism_matches")
        ]
        if alerts:
            flagged_results.append({"id": result["id"], "username": result["username"], "alerts": alerts})
    return render_template(
        "admin_dashboard.html",
        questions=questions,
        results=results,
        flagged_results=flagged_results,
        webcam_verified_count=webcam_verified_count,
    )

@app.route("/admin/plagiarism")
@login_required("admin")
def plagiarism_report():
    with db() as con:
        results = con.execute(
            """SELECT results.*, users.username FROM results
               JOIN users ON users.id=results.user_id ORDER BY results.id DESC"""
        ).fetchall()
    report = []
    for result in results:
        try:
            details = json.loads(result["details"])
        except (TypeError, json.JSONDecodeError):
            continue
        for detail in details:
            if detail.get("plagiarism_matches"):
                report.append({
                    "result_id": result["id"],
                    "student": result["username"],
                    "question": detail["question"],
                    "matches": detail["plagiarism_matches"],
                })
    return render_template("admin_dashboard.html", questions=[], results=results, flagged_results=report, plagiarism_only=True)

@app.route("/admin/add-question", methods=["GET","POST"])
@login_required("admin")
def add_question():
    if request.method == "POST":
        category = request.form.get("category","").strip()
        question = request.form.get("question","").strip()
        answer = request.form.get("answer","").strip()
        question_type = request.form.get("question_type", "subjective")
        options = None
        if question_type == "mcq":
            mcq_options = [request.form.get(f"option_{i}", "").strip() for i in range(1, 5)]
            if any(not option or len(option.split()) != 1 for option in mcq_options):
                flash("MCQ options must be filled in and each option must contain only one word.", "error")
                return render_template("add_question.html")
            if answer not in mcq_options:
                flash("The correct answer must exactly match one of the four options.", "error")
                return render_template("add_question.html")
            options = json.dumps(mcq_options)
        try:
            marks = max(1, min(20, int(request.form.get("marks","5"))))
        except ValueError:
            marks = 5
        if question_type == "mcq":
            marks = 2
        if not all([category, question, answer]):
            flash("Please fill in every field.", "error")
        else:
            with db() as con:
                new_id = con.execute("SELECT COALESCE(MAX(id),0)+1 FROM questions").fetchone()[0]
                con.execute("INSERT INTO questions(id,category,question,answer,marks,options) VALUES(?,?,?,?,?,?)",
                            (new_id, category, question, answer, marks, options))
            flash("Question added successfully.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("add_question.html")

@app.route("/admin/delete/<int:qid>", methods=["POST"])
@login_required("admin")
def delete_question(qid):
    with db() as con:
        con.execute("DELETE FROM questions WHERE id=?", (qid,))
    flash("Question deleted.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/student")
@login_required("student")
def student_dashboard():
    with db() as con:
        count = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        past = con.execute("SELECT * FROM results WHERE user_id=? ORDER BY id DESC", (session["user_id"],)).fetchall()
    return render_template("student_dashboard.html", count=count, results=past)

@app.route("/exam", methods=["GET","POST"])
@login_required("student")
def exam():
    if request.method == "POST":
        ids = request.form.getlist("question_id")
        details, score, total = [], 0.0, 0.0
        webcam_snapshot = request.form.get("webcam_snapshot", "")
        webcam_file = ""
        if webcam_snapshot.startswith("data:image/jpeg;base64,"):
            try:
                snapshot_data = base64.b64decode(webcam_snapshot.split(",", 1)[1])
                webcam_file = os.path.join(
                    UPLOAD_FOLDER,
                    f"{session['user_id']}_exam_{random.randint(100000,999999)}.jpg",
                )
                with open(webcam_file, "wb") as snapshot:
                    snapshot.write(snapshot_data)
            except (ValueError, binascii.Error, OSError):
                webcam_file = ""
        webcam_status = "verified" if webcam_file else "unavailable"
        with db() as con:
            prior_results = con.execute(
                """SELECT results.details, users.username
                   FROM results JOIN users ON users.id=results.user_id
                   WHERE results.user_id != ?""",
                (session["user_id"],),
            ).fetchall()
            for qid in ids:
                q = con.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
                if not q: continue
                student_answer = request.form.get(f"answer_{qid}","").strip()
                handwriting = request.files.get(f"handwriting_{qid}")
                handwritten_text = ""
                handwriting_file = ""
                handwriting_status = ""
                if handwriting and handwriting.filename:
                    extension = handwriting.filename.rsplit(".", 1)[-1].lower()
                    if extension not in ALLOWED_HANDWRITING_EXTENSIONS:
                        flash("Handwritten answers must be PNG, JPG, TIFF, BMP, or PDF files.", "error")
                        continue
                    filename = f"{session['user_id']}_{qid}_{secure_filename(handwriting.filename)}"
                    handwriting_file = os.path.join(UPLOAD_FOLDER, filename)
                    handwriting.save(handwriting_file)
                    handwritten_text = extract_text_from_file(handwriting_file)
                    if handwritten_text:
                        student_answer = handwritten_text
                        handwriting_status = "ocr_success"
                    else:
                        student_answer = "[Handwritten submission: OCR text could not be extracted]"
                        handwriting_status = "ocr_failed"
                options = json.loads(q["options"]) if q["options"] else None
                if options:
                    is_correct = student_answer.lower() == q["answer"].strip().lower()
                    awarded = q["marks"] if is_correct else 0.0
                    similarity = 100.0 if is_correct else 0.0
                    feedback = "Correct answer." if is_correct else f"The correct answer is {q['answer']}."
                else:
                    awarded, similarity, feedback = evaluate_answer(student_answer, q["answer"], q["marks"])
                    if handwritten_text:
                        feedback = "Handwritten answer OCR'd and evaluated. " + feedback

                previous_answers = []
                for prior in prior_results:
                    try:
                        prior_details = json.loads(prior["details"])
                    except (TypeError, json.JSONDecodeError):
                        continue
                    for prior_detail in prior_details:
                        prior_question_id = str(prior_detail.get("question_id", ""))
                        prior_question_text = str(prior_detail.get("question", "")).strip()
                        if (
                            prior_question_id == str(qid)
                            or (
                                prior_question_id == ""
                                and prior_question_text == str(q["question"]).strip()
                            )
                        ):
                            previous_answers.append({
                                "username": prior["username"],
                                "student_answer": prior_detail.get("student_answer", ""),
                            })
                plagiarism_matches = (
                    []
                    if options
                    else detect_plagiarism(student_answer, previous_answers)
                )
                score += awarded
                total += q["marks"]
                details.append({"question_id": q["id"], "question": q["question"], "student_answer": student_answer,
                                "marks": q["marks"], "awarded": awarded,
                                "similarity": similarity, "feedback": feedback,
                                "handwriting_file": os.path.relpath(handwriting_file, app.root_path).replace("\\", "/") if handwriting_file else "",
                                "handwriting_status": handwriting_status,
                                "webcam_status": webcam_status,
                                "webcam_file": os.path.relpath(webcam_file, app.root_path).replace("\\", "/") if webcam_file else "",
                                "plagiarism_matches": plagiarism_matches})
            cur = con.execute("INSERT INTO results(user_id,score,total,details) VALUES(?,?,?,?)",
                              (session["user_id"], score, total, json.dumps(details)))
            result_id = cur.lastrowid
        return redirect(url_for("result", result_id=result_id))
    with db() as con:
        random_questions = con.execute(
            "SELECT * FROM questions WHERE options IS NULL ORDER BY RANDOM() LIMIT 10"
        ).fetchall()
        mcq_questions = con.execute(
            "SELECT * FROM questions WHERE options IS NOT NULL"
        ).fetchall()
    questions = random_questions + mcq_questions
    random.shuffle(questions)
    total_marks = sum(q["marks"] for q in questions)
    return render_template("exam.html", questions=questions, total_marks=total_marks)

@app.route("/result/<int:result_id>")
@login_required()
def result(result_id):
    with db() as con:
        item = con.execute("SELECT * FROM results WHERE id=?", (result_id,)).fetchone()
    if not item or (session["role"] != "admin" and item["user_id"] != session["user_id"]):
        flash("Result not found.", "error")
        return redirect(url_for("home"))
    return render_template("result.html", result=item, details=json.loads(item["details"]))

@app.errorhandler(404)
def not_found(_):
    return render_template("index.html"), 404

init_db()
if __name__ == "__main__":
    app.run(debug=True)
