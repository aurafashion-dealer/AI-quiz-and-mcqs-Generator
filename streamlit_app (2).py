"""Streamlit screens, authentication and SQLite storage for the quiz generator."""
import hashlib, hmac, json, os, secrets, sqlite3, time
from contextlib import closing
import streamlit as st
import generator as gen

st.set_page_config(page_title="AI Quiz Generator", page_icon="📝")
try:
    for k in ("LLM_URL", "LLM_KEY", "LLM_MODEL", "INSTRUCTOR_CODE"):
        if k in st.secrets:
            os.environ[k] = st.secrets[k]
except FileNotFoundError:
    pass

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, hash BLOB, role TEXT);
CREATE TABLE IF NOT EXISTS quizzes(id INTEGER PRIMARY KEY, owner TEXT, title TEXT, difficulty TEXT,
  minutes INT, questions TEXT, assigned TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, quiz INT, student TEXT, answers TEXT,
  score INT, total INT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS starts(quiz INT, student TEXT, t REAL, PRIMARY KEY(quiz, student));
"""

def db(sql, args=()):
    """Run one SQL statement and return all rows."""
    with closing(sqlite3.connect("quiz.db")) as con:
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
        with con:
            return con.execute(sql, args).fetchall()

def hashed(pw, salt):
    """Salted PBKDF2-SHA256 password hash."""
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 600_000)

def auth():
    """Login and signup screen."""
    st.title("AI Quiz & MCQ Generator")
    login, signup = st.tabs(["Log in", "Sign up"])
    with login, st.form("login"):
        name = st.text_input("Username").strip().lower()
        pw = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            u = db("SELECT * FROM users WHERE name=?", (name,))
            if u and hmac.compare_digest(u[0]["hash"], hashed(pw, u[0]["salt"])):
                st.session_state.user = (name, u[0]["role"])
                st.rerun()
            st.error("Wrong username or password.")
    with signup, st.form("signup"):
        name = st.text_input("New username").strip().lower()
        pw = st.text_input("New password (8+ characters)", type="password")
        role = st.selectbox("Role", ["student", "instructor"])
        code = st.text_input("Instructor code (instructors only)", type="password")
        if st.form_submit_button("Create account"):
            if not name or len(pw) < 8:
                st.error("Enter a username and a password of at least 8 characters.")
            elif db("SELECT 1 FROM users WHERE name=?", (name,)):
                st.error("That username is taken.")
            elif role == "instructor" and code != os.getenv("INSTRUCTOR_CODE", "teach123"):
                st.error("The instructor code is wrong.")
            else:
                salt = secrets.token_bytes(16)
                db("INSERT INTO users VALUES(?,?,?,?)", (name, salt, hashed(pw, salt), role))
                st.success("Account created. Open the Log in tab.")

def instructor(me):
    """Create, publish and monitor quizzes."""
    make, manage, results = st.tabs(["Create quiz", "Review and publish", "Student results"])
    with make:
        title = st.text_input("Title (include source citation)")
        file = st.file_uploader("Upload material", type=["pdf", "docx", "txt"])
        pasted = st.text_area("Or paste text here", height=150)
        if file or pasted:
            try:
                text = gen.extract_text(file.name, file.getvalue()) if file else gen.clean(pasted)
            except ValueError as e:
                st.error(str(e))
            else:
                topic = st.selectbox("Topic", ["All topics"] + gen.topics(text))
                n = st.number_input("Number of questions", 1, 30, 5)
                level = st.selectbox("Difficulty", ["easy", "medium", "hard"])
                kind = st.selectbox("Question type", ["mcq", "truefalse", "fill"])
                minutes = st.number_input("Time limit in minutes (0 = none)", 0, 180, 0)
                if st.button("Generate quiz", type="primary"):
                    try:
                        with st.spinner("Generating questions"):
                            qs = gen.generate(text, n, level, kind, "" if topic == "All topics" else topic)
                        db("INSERT INTO quizzes(owner,title,difficulty,minutes,questions) VALUES(?,?,?,?,?)",
                           (me, title or "Untitled quiz", level, minutes, json.dumps(qs)))
                        st.success(f"{len(qs)} questions created. Open Review and publish.")
                    except ValueError as e:
                        st.error(str(e))
    with manage:
        for q in db("SELECT * FROM quizzes WHERE owner=? ORDER BY id DESC", (me,)):
            with st.expander(f"{q['title']} ({q['difficulty']}), quiz {q['id']}"):
                for i, x in enumerate(json.loads(q["questions"]), 1):
                    st.markdown(f"**{i}. {x['question']}**")
                    st.write("Options: " + ", ".join(x["options"]))
                    st.write("Correct: " + x["answer"])
                    st.caption(f"{x['explanation']} (Topic: {x['topic']})")
                who = st.text_input('Who can attempt? "all" or usernames with commas', q["assigned"], key=f"a{q['id']}")
                if st.button("Save access", key=f"s{q['id']}"):
                    db("UPDATE quizzes SET assigned=? WHERE id=?", (who, q["id"]))
                    st.success("Access saved.")
    with results:
        rows = db("""SELECT a.student,q.title,a.score,a.total,a.created FROM attempts a
            JOIN quizzes q ON q.id=a.quiz WHERE q.owner=? ORDER BY a.id DESC""", (me,))
        if rows:
            st.dataframe([dict(r) for r in rows])
        else:
            st.info("No attempts yet.")

def submit(q, qs, me, late=False):
    """Score an attempt and save it."""
    ans = [st.session_state.get(f"q{q['id']}_{i}") or "" for i in range(len(qs))]
    score = sum(a == x["answer"] for a, x in zip(ans, qs))
    db("INSERT INTO attempts(quiz,student,answers,score,total) VALUES(?,?,?,?,?)",
       (q["id"], me, json.dumps(ans), score, len(qs)))
    db("DELETE FROM starts WHERE quiz=? AND student=?", (q["id"], me))
    st.session_state.done = "Time is over. Your quiz was submitted." if late else "Quiz submitted."
    st.session_state.pop("active", None)
    st.rerun(scope="app")

@st.fragment(run_every=1)
def timer(q, qs, me, end):
    """Countdown that submits the quiz at zero."""
    left = int(end - time.time())
    if left <= 0:
        submit(q, qs, me, late=True)
    st.metric("Time left", f"{left // 60}:{left % 60:02d}")

def student(me):
    """Attempt assigned quizzes and review history."""
    attempt, history = st.tabs(["Take a quiz", "My results"])
    with attempt:
        if msg := st.session_state.pop("done", None):
            st.success(msg + " See My results.")
        mine = {q["id"]: q for q in db("SELECT * FROM quizzes")
                if {"all", me} & {n.strip().lower() for n in q["assigned"].split(",")}}
        if not mine:
            st.info("No quiz has been assigned to you yet.")
        else:
            qid = st.selectbox("Quiz", list(mine), format_func=lambda i: f"{mine[i]['title']} ({mine[i]['difficulty']})")
            if st.button("Start quiz"):
                st.session_state.active = qid
            if st.session_state.get("active") == qid:
                q, qs = mine[qid], json.loads(mine[qid]["questions"])
                if q["minutes"]:
                    db("INSERT OR IGNORE INTO starts VALUES(?,?,?)", (qid, me, time.time()))
                    start = db("SELECT t FROM starts WHERE quiz=? AND student=?", (qid, me))[0]["t"]
                    timer(q, qs, me, start + q["minutes"] * 60)
                for i, x in enumerate(qs):
                    st.radio(f"{i + 1}. {x['question']}", x["options"], index=None, key=f"q{qid}_{i}")
                done = sum(st.session_state.get(f"q{qid}_{i}") is not None for i in range(len(qs)))
                st.progress(done / len(qs), f"{done} of {len(qs)} answered")
                if st.button("Submit answers", type="primary"):
                    submit(q, qs, me)
    with history:
        for a in db("""SELECT a.*,q.title,q.questions FROM attempts a JOIN quizzes q ON q.id=a.quiz
                WHERE a.student=? ORDER BY a.id DESC""", (me,)):
            with st.expander(f"{a['title']}: {a['score']}/{a['total']} ({round(100 * a['score'] / a['total'])}%), {a['created']}"):
                for x, given in zip(json.loads(a["questions"]), json.loads(a["answers"])):
                    st.markdown(f"**{x['question']}**")
                    (st.success if given == x["answer"] else st.error)(
                        f"Your answer: {given or 'Not answered'}. Correct: {x['answer']}")
                    st.caption(x["explanation"])

if "user" not in st.session_state:
    auth()
else:
    name, role = st.session_state.user
    st.sidebar.write(f"{name} ({role})")
    if st.sidebar.button("Log out"):
        st.session_state.clear()
        st.rerun()
    st.title("Instructor dashboard" if role == "instructor" else "Student quizzes")
    (instructor if role == "instructor" else student)(name)
