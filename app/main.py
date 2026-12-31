from pathlib import Path
import sqlite3
import os, hmac, hashlib, secrets, time, csv, io, re
from fastapi import Request, Response, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi import UploadFile, File
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "kouplab.db"
UPLOAD_DIR = ROOT / "uploads" / "topics"

app = FastAPI(title="KoupLab API", version="0.1.0", description="Free competitive-exam learning platform")

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            slug TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            icon TEXT DEFAULT 'book-open',
            sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS chapters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            notes_url TEXT DEFAULT '',
            youtube_url TEXT DEFAULT '',
            sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS news_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'Daily News',
            summary TEXT DEFAULT '',
            published_on TEXT DEFAULT '',
            source_url TEXT DEFAULT '',
            is_published INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            placement TEXT NOT NULL,
            label TEXT DEFAULT 'Advertisement',
            image_url TEXT DEFAULT '',
            target_url TEXT DEFAULT '',
            is_active INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS topic_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            content TEXT DEFAULT '',
            youtube_url TEXT DEFAULT '',
            pdf_filename TEXT DEFAULT '',
            is_published INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, description TEXT DEFAULT '',
            subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
            chapter_id INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            duration_minutes INTEGER NOT NULL DEFAULT 10,
            marks_per_question REAL NOT NULL DEFAULT 1,
            negative_marks REAL NOT NULL DEFAULT 0,
            exam_name TEXT DEFAULT '', exam_year INTEGER,
            is_pyq INTEGER NOT NULL DEFAULT 0,
            is_published INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS test_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            test_id INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
            question_text TEXT NOT NULL, option_a TEXT NOT NULL, option_b TEXT NOT NULL,
            option_c TEXT NOT NULL, option_d TEXT NOT NULL,
            correct_option TEXT NOT NULL CHECK(correct_option IN ('A','B','C','D')),
            explanation TEXT DEFAULT '', sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS question_bank (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
            chapter_id INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            question_text TEXT NOT NULL, option_a TEXT NOT NULL, option_b TEXT NOT NULL,
            option_c TEXT NOT NULL, option_d TEXT NOT NULL,
            correct_option TEXT NOT NULL CHECK(correct_option IN ('A','B','C','D')),
            explanation TEXT DEFAULT '', difficulty TEXT NOT NULL DEFAULT 'Medium',
            exam_name TEXT DEFAULT '', exam_year INTEGER, is_pyq INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS test_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            test_id INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
            score REAL NOT NULL, total_marks REAL NOT NULL,
            correct_count INTEGER NOT NULL, attempted_count INTEGER NOT NULL,
            submitted_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS student_bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            test_id INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES test_questions(id) ON DELETE CASCADE,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, question_id)
        );
        CREATE TABLE IF NOT EXISTS student_progress (
            student_id INTEGER PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)
        # Safe additive migrations for installations created in earlier phases.
        def add_column(table, definition):
            column = definition.split()[0]
            existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")
        for definition in ("negative_marks REAL NOT NULL DEFAULT 0", "exam_name TEXT DEFAULT ''", "exam_year INTEGER", "is_pyq INTEGER NOT NULL DEFAULT 0"):
            add_column("tests", definition)
        for definition in ("attempt_token TEXT", "started_at REAL", "expires_at REAL", "completed_at REAL", "incorrect_count INTEGER NOT NULL DEFAULT 0", "unattempted_count INTEGER NOT NULL DEFAULT 0", "percentage REAL NOT NULL DEFAULT 0", "status TEXT NOT NULL DEFAULT 'legacy'"):
            add_column("test_attempts", definition)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_attempt_token ON test_attempts(attempt_token)")
        add_column("test_attempts", "student_id INTEGER REFERENCES students(id) ON DELETE SET NULL")
        count = conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
        if count == 0:
            subjects = [
                ("Mathematics", "mathematics", "Quantitative aptitude and mathematics", "calculator", 1),
                ("Computer", "computer", "Computer awareness and fundamentals", "monitor", 2),
                ("English", "english", "English grammar, vocabulary and comprehension", "book-open", 3),
                ("Reasoning", "reasoning", "Verbal and non-verbal reasoning", "brain", 4),
                ("General Knowledge", "gk", "Static general knowledge", "globe", 5),
                ("General Studies", "gs", "History, geography, polity, science and more", "landmark", 6),
                ("Current Affairs", "current-affairs", "Daily and monthly exam-oriented updates", "newspaper", 7),
            ]
            conn.executemany("INSERT INTO subjects(name,slug,description,icon,sort_order) VALUES(?,?,?,?,?)", subjects)
            computer_id = conn.execute("SELECT id FROM subjects WHERE slug='computer'").fetchone()[0]
            chapter_id = conn.execute("INSERT INTO chapters(subject_id,title,sort_order) VALUES(?,?,?)", (computer_id, "Computer Fundamentals", 1)).lastrowid
            sample_topics = ["Introduction to Computer", "Characteristics of Computer", "Generations of Computer", "Types of Computer", "Applications of Computer"]
            conn.executemany("INSERT INTO topics(chapter_id,title,sort_order) VALUES(?,?,?)", [(chapter_id, t, i) for i, t in enumerate(sample_topics, 1)])
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS student_daily_goals (
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            goal_date TEXT NOT NULL,
            target_minutes INTEGER NOT NULL DEFAULT 30,
            target_questions INTEGER NOT NULL DEFAULT 20,
            target_lessons INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY(student_id, goal_date)
        );
        CREATE TABLE IF NOT EXISTS student_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            activity_date TEXT NOT NULL,
            activity_type TEXT NOT NULL CHECK(activity_type IN ('study_minutes','questions','lessons')),
            quantity INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_student_activity_day ON student_activity(student_id,activity_date);
        CREATE TABLE IF NOT EXISTS student_revision_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            test_id INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES test_questions(id) ON DELETE CASCADE,
            reason TEXT NOT NULL DEFAULT 'incorrect',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','reviewed')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id,question_id)
        );
        """)
        # Phase 3.6 additive schema: live tests, display names, and syllabus tracking.
        for definition in ("live_start REAL", "live_end REAL", "live_status TEXT NOT NULL DEFAULT 'draft'"):
            add_column("tests", definition)
        add_column("students", "display_name TEXT DEFAULT ''")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS syllabus_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            exam_name TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, exam_name)
        );
        CREATE TABLE IF NOT EXISTS syllabus_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_id INTEGER NOT NULL REFERENCES syllabus_targets(id) ON DELETE CASCADE,
            subject_name TEXT NOT NULL,
            topic_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'not_started' CHECK(status IN ('not_started','in_progress','completed')),
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(target_id, subject_name, topic_name)
        );
        CREATE INDEX IF NOT EXISTS idx_attempt_test_score ON test_attempts(test_id, status, score DESC);
        CREATE INDEX IF NOT EXISTS idx_syllabus_student ON syllabus_targets(student_id);
        """)
        conn.execute("UPDATE students SET display_name=name WHERE display_name IS NULL OR display_name=''")
        # Add Hindi safely to existing installations without replacing user data.
        conn.execute("INSERT OR IGNORE INTO subjects(name,slug,description,icon,sort_order) VALUES(?,?,?,?,?)",
                     ("Hindi", "hindi", "Hindi grammar, vocabulary and comprehension", "languages", 8))


# Admin authentication: credentials are supplied through environment variables.
ADMIN_USERNAME = os.getenv("KOUPLAB_ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("KOUPLAB_ADMIN_PASSWORD", "")
ADMIN_SECRET_KEY = os.getenv("KOUPLAB_ADMIN_SECRET_KEY", "")
SESSION_COOKIE = "kouplab_admin_session"
SESSION_TTL = 8 * 60 * 60

def _session_token(username: str, issued: int) -> str:
    payload = f"{username}:{issued}"
    signature = hmac.new(ADMIN_SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{signature}"

def _valid_session(token: str | None) -> bool:
    if not token or not ADMIN_SECRET_KEY or not ADMIN_USERNAME:
        return False
    try:
        username, issued_text, signature = token.rsplit(":", 2)
        issued = int(issued_text)
        if username != ADMIN_USERNAME or time.time() - issued > SESSION_TTL or issued > time.time() + 60:
            return False
        expected = hmac.new(ADMIN_SECRET_KEY.encode(), f"{username}:{issued}".encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)
    except (ValueError, TypeError):
        return False

def require_admin(request: Request):
    if not _valid_session(request.cookies.get(SESSION_COOKIE)):
        raise HTTPException(status_code=401, detail="Admin login required")

@app.get("/syllabus-tracker", response_class=HTMLResponse)
def syllabus_tracker_page():
    return FileResponse(ROOT / "static" / "syllabus-tracker.html")

@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page():
    return FileResponse(ROOT / "static" / "admin-login.html")

@app.post("/api/admin/login")
def admin_login(payload: dict, response: Response):
    if not ADMIN_USERNAME or not ADMIN_PASSWORD or not ADMIN_SECRET_KEY:
        raise HTTPException(status_code=503, detail="Admin credentials are not configured. Follow the setup instructions in README.md.")
    username = str(payload.get("username", ""))
    password = str(payload.get("password", ""))
    if not (hmac.compare_digest(username, ADMIN_USERNAME) and hmac.compare_digest(password, ADMIN_PASSWORD)):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    response.set_cookie(SESSION_COOKIE, _session_token(ADMIN_USERNAME, int(time.time())), httponly=True, samesite="lax", secure=False, max_age=SESSION_TTL, path="/")
    return {"ok": True, "redirect": "/admin/dashboard"}

@app.get("/admin/dashboard")
def admin_dashboard(request: Request):
    if not _valid_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse("/admin/login", status_code=303)
    return FileResponse(ROOT / "static" / "admin-dashboard.html")

@app.post("/api/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True, "redirect": "/admin/login"}

@app.get("/api/admin/session")
def admin_session(request: Request):
    if not _valid_session(request.cookies.get(SESSION_COOKIE)):
        raise HTTPException(status_code=401, detail="Admin login required")
    return {"authenticated": True, "username": ADMIN_USERNAME}




# ---------------- Admin content management: subjects, chapters, topics ----------------
class NewsInput(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    category: str = Field(default="National", max_length=60)
    summary: str = Field(default="", max_length=3000)
    published_on: str = Field(default="", max_length=20)
    source_url: str = Field(default="", max_length=1000)
    is_published: bool = False

class SubjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=120)
    description: str = ""
    icon: str = "book-open"
    sort_order: int = 0

class ChapterInput(BaseModel):
    subject_id: int
    title: str = Field(min_length=1, max_length=180)
    sort_order: int = 0

class TopicInput(BaseModel):
    chapter_id: int
    title: str = Field(min_length=1, max_length=180)
    notes_url: str = ""
    youtube_url: str = ""
    sort_order: int = 0


@app.get("/api/admin/analytics", dependencies=[Depends(require_admin)])
def admin_analytics(days: int = 30):
    """Admin-only aggregate learning and platform analytics."""
    if days not in (7, 30, 90):
        raise HTTPException(status_code=400, detail="days must be 7, 30, or 90")
    with db() as conn:
        totals = conn.execute("""
            SELECT (SELECT COUNT(*) FROM students) AS total_students,
                   (SELECT COUNT(*) FROM students WHERE date(created_at) >= date('now', ?)) AS new_students,
                   (SELECT COUNT(*) FROM test_attempts WHERE status='completed' AND date(submitted_at) >= date('now', ?)) AS completed_tests,
                   (SELECT COUNT(DISTINCT student_id) FROM test_attempts WHERE status='completed' AND date(submitted_at) >= date('now', ?) AND student_id IS NOT NULL) AS active_test_takers,
                   (SELECT COUNT(DISTINCT student_id) FROM student_activity WHERE date(activity_date) >= date('now', ?)) AS active_learners
        """, (f"-{days-1} days", f"-{days-1} days", f"-{days-1} days", f"-{days-1} days")).fetchone()
        registrations = conn.execute("""
            SELECT date(created_at) AS day, COUNT(*) AS count
            FROM students WHERE date(created_at) >= date('now', ?)
            GROUP BY date(created_at) ORDER BY day
        """, (f"-{days-1} days",)).fetchall()
        subjects = conn.execute("""
            SELECT COALESCE(s.name,'Uncategorized') AS subject,
                   COUNT(a.id) AS attempts,
                   ROUND(AVG(a.percentage),1) AS average_percentage
            FROM test_attempts a JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.status='completed' AND date(a.submitted_at) >= date('now', ?)
            GROUP BY t.subject_id,s.name ORDER BY attempts DESC,subject
        """, (f"-{days-1} days",)).fetchall()
        popular_tests = conn.execute("""
            SELECT t.title, COUNT(a.id) AS attempts,
                   ROUND(AVG(a.percentage),1) AS average_percentage
            FROM test_attempts a JOIN tests t ON t.id=a.test_id
            WHERE a.status='completed' AND date(a.submitted_at) >= date('now', ?)
            GROUP BY t.id,t.title ORDER BY attempts DESC,t.title LIMIT 8
        """, (f"-{days-1} days",)).fetchall()
        activity = conn.execute("""
            SELECT activity_type, COALESCE(SUM(quantity),0) AS total
            FROM student_activity WHERE date(activity_date) >= date('now', ?)
            GROUP BY activity_type
        """, (f"-{days-1} days",)).fetchall()
        revision = conn.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN status='reviewed' THEN 1 ELSE 0 END) AS reviewed
            FROM student_revision_items
        """).fetchone()
    return {
        "period_days": days,
        "totals": dict(totals),
        "registrations": [dict(r) for r in registrations],
        "subjects": [dict(r) for r in subjects],
        "popular_tests": [dict(r) for r in popular_tests],
        "activity": [dict(r) for r in activity],
        "revision": {"total": int(revision["total"] or 0), "reviewed": int(revision["reviewed"] or 0)}
    }


@app.get("/api/admin/content", dependencies=[Depends(require_admin)])
def admin_content():
    with db() as conn:
        subjects = conn.execute("SELECT * FROM subjects ORDER BY sort_order,id").fetchall()
        chapters = conn.execute("""SELECT c.*, s.name AS subject_name FROM chapters c
            JOIN subjects s ON s.id=c.subject_id ORDER BY s.sort_order,c.sort_order,c.id""").fetchall()
        topics = conn.execute("""SELECT t.*, c.title AS chapter_title, s.name AS subject_name
            FROM topics t JOIN chapters c ON c.id=t.chapter_id
            JOIN subjects s ON s.id=c.subject_id
            ORDER BY s.sort_order,c.sort_order,t.sort_order,t.id""").fetchall()
        return {"subjects":[dict(x) for x in subjects],
                "chapters":[dict(x) for x in chapters],
                "topics":[dict(x) for x in topics]}

@app.post("/api/admin/subjects", dependencies=[Depends(require_admin)])
def create_subject(item: SubjectInput):
    slug = item.slug.strip().lower()
    if not slug or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-" for ch in slug):
        raise HTTPException(400, "Slug may contain lowercase letters, numbers and hyphens only")
    try:
        with db() as conn:
            cur = conn.execute("INSERT INTO subjects(name,slug,description,icon,sort_order) VALUES(?,?,?,?,?)",
                (item.name.strip(),slug,item.description.strip(),item.icon.strip() or "book-open",item.sort_order))
            return {"ok":True,"id":cur.lastrowid}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "A subject with this name or slug already exists")

@app.put("/api/admin/subjects/{subject_id}", dependencies=[Depends(require_admin)])
def update_subject(subject_id: int, item: SubjectInput):
    slug = item.slug.strip().lower()
    if not slug or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-" for ch in slug):
        raise HTTPException(400, "Slug may contain lowercase letters, numbers and hyphens only")
    with db() as conn:
        cur = conn.execute("""UPDATE subjects SET name=?,slug=?,description=?,icon=?,sort_order=? WHERE id=?""",
            (item.name.strip(),slug,item.description.strip(),item.icon.strip() or "book-open",item.sort_order,subject_id))
        if not cur.rowcount: raise HTTPException(404,"Subject not found")
    return {"ok":True}

@app.delete("/api/admin/subjects/{subject_id}", dependencies=[Depends(require_admin)])
def delete_subject(subject_id: int):
    with db() as conn:
        exists=conn.execute("SELECT id FROM subjects WHERE id=?",(subject_id,)).fetchone()
        if not exists: raise HTTPException(404,"Subject not found")
        conn.execute("DELETE FROM topics WHERE chapter_id IN (SELECT id FROM chapters WHERE subject_id=?)",(subject_id,))
        conn.execute("DELETE FROM chapters WHERE subject_id=?",(subject_id,))
        conn.execute("DELETE FROM subjects WHERE id=?",(subject_id,))
    return {"ok":True}

@app.post("/api/admin/chapters", dependencies=[Depends(require_admin)])
def create_chapter(item: ChapterInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM subjects WHERE id=?",(item.subject_id,)).fetchone():
            raise HTTPException(404,"Subject not found")
        cur=conn.execute("INSERT INTO chapters(subject_id,title,sort_order) VALUES(?,?,?)",
            (item.subject_id,item.title.strip(),item.sort_order))
        return {"ok":True,"id":cur.lastrowid}

@app.put("/api/admin/chapters/{chapter_id}", dependencies=[Depends(require_admin)])
def update_chapter(chapter_id: int, item: ChapterInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM subjects WHERE id=?",(item.subject_id,)).fetchone():
            raise HTTPException(404,"Subject not found")
        cur=conn.execute("UPDATE chapters SET subject_id=?,title=?,sort_order=? WHERE id=?",
            (item.subject_id,item.title.strip(),item.sort_order,chapter_id))
        if not cur.rowcount: raise HTTPException(404,"Chapter not found")
    return {"ok":True}

@app.delete("/api/admin/chapters/{chapter_id}", dependencies=[Depends(require_admin)])
def delete_chapter(chapter_id: int):
    with db() as conn:
        exists=conn.execute("SELECT id FROM chapters WHERE id=?",(chapter_id,)).fetchone()
        if not exists: raise HTTPException(404,"Chapter not found")
        conn.execute("DELETE FROM topics WHERE chapter_id=?",(chapter_id,))
        conn.execute("DELETE FROM chapters WHERE id=?",(chapter_id,))
    return {"ok":True}

@app.post("/api/admin/topics", dependencies=[Depends(require_admin)])
def create_topic(item: TopicInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM chapters WHERE id=?",(item.chapter_id,)).fetchone():
            raise HTTPException(404,"Chapter not found")
        cur=conn.execute("""INSERT INTO topics(chapter_id,title,notes_url,youtube_url,sort_order)
            VALUES(?,?,?,?,?)""",(item.chapter_id,item.title.strip(),item.notes_url.strip(),
            item.youtube_url.strip(),item.sort_order))
        return {"ok":True,"id":cur.lastrowid}

@app.put("/api/admin/topics/{topic_id}", dependencies=[Depends(require_admin)])
def update_topic(topic_id: int, item: TopicInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM chapters WHERE id=?",(item.chapter_id,)).fetchone():
            raise HTTPException(404,"Chapter not found")
        cur=conn.execute("""UPDATE topics SET chapter_id=?,title=?,notes_url=?,youtube_url=?,sort_order=? WHERE id=?""",
            (item.chapter_id,item.title.strip(),item.notes_url.strip(),item.youtube_url.strip(),item.sort_order,topic_id))
        if not cur.rowcount: raise HTTPException(404,"Topic not found")
    return {"ok":True}

@app.delete("/api/admin/topics/{topic_id}", dependencies=[Depends(require_admin)])
def delete_topic(topic_id: int):
    with db() as conn:
        cur=conn.execute("DELETE FROM topics WHERE id=?",(topic_id,))
        if not cur.rowcount: raise HTTPException(404,"Topic not found")
    return {"ok":True}


# ---------------- Topic-wise study material (Phase 2.2) ----------------
class NoteInput(BaseModel):
    topic_id: int
    title: str = Field(min_length=1, max_length=180)
    content: str = Field(default="", max_length=100000)
    youtube_url: str = Field(default="", max_length=500)
    is_published: bool = False

@app.get("/api/admin/notes", dependencies=[Depends(require_admin)])
def admin_list_notes():
    with db() as conn:
        rows = conn.execute("""SELECT n.*, t.title AS topic_title, c.title AS chapter_title, s.name AS subject_name
            FROM topic_notes n JOIN topics t ON t.id=n.topic_id
            JOIN chapters c ON c.id=t.chapter_id JOIN subjects s ON s.id=c.subject_id
            ORDER BY n.updated_at DESC,n.id DESC""").fetchall()
        return [dict(r) for r in rows]

@app.post("/api/admin/notes", dependencies=[Depends(require_admin)])
def create_note(item: NoteInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM topics WHERE id=?", (item.topic_id,)).fetchone():
            raise HTTPException(404, "Topic not found")
        cur = conn.execute("""INSERT INTO topic_notes(topic_id,title,content,youtube_url,is_published)
            VALUES(?,?,?,?,?)""", (item.topic_id,item.title.strip(),item.content,item.youtube_url.strip(),int(item.is_published)))
        return {"ok": True, "id": cur.lastrowid}

@app.put("/api/admin/notes/{note_id}", dependencies=[Depends(require_admin)])
def update_note(note_id: int, item: NoteInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM topics WHERE id=?", (item.topic_id,)).fetchone():
            raise HTTPException(404, "Topic not found")
        cur = conn.execute("""UPDATE topic_notes SET topic_id=?,title=?,content=?,youtube_url=?,is_published=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (item.topic_id,item.title.strip(),item.content,item.youtube_url.strip(),int(item.is_published),note_id))
        if not cur.rowcount: raise HTTPException(404, "Note not found")
    return {"ok": True}

@app.post("/api/admin/notes/{note_id}/pdf", dependencies=[Depends(require_admin)])
async def upload_note_pdf(note_id: int, request: Request):
    content_type = request.headers.get("content-type", "").split(";")[0].lower()
    if content_type != "application/pdf": raise HTTPException(415, "Please upload a PDF file")
    data = await request.body()
    if not data: raise HTTPException(400, "The uploaded PDF is empty")
    if not data.startswith(b"%PDF-"): raise HTTPException(400, "The uploaded file is not a valid PDF")
    with db() as conn:
        row = conn.execute("SELECT id,pdf_filename FROM topic_notes WHERE id=?", (note_id,)).fetchone()
        if not row: raise HTTPException(404, "Note not found")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        filename = secrets.token_hex(16) + ".pdf"
        (UPLOAD_DIR / filename).write_bytes(data)
        old = row["pdf_filename"]
        conn.execute("UPDATE topic_notes SET pdf_filename=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (filename,note_id))
        if old:
            try: (UPLOAD_DIR / old).unlink(missing_ok=True)
            except OSError: pass
    return {"ok": True, "pdf_url": f"/materials/{note_id}/pdf"}

@app.delete("/api/admin/notes/{note_id}", dependencies=[Depends(require_admin)])
def delete_note(note_id: int):
    with db() as conn:
        row = conn.execute("SELECT pdf_filename FROM topic_notes WHERE id=?", (note_id,)).fetchone()
        if not row: raise HTTPException(404, "Note not found")
        conn.execute("DELETE FROM topic_notes WHERE id=?", (note_id,))
    if row["pdf_filename"]:
        try: (UPLOAD_DIR / row["pdf_filename"]).unlink(missing_ok=True)
        except OSError: pass
    return {"ok": True}

@app.get("/materials/{note_id}/pdf")
def public_note_pdf(note_id: int, download: bool = False):
    with db() as conn:
        row = conn.execute("SELECT pdf_filename,title,is_published FROM topic_notes WHERE id=?", (note_id,)).fetchone()
    if not row or not row["is_published"] or not row["pdf_filename"]:
        raise HTTPException(404, "Published PDF not found")
    path = UPLOAD_DIR / row["pdf_filename"]
    if not path.is_file(): raise HTTPException(404, "PDF file not found")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{row['title'][:80]}.pdf",
        content_disposition_type="attachment" if download else "inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


# ---------------- Test Management System (Phase 2.4) ----------------
class TestInput(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=2000)
    subject_id: int | None = None
    chapter_id: int | None = None
    topic_id: int | None = None
    duration_minutes: int = Field(default=10, ge=1, le=300)
    marks_per_question: float = Field(default=1, gt=0, le=100)
    negative_marks: float = Field(default=0, ge=0, le=100)
    exam_name: str = Field(default="", max_length=120)
    exam_year: int | None = Field(default=None, ge=1990, le=2100)
    is_pyq: bool = False
    is_published: bool = False

class QuestionInput(BaseModel):
    question_text: str = Field(min_length=1, max_length=5000)
    option_a: str = Field(min_length=1, max_length=1000)
    option_b: str = Field(min_length=1, max_length=1000)
    option_c: str = Field(min_length=1, max_length=1000)
    option_d: str = Field(min_length=1, max_length=1000)
    correct_option: str
    explanation: str = Field(default="", max_length=5000)
    sort_order: int = 0

class CSVQuestionImport(BaseModel):
    csv_text: str = Field(min_length=1, max_length=2_000_000)

class BankQuestionInput(BaseModel):
    subject_id: int | None = None
    chapter_id: int | None = None
    topic_id: int | None = None
    question_text: str = Field(min_length=1, max_length=5000)
    option_a: str = Field(min_length=1, max_length=1000)
    option_b: str = Field(min_length=1, max_length=1000)
    option_c: str = Field(min_length=1, max_length=1000)
    option_d: str = Field(min_length=1, max_length=1000)
    correct_option: str
    explanation: str = Field(default="", max_length=5000)
    difficulty: str = "Medium"
    exam_name: str = Field(default="", max_length=120)
    exam_year: int | None = Field(default=None, ge=1990, le=2100)
    is_pyq: bool = False

class BankAttachInput(BaseModel):
    question_ids: list[int] = Field(min_length=1, max_length=500)

@app.get("/api/admin/question-bank", dependencies=[Depends(require_admin)])
def list_bank_questions(subject_id: int | None = None, chapter_id: int | None = None,
                        topic_id: int | None = None, difficulty: str | None = None,
                        pyq_only: bool = False, q: str = ""):
    sql = """SELECT qb.*,s.name AS subject_name,c.title AS chapter_title,tp.title AS topic_title
             FROM question_bank qb LEFT JOIN subjects s ON s.id=qb.subject_id
             LEFT JOIN chapters c ON c.id=qb.chapter_id LEFT JOIN topics tp ON tp.id=qb.topic_id WHERE 1=1"""
    args = []
    for col, val in (("qb.subject_id", subject_id), ("qb.chapter_id", chapter_id), ("qb.topic_id", topic_id)):
        if val is not None: sql += f" AND {col}=?"; args.append(val)
    if difficulty: sql += " AND qb.difficulty=?"; args.append(difficulty)
    if pyq_only: sql += " AND qb.is_pyq=1"
    if q.strip(): sql += " AND (qb.question_text LIKE ? OR qb.exam_name LIKE ?)"; args.extend([f"%{q.strip()}%", f"%{q.strip()}%"])
    sql += " ORDER BY qb.updated_at DESC,qb.id DESC LIMIT 1000"
    with db() as conn: return [dict(r) for r in conn.execute(sql, args).fetchall()]

@app.post("/api/admin/question-bank", dependencies=[Depends(require_admin)])
def create_bank_question(item: BankQuestionInput):
    if item.correct_option.upper() not in ("A","B","C","D"): raise HTTPException(400,"Correct answer must be A, B, C or D")
    if item.difficulty not in ("Easy","Medium","Hard"): raise HTTPException(400,"Difficulty must be Easy, Medium or Hard")
    with db() as conn:
        for table, value in (("subjects",item.subject_id),("chapters",item.chapter_id),("topics",item.topic_id)):
            if value and not conn.execute(f"SELECT id FROM {table} WHERE id=?",(value,)).fetchone(): raise HTTPException(400,f"Invalid {table[:-1]} selection")
        cur=conn.execute("""INSERT INTO question_bank(subject_id,chapter_id,topic_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,difficulty,exam_name,exam_year,is_pyq)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(item.subject_id,item.chapter_id,item.topic_id,item.question_text,item.option_a,item.option_b,item.option_c,item.option_d,item.correct_option.upper(),item.explanation,item.difficulty,item.exam_name,item.exam_year,int(item.is_pyq)))
        return {"ok":True,"id":cur.lastrowid}

@app.put("/api/admin/question-bank/{question_id}", dependencies=[Depends(require_admin)])
def update_bank_question(question_id: int, item: BankQuestionInput):
    if item.correct_option.upper() not in ("A","B","C","D") or item.difficulty not in ("Easy","Medium","Hard"): raise HTTPException(400,"Check correct answer and difficulty")
    with db() as conn:
        if not conn.execute("SELECT id FROM question_bank WHERE id=?",(question_id,)).fetchone(): raise HTTPException(404,"Question not found")
        conn.execute("""UPDATE question_bank SET subject_id=?,chapter_id=?,topic_id=?,question_text=?,option_a=?,option_b=?,option_c=?,option_d=?,correct_option=?,explanation=?,difficulty=?,exam_name=?,exam_year=?,is_pyq=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",(item.subject_id,item.chapter_id,item.topic_id,item.question_text,item.option_a,item.option_b,item.option_c,item.option_d,item.correct_option.upper(),item.explanation,item.difficulty,item.exam_name,item.exam_year,int(item.is_pyq),question_id))
        return {"ok":True}

@app.delete("/api/admin/question-bank/{question_id}", dependencies=[Depends(require_admin)])
def delete_bank_question(question_id: int):
    with db() as conn:
        cur=conn.execute("DELETE FROM question_bank WHERE id=?",(question_id,))
        if not cur.rowcount: raise HTTPException(404,"Question not found")
        return {"ok":True}

@app.post("/api/admin/question-bank/import-csv", dependencies=[Depends(require_admin)])
def import_bank_csv(item: CSVQuestionImport):
    required={"question_text","option_a","option_b","option_c","option_d","correct_option"}
    try:
        reader=csv.DictReader(io.StringIO(item.csv_text.lstrip("\ufeff")))
        headers={str(h or "").strip().lower() for h in (reader.fieldnames or [])}
        missing=sorted(required-headers)
        if missing: raise HTTPException(400,"CSV is missing required columns: "+", ".join(missing))
        rows=[]
        for line_no,raw in enumerate(reader,start=2):
            r={str(k or "").strip().lower():str(v or "").strip() for k,v in raw.items() if k is not None}
            if not any(r.values()): continue
            for col in required:
                if not r.get(col): raise HTTPException(400,f"Row {line_no}: {col} is required")
            answer=r["correct_option"].upper()
            if answer not in ("A","B","C","D"): raise HTTPException(400,f"Row {line_no}: correct_option must be A, B, C or D")
            difficulty=(r.get("difficulty") or "Medium").title()
            if difficulty not in ("Easy","Medium","Hard"): raise HTTPException(400,f"Row {line_no}: difficulty must be Easy, Medium or Hard")
            year=None
            if r.get("exam_year"):
                try: year=int(r["exam_year"])
                except ValueError: raise HTTPException(400,f"Row {line_no}: exam_year must be a whole number")
                if year<1990 or year>2100: raise HTTPException(400,f"Row {line_no}: exam_year must be between 1990 and 2100")
            if len(rows)>=500: raise HTTPException(400,"A single CSV import is limited to 500 questions")
            rows.append((r["question_text"],r["option_a"],r["option_b"],r["option_c"],r["option_d"],answer,r.get("explanation",""),difficulty,r.get("exam_name",""),year,int(r.get("is_pyq","false").lower() in ("1","true","yes","y")),r.get("subject_slug",""),r.get("chapter_title",""),r.get("topic_title","")))
    except csv.Error as exc: raise HTTPException(400,f"Unable to read CSV: {exc}")
    if not rows: raise HTTPException(400,"CSV contains no question rows")
    with db() as conn:
        for r in rows:
            subject_id=chapter_id=topic_id=None
            if r[11]:
                subject=conn.execute("SELECT id FROM subjects WHERE slug=?",(r[11],)).fetchone()
                if not subject: raise HTTPException(400,f"Unknown subject_slug: {r[11]}")
                subject_id=subject[0]
            if r[12]:
                if not subject_id: raise HTTPException(400,"chapter_title requires subject_slug")
                chapter=conn.execute("SELECT id FROM chapters WHERE subject_id=? AND title=?",(subject_id,r[12])).fetchone()
                if not chapter: raise HTTPException(400,f"Chapter not found under subject: {r[12]}")
                chapter_id=chapter[0]
            if r[13]:
                if not chapter_id: raise HTTPException(400,"topic_title requires subject_slug and chapter_title")
                topic=conn.execute("SELECT id FROM topics WHERE chapter_id=? AND title=?",(chapter_id,r[13])).fetchone()
                if not topic: raise HTTPException(400,f"Topic not found under chapter: {r[13]}")
                topic_id=topic[0]
            conn.execute("INSERT INTO question_bank(subject_id,chapter_id,topic_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,difficulty,exam_name,exam_year,is_pyq) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(subject_id,chapter_id,topic_id,*r[:11]))
    return {"ok":True,"imported":len(rows)}

@app.post("/api/admin/tests/{test_id}/questions/from-bank", dependencies=[Depends(require_admin)])
def attach_bank_questions(test_id: int, item: BankAttachInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM tests WHERE id=?",(test_id,)).fetchone(): raise HTTPException(404,"Test not found")
        rows=conn.execute("SELECT * FROM question_bank WHERE id IN ("+','.join('?' for _ in item.question_ids)+") ORDER BY id",item.question_ids).fetchall()
        if len(rows)!=len(set(item.question_ids)): raise HTTPException(400,"One or more question-bank IDs were not found")
        start=conn.execute("SELECT COALESCE(MAX(sort_order),0) FROM test_questions WHERE test_id=?",(test_id,)).fetchone()[0]
        conn.executemany("INSERT INTO test_questions(test_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,sort_order) VALUES(?,?,?,?,?,?,?,?,?)",
            [(test_id,r['question_text'],r['option_a'],r['option_b'],r['option_c'],r['option_d'],r['correct_option'],r['explanation'],start+i) for i,r in enumerate(rows,1)])
        conn.execute("UPDATE tests SET updated_at=CURRENT_TIMESTAMP WHERE id=?",(test_id,))
        return {"ok":True,"added":len(rows)}

class TestSubmission(BaseModel):
    attempt_token: str = Field(min_length=32, max_length=128)
    answers: dict[int, str]

@app.get("/api/admin/tests", dependencies=[Depends(require_admin)])
def admin_tests():
    with db() as conn:
        rows = conn.execute("""SELECT t.*, s.name AS subject_name, c.title AS chapter_title,
            tp.title AS topic_title, (SELECT COUNT(*) FROM test_questions q WHERE q.test_id=t.id) AS question_count
            FROM tests t LEFT JOIN subjects s ON s.id=t.subject_id
            LEFT JOIN chapters c ON c.id=t.chapter_id LEFT JOIN topics tp ON tp.id=t.topic_id
            ORDER BY t.updated_at DESC,t.id DESC""").fetchall()
        return [dict(r) for r in rows]

@app.post("/api/admin/tests", dependencies=[Depends(require_admin)])
def create_test(item: TestInput):
    with db() as conn:
        validate_test_scope(conn, item)
        cur = conn.execute("""INSERT INTO tests(title,description,subject_id,chapter_id,topic_id,duration_minutes,marks_per_question,negative_marks,exam_name,exam_year,is_pyq,is_published)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (item.title.strip(),item.description.strip(),item.subject_id,item.chapter_id,item.topic_id,
            item.duration_minutes,item.marks_per_question,item.negative_marks,item.exam_name.strip(),item.exam_year,int(item.is_pyq),int(item.is_published)))
        return {"ok": True, "id": cur.lastrowid}

def validate_test_scope(conn, item):
    if item.subject_id and not conn.execute("SELECT id FROM subjects WHERE id=?", (item.subject_id,)).fetchone():
        raise HTTPException(404, "Subject not found")
    if item.chapter_id and not conn.execute("SELECT id FROM chapters WHERE id=? AND (? IS NULL OR subject_id=?)", (item.chapter_id,item.subject_id,item.subject_id)).fetchone():
        raise HTTPException(400, "Chapter does not belong to the selected subject")
    if item.topic_id and not conn.execute("""SELECT t.id FROM topics t JOIN chapters c ON c.id=t.chapter_id
        WHERE t.id=? AND (? IS NULL OR c.subject_id=?) AND (? IS NULL OR c.id=?)""",
        (item.topic_id,item.subject_id,item.subject_id,item.chapter_id,item.chapter_id)).fetchone():
        raise HTTPException(400, "Topic does not belong to the selected subject/chapter")

@app.put("/api/admin/tests/{test_id}", dependencies=[Depends(require_admin)])
def update_test(test_id: int, item: TestInput):
    with db() as conn:
        if not conn.execute("SELECT id FROM tests WHERE id=?", (test_id,)).fetchone(): raise HTTPException(404, "Test not found")
        validate_test_scope(conn, item)
        conn.execute("""UPDATE tests SET title=?,description=?,subject_id=?,chapter_id=?,topic_id=?,duration_minutes=?,marks_per_question=?,negative_marks=?,exam_name=?,exam_year=?,is_pyq=?,is_published=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (item.title.strip(),item.description.strip(),item.subject_id,item.chapter_id,item.topic_id,item.duration_minutes,item.marks_per_question,item.negative_marks,item.exam_name.strip(),item.exam_year,int(item.is_pyq),int(item.is_published),test_id))
    return {"ok": True}

@app.delete("/api/admin/tests/{test_id}", dependencies=[Depends(require_admin)])
def delete_test(test_id: int):
    with db() as conn:
        cur = conn.execute("DELETE FROM tests WHERE id=?", (test_id,))
        if not cur.rowcount: raise HTTPException(404, "Test not found")
    return {"ok": True}

@app.get("/api/admin/tests/{test_id}/questions", dependencies=[Depends(require_admin)])
def admin_test_questions(test_id: int):
    with db() as conn:
        if not conn.execute("SELECT id FROM tests WHERE id=?", (test_id,)).fetchone(): raise HTTPException(404, "Test not found")
        return [dict(r) for r in conn.execute("SELECT * FROM test_questions WHERE test_id=? ORDER BY sort_order,id", (test_id,)).fetchall()]

@app.post("/api/admin/tests/{test_id}/questions", dependencies=[Depends(require_admin)])
def create_test_question(test_id: int, item: QuestionInput):
    answer = item.correct_option.upper()
    if answer not in ("A","B","C","D"): raise HTTPException(400, "Correct option must be A, B, C or D")
    with db() as conn:
        if not conn.execute("SELECT id FROM tests WHERE id=?", (test_id,)).fetchone(): raise HTTPException(404, "Test not found")
        cur = conn.execute("""INSERT INTO test_questions(test_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,sort_order) VALUES(?,?,?,?,?,?,?,?,?)""",
            (test_id,item.question_text.strip(),item.option_a.strip(),item.option_b.strip(),item.option_c.strip(),item.option_d.strip(),answer,item.explanation.strip(),item.sort_order))
        conn.execute("UPDATE tests SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (test_id,))
        return {"ok": True, "id": cur.lastrowid}

@app.post("/api/admin/tests/{test_id}/questions/import-csv", dependencies=[Depends(require_admin)])
def import_test_questions_csv(test_id: int, item: CSVQuestionImport):
    required = {"question_text", "option_a", "option_b", "option_c", "option_d", "correct_option"}
    try:
        reader = csv.DictReader(io.StringIO(item.csv_text.lstrip("\ufeff")))
        headers = {str(h or "").strip().lower() for h in (reader.fieldnames or [])}
        missing = sorted(required - headers)
        if missing:
            raise HTTPException(400, "CSV is missing required columns: " + ", ".join(missing))
        rows = []
        for line_no, raw in enumerate(reader, start=2):
            row = {str(k or "").strip().lower(): str(v or "").strip() for k, v in raw.items() if k is not None}
            if not any(row.values()):
                continue
            for col in required:
                if not row.get(col):
                    raise HTTPException(400, f"Row {line_no}: {col} is required")
                max_len = 5000 if col == "question_text" else 1000
                if len(row[col]) > max_len:
                    raise HTTPException(400, f"Row {line_no}: {col} exceeds {max_len} characters")
            answer = row["correct_option"].upper()
            if answer not in ("A", "B", "C", "D"):
                raise HTTPException(400, f"Row {line_no}: correct_option must be A, B, C or D")
            explanation = row.get("explanation", "")
            if len(explanation) > 5000:
                raise HTTPException(400, f"Row {line_no}: explanation exceeds 5000 characters")
            try:
                order = int(row.get("sort_order") or (len(rows) + 1))
            except ValueError:
                raise HTTPException(400, f"Row {line_no}: sort_order must be a whole number")
            rows.append((row["question_text"], row["option_a"], row["option_b"], row["option_c"], row["option_d"], answer, explanation, order))
            if len(rows) > 500:
                raise HTTPException(400, "A single CSV import is limited to 500 questions")
    except csv.Error as exc:
        raise HTTPException(400, f"Unable to read CSV: {exc}")
    if not rows:
        raise HTTPException(400, "CSV contains no question rows")
    with db() as conn:
        if not conn.execute("SELECT id FROM tests WHERE id=?", (test_id,)).fetchone():
            raise HTTPException(404, "Test not found")
        conn.executemany("""INSERT INTO test_questions(test_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,sort_order)
            VALUES(?,?,?,?,?,?,?,?,?)""", [(test_id, *r) for r in rows])
        conn.execute("UPDATE tests SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (test_id,))
    return {"ok": True, "imported": len(rows)}

@app.put("/api/admin/questions/{question_id}", dependencies=[Depends(require_admin)])
def update_test_question(question_id: int, item: QuestionInput):
    answer = item.correct_option.upper()
    if answer not in ("A","B","C","D"): raise HTTPException(400, "Correct option must be A, B, C or D")
    with db() as conn:
        cur = conn.execute("""UPDATE test_questions SET question_text=?,option_a=?,option_b=?,option_c=?,option_d=?,correct_option=?,explanation=?,sort_order=? WHERE id=?""",
            (item.question_text.strip(),item.option_a.strip(),item.option_b.strip(),item.option_c.strip(),item.option_d.strip(),answer,item.explanation.strip(),item.sort_order,question_id))
        if not cur.rowcount: raise HTTPException(404, "Question not found")
    return {"ok": True}

@app.delete("/api/admin/questions/{question_id}", dependencies=[Depends(require_admin)])
def delete_test_question(question_id: int):
    with db() as conn:
        cur = conn.execute("DELETE FROM test_questions WHERE id=?", (question_id,))
        if not cur.rowcount: raise HTTPException(404, "Question not found")
    return {"ok": True}

# ---------------- Student accounts and learning experience (Phase 3.4) ----------------
STUDENT_COOKIE = "kouplab_student_session"
STUDENT_TTL = 30 * 24 * 60 * 60

class StudentRegister(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class StudentLogin(BaseModel):
    email: str
    password: str

class BookmarkInput(BaseModel):
    test_id: int
    question_id: int

class ProgressInput(BaseModel):
    topic_id: int


def _hash_student_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000)
    return salt.hex() + ":" + digest.hex()


def _check_student_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split(":", 1)
        expected = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 310000).hex()
        return hmac.compare_digest(expected, digest_hex)
    except (ValueError, TypeError):
        return False


def _student_token(student_id: int, issued: int) -> str:
    payload = f"{student_id}:{issued}"
    signature = hmac.new(ADMIN_SECRET_KEY.encode(), ("student:" + payload).encode(), hashlib.sha256).hexdigest()
    return payload + ":" + signature


def _student_id(request: Request) -> int | None:
    token = request.cookies.get(STUDENT_COOKIE, "")
    if not token or not ADMIN_SECRET_KEY:
        return None
    try:
        sid_text, issued_text, signature = token.rsplit(":", 2)
        sid, issued = int(sid_text), int(issued_text)
        if issued > time.time() + 60 or time.time() - issued > STUDENT_TTL:
            return None
        expected = hmac.new(ADMIN_SECRET_KEY.encode(), ("student:" + f"{sid}:{issued}").encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        return sid
    except (ValueError, TypeError):
        return None


def require_student(request: Request) -> int:
    sid = _student_id(request)
    if sid is None:
        raise HTTPException(401, "Please log in to your student account")
    return sid


@app.post("/api/student/register")
def student_register(item: StudentRegister, response: Response):
    email = item.email.strip().lower()
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise HTTPException(400, "Enter a valid email address")
    if not ADMIN_SECRET_KEY:
        raise HTTPException(503, "Student login is not configured. Set KOUPLAB_ADMIN_SECRET_KEY and restart the server.")
    with db() as conn:
        if conn.execute("SELECT id FROM students WHERE email=?", (email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists")
        cur = conn.execute("INSERT INTO students(name,email,password_hash) VALUES(?,?,?)", (item.name.strip(), email, _hash_student_password(item.password)))
        sid = cur.lastrowid
    response.set_cookie(STUDENT_COOKIE, _student_token(sid, int(time.time())), httponly=True, samesite="lax", secure=False, max_age=STUDENT_TTL, path="/")
    return {"ok": True, "redirect": "/student/dashboard"}


@app.post("/api/student/login")
def student_login(item: StudentLogin, response: Response):
    if not ADMIN_SECRET_KEY:
        raise HTTPException(503, "Student login is not configured")
    with db() as conn:
        row = conn.execute("SELECT id,password_hash FROM students WHERE email=?", (item.email.strip().lower(),)).fetchone()
    if not row or not _check_student_password(item.password, row["password_hash"]):
        raise HTTPException(401, "Email or password is incorrect")
    response.set_cookie(STUDENT_COOKIE, _student_token(row["id"], int(time.time())), httponly=True, samesite="lax", secure=False, max_age=STUDENT_TTL, path="/")
    return {"ok": True, "redirect": "/student/dashboard"}


@app.post("/api/student/logout")
def student_logout(response: Response):
    response.delete_cookie(STUDENT_COOKIE, path="/")
    return {"ok": True, "redirect": "/student"}


@app.get("/api/student/me")
def student_me(request: Request):
    sid = _student_id(request)
    if sid is None:
        raise HTTPException(401, "Student login required")
    with db() as conn:
        row = conn.execute("SELECT id,name,email,created_at FROM students WHERE id=?", (sid,)).fetchone()
        if not row:
            raise HTTPException(401, "Student account not found")
        return dict(row)


@app.get("/api/student/dashboard")
def student_dashboard(request: Request):
    sid = require_student(request)
    with db() as conn:
        student = conn.execute("SELECT id,name,email FROM students WHERE id=?", (sid,)).fetchone()
        attempts = conn.execute("""SELECT a.id,a.score,a.total_marks,a.correct_count,a.incorrect_count,a.unattempted_count,a.percentage,a.submitted_at,t.title,t.exam_name,t.exam_year
            FROM test_attempts a JOIN tests t ON t.id=a.test_id WHERE a.student_id=? AND a.status='completed' ORDER BY a.id DESC LIMIT 20""", (sid,)).fetchall()
        stats = conn.execute("""SELECT COUNT(*) AS attempts, COALESCE(AVG(percentage),0) AS avg_percentage,
            COALESCE(MAX(percentage),0) AS best_percentage FROM test_attempts WHERE student_id=? AND status='completed'""", (sid,)).fetchone()
        progress = conn.execute("""SELECT p.updated_at,tp.title AS topic_title,c.title AS chapter_title,s.name AS subject_name
            FROM student_progress p LEFT JOIN topics tp ON tp.id=p.topic_id LEFT JOIN chapters c ON c.id=tp.chapter_id
            LEFT JOIN subjects s ON s.id=c.subject_id WHERE p.student_id=?""", (sid,)).fetchone()
        bookmarks = conn.execute("SELECT COUNT(*) FROM student_bookmarks WHERE student_id=?", (sid,)).fetchone()[0]
        return {"student": dict(student), "stats": dict(stats), "attempts": [dict(x) for x in attempts], "progress": dict(progress) if progress else None, "bookmarks": bookmarks}




@app.get("/api/student/analytics")
def student_analytics(request: Request):
    """Return performance analytics for the authenticated student."""
    sid = require_student(request)
    with db() as conn:
        overall = conn.execute("""
            SELECT COUNT(*) AS total_tests,
                   COALESCE(AVG(percentage), 0) AS average_percentage,
                   COALESCE(MAX(percentage), 0) AS best_percentage,
                   COALESCE(SUM(correct_count), 0) AS correct_answers
            FROM test_attempts
            WHERE student_id=? AND status='completed'
        """, (sid,)).fetchone()

        subjects = conn.execute("""
            SELECT COALESCE(s.name, 'Uncategorized') AS subject,
                   COUNT(a.id) AS tests,
                   COALESCE(AVG(a.percentage), 0) AS average_percentage
            FROM test_attempts a
            JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            GROUP BY t.subject_id, s.name
            ORDER BY average_percentage ASC, subject ASC
        """, (sid,)).fetchall()

        topics = conn.execute("""
            SELECT tp.title AS topic,
                   COALESCE(s.name, 'Uncategorized') AS subject,
                   COUNT(a.id) AS tests,
                   COALESCE(AVG(a.percentage), 0) AS average_percentage
            FROM test_attempts a
            JOIN tests t ON t.id=a.test_id
            JOIN topics tp ON tp.id=t.topic_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            GROUP BY tp.id, tp.title, s.name
            ORDER BY average_percentage ASC, tests DESC
            LIMIT 10
        """, (sid,)).fetchall()

        recent = conn.execute("""
            SELECT a.id, a.percentage, a.submitted_at, t.title,
                   COALESCE(s.name, 'Uncategorized') AS subject
            FROM test_attempts a
            JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            ORDER BY a.id DESC
            LIMIT 10
        """, (sid,)).fetchall()

        return {
            "overall": dict(overall),
            "subjects": [dict(row) for row in subjects],
            "topics": [dict(row) for row in topics],
            "recent": [dict(row) for row in recent]
        }

@app.get("/api/student/performance-insights")
def student_performance_insights(request: Request):
    """Summarise completed-test performance; this is a study signal, not an exam prediction."""
    sid = require_student(request)
    with db() as conn:
        subjects = conn.execute("""
            SELECT COALESCE(s.name, 'Uncategorized') AS subject, COUNT(a.id) AS tests,
                   ROUND(COALESCE(AVG(a.percentage),0),2) AS average_percentage,
                   ROUND(COALESCE(MAX(a.percentage),0),2) AS best_percentage
            FROM test_attempts a JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            GROUP BY t.subject_id, s.name ORDER BY average_percentage DESC, subject
        """, (sid,)).fetchall()
        topics = conn.execute("""
            SELECT tp.title AS topic, COALESCE(s.name,'Uncategorized') AS subject,
                   COUNT(a.id) AS tests, ROUND(AVG(a.percentage),2) AS average_percentage
            FROM test_attempts a JOIN tests t ON t.id=a.test_id
            JOIN topics tp ON tp.id=t.topic_id LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            GROUP BY tp.id,tp.title,s.name ORDER BY average_percentage ASC, tests DESC LIMIT 8
        """, (sid,)).fetchall()
        overall = conn.execute("""SELECT COUNT(*) AS completed_tests,
            ROUND(COALESCE(AVG(percentage),0),2) AS average_percentage,
            COALESCE(SUM(correct_count),0) AS correct_answers
            FROM test_attempts WHERE student_id=? AND status='completed'""", (sid,)).fetchone()
    subject_rows=[dict(r) for r in subjects]
    topic_rows=[dict(r) for r in topics]
    avg=float(overall['average_percentage'] or 0)
    if not overall['completed_tests']:
        level='Not enough data'; message='Complete a test while logged in to start your performance analysis.'
    elif avg >= 80:
        level='Strong progress'; message='Keep your momentum and review mistakes after every test.'
    elif avg >= 60:
        level='Building progress'; message='Practise your lower-scoring topics and review explanations.'
    else:
        level='Needs focused practice'; message='Work through topic-wise practice and revisit incorrect questions.'
    return {"summary":dict(overall),"readiness_indicator":round(avg),"level":level,"message":message,
            "strengths":[r for r in subject_rows if r['average_percentage']>=70],
            "focus_areas":[r for r in subject_rows if r['average_percentage']<60],
            "topics_to_revisit":topic_rows,
            "basis":"Based on averages from completed tests taken while logged in. This is a progress indicator, not a prediction of exam success."}


@app.get("/api/student/achievements")
def student_achievements(request: Request):
    """Return earned learning milestones and persist each award once."""
    sid = require_student(request)
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS student_achievements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                achievement_key TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                icon TEXT NOT NULL,
                earned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_id, achievement_key)
            )
        """)
        stats = conn.execute("""
            SELECT COUNT(*) AS tests,
                   COALESCE(MAX(percentage),0) AS best_score,
                   COALESCE(SUM(correct_count),0) AS correct_answers
            FROM test_attempts
            WHERE student_id=? AND status='completed'
        """, (sid,)).fetchone()
        activity = conn.execute("""
            SELECT COUNT(DISTINCT activity_date) AS active_days,
                   COALESCE(SUM(CASE WHEN activity_type='study_minutes' THEN quantity ELSE 0 END),0) AS study_minutes
            FROM student_activity WHERE student_id=?
        """, (sid,)).fetchone()
        reviewed = conn.execute("""
            SELECT COUNT(*) FROM student_revision_items WHERE student_id=? AND status='reviewed'
        """, (sid,)).fetchone()[0]
        rules = [
            ("first_test", "First Step", "Complete your first test.", "🎯", stats["tests"] >= 1),
            ("five_tests", "Practice Builder", "Complete 5 tests.", "📘", stats["tests"] >= 5),
            ("ten_tests", "Test Explorer", "Complete 10 tests.", "🏅", stats["tests"] >= 10),
            ("score_80", "Score Star", "Earn at least 80% in a test.", "⭐", stats["best_score"] >= 80),
            ("score_90", "High Achiever", "Earn at least 90% in a test.", "🏆", stats["best_score"] >= 90),
            ("active_5_days", "Consistent Learner", "Log learning activity on 5 different days.", "🔥", activity["active_days"] >= 5),
            ("study_5_hours", "Focused Learner", "Log 5 hours of study activity.", "⏱️", activity["study_minutes"] >= 300),
            ("revision_5", "Revision Champion", "Review 5 revision questions.", "🧠", reviewed >= 5),
        ]
        for key, title, description, icon, achieved in rules:
            if achieved:
                award = conn.execute("""
                    INSERT OR IGNORE INTO student_achievements
                    (student_id,achievement_key,title,description,icon)
                    VALUES(?,?,?,?,?)
                """, (sid, key, title, description, icon))
                if award.rowcount:
                    add_student_notification(conn,sid,f"achievement_{key}","Achievement unlocked",
                        f"Achievement unlocked: {title}",description)
        earned = conn.execute("""
            SELECT achievement_key,title,description,icon,earned_at
            FROM student_achievements WHERE student_id=? ORDER BY earned_at, id
        """, (sid,)).fetchall()
        earned_keys = {r["achievement_key"] for r in earned}
        next_items = [
            {"achievement_key": key, "title": title, "description": description, "icon": icon}
            for key, title, description, icon, achieved in rules if key not in earned_keys
        ]
    return {"earned": [dict(r) for r in earned], "upcoming": next_items,
            "earned_count": len(earned), "total_count": len(rules)}


@app.post("/api/student/bookmarks")
def student_add_bookmark(item: BookmarkInput, request: Request):
    sid = require_student(request)
    with db() as conn:
        valid = conn.execute("SELECT id FROM test_questions WHERE id=? AND test_id=?", (item.question_id, item.test_id)).fetchone()
        if not valid:
            raise HTTPException(404, "Question not found in that test")
        conn.execute("INSERT OR IGNORE INTO student_bookmarks(student_id,test_id,question_id) VALUES(?,?,?)", (sid, item.test_id, item.question_id))
    return {"ok": True}


@app.get("/api/student/bookmarks")
def student_bookmarks(request: Request):
    sid = require_student(request)
    with db() as conn:
        rows = conn.execute("""SELECT b.id,b.test_id,b.question_id,b.created_at,t.title AS test_title,q.question_text,q.option_a,q.option_b,q.option_c,q.option_d,q.correct_option,q.explanation
            FROM student_bookmarks b JOIN tests t ON t.id=b.test_id JOIN test_questions q ON q.id=b.question_id
            WHERE b.student_id=? ORDER BY b.id DESC""", (sid,)).fetchall()
        return [dict(x) for x in rows]


@app.delete("/api/student/bookmarks/{bookmark_id}")
def student_remove_bookmark(bookmark_id: int, request: Request):
    sid = require_student(request)
    with db() as conn:
        cur = conn.execute("DELETE FROM student_bookmarks WHERE id=? AND student_id=?", (bookmark_id, sid))
        if not cur.rowcount:
            raise HTTPException(404, "Bookmark not found")
    return {"ok": True}


@app.post("/api/student/progress")
def student_save_progress(item: ProgressInput, request: Request):
    sid = require_student(request)
    with db() as conn:
        if not conn.execute("SELECT t.id FROM topics t WHERE t.id=?", (item.topic_id,)).fetchone():
            raise HTTPException(404, "Topic not found")
        conn.execute("INSERT INTO student_progress(student_id,topic_id,updated_at) VALUES(?,?,CURRENT_TIMESTAMP) ON CONFLICT(student_id) DO UPDATE SET topic_id=excluded.topic_id,updated_at=CURRENT_TIMESTAMP", (sid, item.topic_id))
    return {"ok": True}


@app.get("/api/tests")
def public_tests(subject_id: int | None = None, pyq_only: bool = False, exam_name: str | None = None, exam_year: int | None = None):
    with db() as conn:
        sql = """SELECT t.id,t.title,t.description,t.duration_minutes,t.marks_per_question,t.negative_marks,t.exam_name,t.exam_year,t.is_pyq,
            s.name AS subject_name,s.id AS subject_id,c.title AS chapter_title,tp.title AS topic_title,
            (SELECT COUNT(*) FROM test_questions q WHERE q.test_id=t.id) AS question_count
            FROM tests t LEFT JOIN subjects s ON s.id=t.subject_id LEFT JOIN chapters c ON c.id=t.chapter_id LEFT JOIN topics tp ON tp.id=t.topic_id WHERE t.is_published=1"""
        params=[]
        if subject_id: sql += " AND t.subject_id=?"; params.append(subject_id)
        if pyq_only: sql += " AND t.is_pyq=1"
        if exam_name: sql += " AND t.exam_name LIKE ?"; params.append(f"%{exam_name}%")
        if exam_year: sql += " AND t.exam_year=?"; params.append(exam_year)
        sql += " ORDER BY t.created_at DESC,t.id DESC"
        return [dict(r) for r in conn.execute(sql,params).fetchall()]

@app.post("/api/tests/{test_id}/start")
def start_test_attempt(test_id: int, request: Request):
    with db() as conn:
        test=conn.execute("SELECT id,duration_minutes,live_start,live_end,live_status FROM tests WHERE id=? AND is_published=1",(test_id,)).fetchone()
        if not test: raise HTTPException(404,"Test not found")
        count=conn.execute("SELECT COUNT(*) FROM test_questions WHERE test_id=?",(test_id,)).fetchone()[0]
        if not count: raise HTTPException(409,"This test does not have questions yet")
        now=time.time(); token=secrets.token_urlsafe(36)
        sid = _student_id(request)
        is_live = test["live_start"] is not None
        if is_live:
            if sid is None: raise HTTPException(401,"Log in to join a live test")
            if test["live_status"]=="cancelled" or now < test["live_start"] or now > test["live_end"]:
                raise HTTPException(409,"This live test is not open for joining")
            prior=conn.execute("SELECT id FROM test_attempts WHERE test_id=? AND student_id=?",(test_id,sid)).fetchone()
            if prior: raise HTTPException(409,"You have already started this live test")
        expires=now+int(test['duration_minutes'])*60
        if is_live: expires=min(expires,float(test["live_end"]))
        conn.execute("INSERT INTO test_attempts(test_id,score,total_marks,correct_count,attempted_count,attempt_token,started_at,expires_at,status,student_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (test_id,0,0,0,0,token,now,expires,'in_progress',sid))
        questions=conn.execute("SELECT id,question_text,option_a,option_b,option_c,option_d FROM test_questions WHERE test_id=? ORDER BY sort_order,id",(test_id,)).fetchall()
        detail=conn.execute("SELECT id,title,description,duration_minutes,marks_per_question,negative_marks,exam_name,exam_year,is_pyq FROM tests WHERE id=?",(test_id,)).fetchone()
        return {"attempt_token":token,"expires_at":expires,"server_time":now,"test":dict(detail),"questions":[dict(q) for q in questions]}

@app.get("/api/tests/history/{attempt_token}")
def public_attempt_history(attempt_token: str):
    with db() as conn:
        rows=conn.execute("""SELECT a.id,a.score,a.total_marks,a.correct_count,a.incorrect_count,a.unattempted_count,a.percentage,a.submitted_at,a.status,t.title,t.exam_name,t.exam_year
            FROM test_attempts a JOIN tests t ON t.id=a.test_id WHERE a.attempt_token=? AND a.status='completed' ORDER BY a.id DESC""",(attempt_token,)).fetchall()
        return [dict(r) for r in rows]

@app.get("/api/admin/attempts", dependencies=[Depends(require_admin)])
def admin_attempts():
    with db() as conn:
        rows=conn.execute("""SELECT a.id,a.score,a.total_marks,a.correct_count,a.incorrect_count,a.unattempted_count,a.percentage,a.submitted_at,a.status,t.title,t.exam_name,t.exam_year
            FROM test_attempts a JOIN tests t ON t.id=a.test_id ORDER BY a.id DESC LIMIT 500""").fetchall()
        return [dict(r) for r in rows]

@app.post("/api/tests/{test_id}/submit")
def submit_test(test_id: int, item: TestSubmission):
    with db() as conn:
        attempt=conn.execute("SELECT * FROM test_attempts WHERE test_id=? AND attempt_token=?",(test_id,item.attempt_token)).fetchone()
        if not attempt: raise HTTPException(404,"Attempt not found. Start the test again.")
        if attempt['status']=='completed': raise HTTPException(409,"This attempt has already been submitted.")
        if attempt['status']!='in_progress': raise HTTPException(409,"This attempt is not active.")
        now=time.time()
        if now > float(attempt['expires_at'])+5: raise HTTPException(408,"The server-side test time has expired. Start a new attempt.")
        test=conn.execute("SELECT marks_per_question,negative_marks FROM tests WHERE id=? AND is_published=1",(test_id,)).fetchone()
        if not test: raise HTTPException(404,"Test not found")
        questions=conn.execute("SELECT id,correct_option FROM test_questions WHERE test_id=? ORDER BY sort_order,id",(test_id,)).fetchall()
        valid_ids={q['id'] for q in questions}
        if any(int(qid) not in valid_ids for qid in item.answers): raise HTTPException(400,"Submission contains an invalid question")
        clean={int(qid):str(ans).upper() for qid,ans in item.answers.items() if str(ans).upper() in ('A','B','C','D')}
        correct=sum(1 for q in questions if clean.get(q['id'])==q['correct_option'])
        attempted=sum(1 for q in questions if q['id'] in clean)
        incorrect=attempted-correct; unattempted=len(questions)-attempted
        marks=float(test['marks_per_question']); penalty=float(test['negative_marks'])
        total=len(questions)*marks; score=correct*marks-incorrect*penalty
        percentage=round((score/total)*100,2) if total else 0
        review_rows=conn.execute("SELECT id,question_text,correct_option,explanation FROM test_questions WHERE test_id=? ORDER BY sort_order,id",(test_id,)).fetchall()
        review=[{"question_id":q['id'],"question_text":q['question_text'],"selected_option":clean.get(q['id'],''),"correct_option":q['correct_option'],"explanation":q['explanation'],"is_correct":clean.get(q['id'])==q['correct_option']} for q in review_rows]
        conn.execute("""UPDATE test_attempts SET score=?,total_marks=?,correct_count=?,attempted_count=?,incorrect_count=?,unattempted_count=?,percentage=?,completed_at=?,submitted_at=CURRENT_TIMESTAMP,status='completed' WHERE id=?""",
            (score,total,correct,attempted,incorrect,unattempted,percentage,now,attempt['id']))
        if attempt["student_id"] is not None:
            conn.executemany("""INSERT OR IGNORE INTO student_revision_items(student_id,test_id,question_id,reason)
                VALUES(?,?,?,'incorrect')""",[(attempt["student_id"],test_id,q["id"]) for q in questions if q["id"] in clean and clean[q["id"]]!=q["correct_option"]])
        return {"score":round(score,2),"total_marks":round(total,2),"correct":correct,"incorrect":incorrect,"unattempted":unattempted,"total_questions":len(questions),"percentage":percentage,"negative_marks":penalty,"review":review}




# ---------------- Phase 3.7: Student Engagement & Smart Learning ----------------
class DailyGoalInput(BaseModel):
    target_minutes: int = Field(ge=5, le=600)
    target_questions: int = Field(ge=1, le=500)
    target_lessons: int = Field(ge=1, le=30)

class ActivityInput(BaseModel):
    activity_type: str
    quantity: int = Field(gt=0, le=600)

class RevisionStatusInput(BaseModel):
    status: str

@app.get("/api/student/engagement")
def student_engagement(request: Request):
    sid=require_student(request); today=time.strftime("%Y-%m-%d")
    with db() as conn:
        goal=conn.execute("SELECT * FROM student_daily_goals WHERE student_id=? AND goal_date=?",(sid,today)).fetchone()
        if not goal:
            conn.execute("INSERT OR IGNORE INTO student_daily_goals(student_id,goal_date) VALUES(?,?)",(sid,today))
            goal=conn.execute("SELECT * FROM student_daily_goals WHERE student_id=? AND goal_date=?",(sid,today)).fetchone()
        totals={r["activity_type"]:r["total"] for r in conn.execute("""SELECT activity_type,SUM(quantity) AS total FROM student_activity
            WHERE student_id=? AND activity_date=? GROUP BY activity_type""",(sid,today)).fetchall()}
        days=[r["activity_date"] for r in conn.execute("SELECT DISTINCT activity_date FROM student_activity WHERE student_id=? ORDER BY activity_date DESC LIMIT 400",(sid,)).fetchall()]
        streak=0; cursor=time.strptime(today,"%Y-%m-%d")
        from datetime import date,timedelta
        active=set(days); d=date.today()
        if today not in active: d-=timedelta(days=1)
        while d.isoformat() in active:
            streak+=1; d-=timedelta(days=1)
        return {"date":today,"goal":dict(goal),"today":{"study_minutes":totals.get("study_minutes",0),"questions":totals.get("questions",0),"lessons":totals.get("lessons",0)},
                "streak_days":streak,"active_days_last_7":sum(1 for x in days if x >= (date.today()-timedelta(days=6)).isoformat())}

@app.put("/api/student/engagement/goal")
def set_daily_goal(item: DailyGoalInput, request: Request):
    sid=require_student(request); today=time.strftime("%Y-%m-%d")
    with db() as conn:
        conn.execute("""INSERT INTO student_daily_goals(student_id,goal_date,target_minutes,target_questions,target_lessons) VALUES(?,?,?,?,?)
            ON CONFLICT(student_id,goal_date) DO UPDATE SET target_minutes=excluded.target_minutes,target_questions=excluded.target_questions,target_lessons=excluded.target_lessons""",
            (sid,today,item.target_minutes,item.target_questions,item.target_lessons))
    return {"ok":True}

@app.post("/api/student/engagement/activity")
def log_study_activity(item: ActivityInput, request: Request):
    sid=require_student(request)
    if item.activity_type not in ("study_minutes","questions","lessons"): raise HTTPException(400,"Invalid activity type")
    today=time.strftime("%Y-%m-%d")
    with db() as conn:
        conn.execute("INSERT INTO student_activity(student_id,activity_date,activity_type,quantity) VALUES(?,?,?,?)",(sid,today,item.activity_type,item.quantity))
    return {"ok":True}

@app.get("/api/student/revision")
def student_revision(request: Request):
    sid=require_student(request)
    with db() as conn:
        rows=conn.execute("""SELECT r.id,r.reason,r.status,r.created_at,r.test_id,r.question_id,t.title AS test_title,
            q.question_text,q.option_a,q.option_b,q.option_c,q.option_d,q.correct_option,q.explanation
            FROM student_revision_items r JOIN tests t ON t.id=r.test_id JOIN test_questions q ON q.id=r.question_id
            WHERE r.student_id=? AND r.status='pending' ORDER BY r.id DESC LIMIT 100""",(sid,)).fetchall()
        bookmarks=conn.execute("""SELECT b.id,b.test_id,b.question_id,t.title AS test_title,q.question_text,q.correct_option,q.explanation
            FROM student_bookmarks b JOIN tests t ON t.id=b.test_id JOIN test_questions q ON q.id=b.question_id
            WHERE b.student_id=? ORDER BY b.id DESC LIMIT 100""",(sid,)).fetchall()
        return {"incorrect_questions":[dict(r) for r in rows],"bookmarks":[dict(r) for r in bookmarks]}

@app.put("/api/student/revision/{revision_id}")
def update_revision_item(revision_id: int, item: RevisionStatusInput, request: Request):
    sid=require_student(request)
    if item.status not in ("pending","reviewed"): raise HTTPException(400,"Invalid revision status")
    with db() as conn:
        cur=conn.execute("UPDATE student_revision_items SET status=? WHERE id=? AND student_id=?",(item.status,revision_id,sid))
        if not cur.rowcount: raise HTTPException(404,"Revision item not found")
    return {"ok":True}

@app.get("/api/student/smart-practice")
def smart_practice(request: Request):
    """Recommend published practice tests using the student's own results."""
    sid = require_student(request)
    with db() as conn:
        rows = conn.execute("""
            SELECT t.id, t.title, t.description, t.duration_minutes, t.topic_id,
                   COALESCE(tp.title, 'General practice') AS topic_title,
                   COALESCE(s.name, 'General') AS subject_name,
                   (SELECT COUNT(*) FROM test_questions q WHERE q.test_id=t.id) AS question_count,
                   (SELECT AVG(a.percentage) FROM test_attempts a
                    WHERE a.test_id=t.id AND a.student_id=? AND a.status='completed') AS my_average,
                   (SELECT AVG(a2.percentage) FROM test_attempts a2 JOIN tests t2 ON t2.id=a2.test_id
                    WHERE a2.student_id=? AND a2.status='completed' AND t2.subject_id=t.subject_id) AS subject_average,
                   (SELECT AVG(a3.percentage) FROM test_attempts a3 JOIN tests t3 ON t3.id=a3.test_id
                    WHERE a3.student_id=? AND a3.status='completed' AND t3.topic_id=t.topic_id
                      AND t.topic_id IS NOT NULL) AS topic_average
            FROM tests t
            LEFT JOIN topics tp ON tp.id=t.topic_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE t.is_published=1 AND t.live_start IS NULL
            ORDER BY CASE WHEN topic_average IS NOT NULL AND topic_average < 60 THEN 0
                          WHEN subject_average IS NOT NULL AND subject_average < 60 THEN 1
                          WHEN my_average IS NULL THEN 2 ELSE 3 END,
                     COALESCE(topic_average, subject_average, my_average, 0) ASC, t.id DESC
            LIMIT 20
        """, (sid, sid, sid)).fetchall()
        recommendations = []
        for row in rows:
            item = dict(row)
            topic_avg, subject_avg = item.get("topic_average"), item.get("subject_average")
            if topic_avg is not None and topic_avg < 60:
                item["priority"] = "High"
                item["recommendation_reason"] = "Focus area: your recent results in this topic need more practice."
            elif subject_avg is not None and subject_avg < 60:
                item["priority"] = "High"
                item["recommendation_reason"] = "Focus area: strengthen this subject with targeted practice."
            elif item.get("my_average") is None:
                item["priority"] = "Medium"
                item["recommendation_reason"] = "New practice: try this test to build your performance history."
            elif subject_avg is not None and subject_avg < 75:
                item["priority"] = "Medium"
                item["recommendation_reason"] = "Keep improving with another practice test in this subject."
            else:
                item["priority"] = "Low"
                item["recommendation_reason"] = "Maintain your progress with regular practice."
            recommendations.append(item)
        return recommendations

# ---------------- Phase 3.6: Live Tests, Rankings, Syllabus Tracker ----------------
class LiveTestInput(BaseModel):
    live_start: float
    live_end: float
    live_status: str = "scheduled"

class DisplayNameInput(BaseModel):
    display_name: str = Field(min_length=2, max_length=30)

class SyllabusTargetInput(BaseModel):
    exam_name: str = Field(min_length=2, max_length=100)

class SyllabusItemInput(BaseModel):
    status: str

@app.put("/api/admin/tests/{test_id}/live", dependencies=[Depends(require_admin)])
def configure_live_test(test_id: int, item: LiveTestInput):
    if item.live_end <= item.live_start:
        raise HTTPException(400, "Live test end must be after its start")
    if item.live_status not in ("draft", "scheduled", "cancelled"):
        raise HTTPException(400, "Invalid live test status")
    with db() as conn:
        row=conn.execute("SELECT id FROM tests WHERE id=?",(test_id,)).fetchone()
        if not row: raise HTTPException(404,"Test not found")
        conn.execute("UPDATE tests SET live_start=?,live_end=?,live_status=?,is_published=? WHERE id=?",
                     (item.live_start,item.live_end,item.live_status,int(item.live_status=="scheduled"),test_id))
    return {"ok":True}

@app.get("/api/admin/live-tests", dependencies=[Depends(require_admin)])
def admin_live_tests():
    with db() as conn:
        rows=conn.execute("""SELECT t.id,t.title,t.duration_minutes,t.live_start,t.live_end,t.live_status,t.is_published,
          (SELECT COUNT(*) FROM test_attempts a WHERE a.test_id=t.id) AS attempts,
          (SELECT COUNT(*) FROM test_attempts a WHERE a.test_id=t.id AND a.status='completed') AS submissions
          FROM tests t WHERE t.live_start IS NOT NULL ORDER BY t.live_start DESC""").fetchall()
        return [dict(r) for r in rows]

@app.get("/api/student/live-tests")
def student_live_tests(request: Request):
    sid=require_student(request); now=time.time()
    with db() as conn:
        rows=conn.execute("""SELECT t.id,t.title,t.description,t.duration_minutes,t.live_start,t.live_end,t.live_status,
          EXISTS(SELECT 1 FROM test_attempts a WHERE a.test_id=t.id AND a.student_id=? AND a.status='completed') AS attempted
          FROM tests t WHERE t.live_start IS NOT NULL ORDER BY t.live_start""",(sid,)).fetchall()
        result=[]
        for row in rows:
            d=dict(row)
            if d["live_status"]=="cancelled": d["state"]="cancelled"
            elif now < (d["live_start"] or 0): d["state"]="upcoming"
            elif now <= (d["live_end"] or 0): d["state"]="active"
            else: d["state"]="ended"
            result.append(d)
        return result

@app.put("/api/student/profile/display-name")
def update_display_name(item: DisplayNameInput, request: Request):
    sid=require_student(request)
    name=" ".join(item.display_name.split())
    if len(name)<2: raise HTTPException(400,"Display name must contain at least 2 characters")
    with db() as conn:
        conn.execute("UPDATE students SET display_name=? WHERE id=?",(name,sid))
    return {"ok":True,"display_name":name}

@app.get("/api/student/profile")
def student_profile(request: Request):
    sid=require_student(request)
    with db() as conn:
        row=conn.execute("SELECT id,display_name FROM students WHERE id=?",(sid,)).fetchone()
        return dict(row)

@app.post("/api/student/syllabus/targets")
def create_syllabus_target(item: SyllabusTargetInput, request: Request):
    sid=require_student(request); name=item.exam_name.strip()
    defaults={
      "SSC CGL":[("Mathematics","Number System"),("Mathematics","Percentage"),("Mathematics","Profit and Loss"),("English","Parts of Speech"),("English","Vocabulary"),("Reasoning","Analogy"),("Reasoning","Series"),("General Awareness","History"),("General Awareness","Geography"),("General Awareness","Polity"),("Computer","Computer Fundamentals")],
      "SSC CHSL":[("Mathematics","Arithmetic"),("English","Grammar"),("Reasoning","Analogy"),("General Awareness","General Knowledge"),("Computer","Computer Fundamentals")],
      "SSC MTS":[("Numerical Ability","Arithmetic"),("Reasoning","General Intelligence"),("English","Grammar"),("General Awareness","General Knowledge")],
      "SSC CPO":[("Mathematics","Arithmetic"),("English","Comprehension"),("Reasoning","General Intelligence"),("General Awareness","General Knowledge")],
      "Railway":[("Mathematics","Arithmetic"),("Reasoning","General Intelligence"),("General Science","Physics"),("General Science","Chemistry"),("General Science","Biology"),("General Awareness","Current Affairs")],
      "Banking":[("Quantitative Aptitude","Arithmetic"),("English","Reading Comprehension"),("Reasoning","Puzzles"),("Banking Awareness","Banking Fundamentals")],
      "DSSSB":[("Mathematics","Arithmetic"),("English","Grammar"),("Reasoning","Analogy"),("General Awareness","Static GK"),("Hindi","व्याकरण"),("Computer","Computer Fundamentals")]
    }
    with db() as conn:
        cur=conn.execute("INSERT OR IGNORE INTO syllabus_targets(student_id,exam_name) VALUES(?,?)",(sid,name))
        target=conn.execute("SELECT id FROM syllabus_targets WHERE student_id=? AND exam_name=?",(sid,name)).fetchone()
        if cur.rowcount:
            items=defaults.get(name,[(sub,"Core concepts") for sub in ["Mathematics","English","Reasoning","General Awareness","General Science","Computer","Hindi"]])
            conn.executemany("INSERT OR IGNORE INTO syllabus_items(target_id,subject_name,topic_name) VALUES(?,?,?)",[(target["id"],a,b) for a,b in items])
        return {"ok":True,"target_id":target["id"]}

@app.get("/api/student/syllabus")
def get_syllabus(request: Request):
    sid=require_student(request)
    with db() as conn:
        targets=conn.execute("SELECT * FROM syllabus_targets WHERE student_id=? ORDER BY id",(sid,)).fetchall()
        result=[]
        for t in targets:
            rows=conn.execute("SELECT * FROM syllabus_items WHERE target_id=? ORDER BY subject_name,id",(t["id"],)).fetchall()
            items=[dict(x) for x in rows]; total=len(items); done=sum(x["status"]=="completed" for x in items)
            subjects={}
            for x in items:
                q=subjects.setdefault(x["subject_name"],{"subject":x["subject_name"],"total":0,"completed":0,"items":[]})
                q["total"]+=1; q["completed"]+=x["status"]=="completed"; q["items"].append(x)
            for q in subjects.values(): q["percentage"]=round(q["completed"]/q["total"]*100) if q["total"] else 0
            result.append({"id":t["id"],"exam_name":t["exam_name"],"total":total,"completed":done,"percentage":round(done/total*100) if total else 0,"subjects":list(subjects.values())})
        return result

@app.post("/api/student/syllabus/targets/{target_id}/items")
def add_syllabus_item(target_id: int, item: dict, request: Request):
    sid=require_student(request); subject=str(item.get("subject_name","")).strip(); topic=str(item.get("topic_name","")).strip()
    if not subject or not topic: raise HTTPException(400,"Subject and topic are required")
    with db() as conn:
        if not conn.execute("SELECT id FROM syllabus_targets WHERE id=? AND student_id=?",(target_id,sid)).fetchone(): raise HTTPException(404,"Target not found")
        conn.execute("INSERT OR IGNORE INTO syllabus_items(target_id,subject_name,topic_name) VALUES(?,?,?)",(target_id,subject,topic))
    return {"ok":True}

@app.put("/api/student/syllabus/items/{item_id}")
def update_syllabus_item(item_id: int, item: SyllabusItemInput, request: Request):
    sid=require_student(request)
    if item.status not in ("not_started","in_progress","completed"): raise HTTPException(400,"Invalid status")
    with db() as conn:
        row=conn.execute("""SELECT i.id FROM syllabus_items i JOIN syllabus_targets t ON t.id=i.target_id
          WHERE i.id=? AND t.student_id=?""",(item_id,sid)).fetchone()
        if not row: raise HTTPException(404,"Syllabus item not found")
        conn.execute("UPDATE syllabus_items SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(item.status,item_id))
    return {"ok":True}

@app.delete("/api/student/syllabus/targets/{target_id}")
def delete_syllabus_target(target_id: int, request: Request):
    sid=require_student(request)
    with db() as conn:
        cur=conn.execute("DELETE FROM syllabus_targets WHERE id=? AND student_id=?",(target_id,sid))
        if not cur.rowcount: raise HTTPException(404,"Target not found")
    return {"ok":True}

@app.get("/api/tests/{test_id}/leaderboard")
def test_leaderboard(test_id: int, request: Request):
    sid=_student_id(request)
    with db() as conn:
        test=conn.execute("SELECT id,title FROM tests WHERE id=? AND is_published=1",(test_id,)).fetchone()
        if not test: raise HTTPException(404,"Test not found")
        rows=conn.execute("""SELECT a.student_id,COALESCE(NULLIF(s.display_name,''),'Learner') AS display_name,
          MAX(a.score) AS score,MAX(a.total_marks) AS total_marks,MAX(a.percentage) AS percentage,
          MAX(a.correct_count) AS correct_count,MAX(a.attempted_count) AS attempted_count,
          MIN(a.completed_at) AS completed_at
          FROM test_attempts a JOIN students s ON s.id=a.student_id
          WHERE a.test_id=? AND a.status='completed' AND a.student_id IS NOT NULL
          GROUP BY a.student_id ORDER BY score DESC, percentage DESC, completed_at ASC""",(test_id,)).fetchall()
        leaderboard=[dict(r) for r in rows]
        for i,r in enumerate(leaderboard,1): r["rank"]=i
        mine=next((r for r in leaderboard if r["student_id"]==sid),None)
        return {"test":dict(test),"participant_count":len(leaderboard),"my_rank":mine["rank"] if mine else None,
                "my_percentile":round((len(leaderboard)-mine["rank"])/len(leaderboard)*100,2) if mine and leaderboard else None,
                "top":leaderboard[:100]}

@app.get("/api/student/rankings")
def student_rankings(request: Request):
    sid=require_student(request)
    with db() as conn:
        rows=conn.execute("""SELECT t.id AS test_id,t.title,COUNT(DISTINCT a.student_id) AS participants,
          MAX(CASE WHEN a.student_id=? THEN a.score END) AS my_score,
          MAX(CASE WHEN a.student_id=? THEN a.percentage END) AS my_percentage
          FROM tests t JOIN test_attempts a ON a.test_id=t.id AND a.status='completed' AND a.student_id IS NOT NULL
          WHERE t.is_published=1 GROUP BY t.id ORDER BY t.id DESC""",(sid,sid)).fetchall()
        return [dict(r) for r in rows]

@app.on_event("startup")
def startup():
    init_db()

@app.get("/api/health")
def health():
    return {"status": "ok", "app": "KoupLab"}

@app.get("/api/subjects")
def get_subjects():
    with db() as conn:
        rows = conn.execute("""SELECT s.*, COUNT(DISTINCT c.id) AS chapter_count
            FROM subjects s LEFT JOIN chapters c ON c.subject_id=s.id
            GROUP BY s.id ORDER BY s.sort_order, s.name""").fetchall()
        return [dict(r) for r in rows]

@app.get("/api/subjects/{slug}")
def get_subject(slug: str):
    with db() as conn:
        subject = conn.execute("SELECT * FROM subjects WHERE slug=?", (slug,)).fetchone()
        if not subject:
            raise HTTPException(404, "Subject not found")
        chapters = conn.execute("SELECT * FROM chapters WHERE subject_id=? ORDER BY sort_order,id", (subject["id"],)).fetchall()
        result = []
        for chapter in chapters:
            topics = conn.execute("SELECT * FROM topics WHERE chapter_id=? ORDER BY sort_order,id", (chapter["id"],)).fetchall()
            result.append({**dict(chapter), "topics": [dict(t) for t in topics]})
        return {"subject": dict(subject), "chapters": result}

@app.get("/api/admin/news", dependencies=[Depends(require_admin)])
def admin_list_news():
    with db() as conn:
        rows = conn.execute("SELECT * FROM news_items ORDER BY published_on DESC,id DESC").fetchall()
        return [dict(r) for r in rows]

@app.post("/api/admin/news", dependencies=[Depends(require_admin)])
def admin_create_news(item: NewsInput):
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO news_items(title,category,summary,published_on,source_url,is_published) VALUES(?,?,?,?,?,?)",
            (item.title.strip(), item.category.strip() or "National", item.summary.strip(),
             item.published_on.strip(), item.source_url.strip(), int(item.is_published)))
        return {"ok": True, "id": cur.lastrowid}

@app.put("/api/admin/news/{news_id}", dependencies=[Depends(require_admin)])
def admin_update_news(news_id: int, item: NewsInput):
    with db() as conn:
        cur = conn.execute(
            "UPDATE news_items SET title=?,category=?,summary=?,published_on=?,source_url=?,is_published=? WHERE id=?",
            (item.title.strip(), item.category.strip() or "National", item.summary.strip(),
             item.published_on.strip(), item.source_url.strip(), int(item.is_published), news_id))
        if not cur.rowcount:
            raise HTTPException(404, "News item not found")
        return {"ok": True}

@app.delete("/api/admin/news/{news_id}", dependencies=[Depends(require_admin)])
def admin_delete_news(news_id: int):
    with db() as conn:
        cur = conn.execute("DELETE FROM news_items WHERE id=?", (news_id,))
        if not cur.rowcount:
            raise HTTPException(404, "News item not found")
        return {"ok": True}

@app.get("/api/news")
def get_news():
    with db() as conn:
        rows = conn.execute("SELECT id,title,category,summary,published_on,source_url FROM news_items WHERE is_published=1 ORDER BY published_on DESC,id DESC LIMIT 8").fetchall()
        return [dict(r) for r in rows]

@app.get("/api/ads")
def get_ads():
    with db() as conn:
        rows = conn.execute("SELECT placement,label,image_url,target_url FROM ads WHERE is_active=1").fetchall()
        return [dict(r) for r in rows]



# ---------------- Phase 3.10: Student Doubt-Solving Centre ----------------
class DoubtCreate(BaseModel):
    subject: str = Field(min_length=2, max_length=100)
    topic: str = Field(default="", max_length=150)
    question: str = Field(min_length=10, max_length=3000)

class DoubtAnswer(BaseModel):
    answer: str = Field(min_length=2, max_length=5000)
    status: str = Field(default="Answered", pattern="^(Answered|Resolved)$")

def ensure_doubts_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS student_doubts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            subject TEXT NOT NULL,
            topic TEXT DEFAULT '',
            question TEXT NOT NULL,
            attachment_filename TEXT DEFAULT '',
            answer TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Answered','Resolved')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            answered_at TEXT DEFAULT '',
            answered_by TEXT DEFAULT ''
        )
    """)

@app.post("/api/student/doubts")
def create_student_doubt(item: DoubtCreate, request: Request):
    sid = require_student(request)
    with db() as conn:
        ensure_doubts_table(conn)
        cur = conn.execute(
            "INSERT INTO student_doubts(student_id,subject,topic,question) VALUES(?,?,?,?)",
            (sid, item.subject.strip(), item.topic.strip(), item.question.strip())
        )
        doubt_id = cur.lastrowid
    return {"ok": True, "id": doubt_id, "message": "Your doubt has been submitted."}

@app.post("/api/student/doubts/{doubt_id}/attachment")
async def upload_doubt_attachment(doubt_id: int, request: Request, file: UploadFile = File(...)):
    sid = require_student(request)
    allowed = {".jpg", ".jpeg", ".png", ".webp"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed or file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(400, "Upload a JPG, PNG or WEBP image.")
    content = await file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Image must be 5 MB or smaller.")
    folder = ROOT / "uploads" / "doubts"
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"doubt_{doubt_id}_{secrets.token_hex(12)}{suffix}"
    with db() as conn:
        ensure_doubts_table(conn)
        row = conn.execute("SELECT id FROM student_doubts WHERE id=? AND student_id=?", (doubt_id, sid)).fetchone()
        if not row:
            raise HTTPException(404, "Doubt not found.")
        conn.execute("UPDATE student_doubts SET attachment_filename=? WHERE id=?", (filename, doubt_id))
    (folder / filename).write_bytes(content)
    return {"ok": True, "attachment_url": f"/api/doubts/{doubt_id}/attachment"}

@app.get("/api/student/doubts")
def list_student_doubts(request: Request):
    sid = require_student(request)
    with db() as conn:
        ensure_doubts_table(conn)
        rows = conn.execute("""SELECT id,subject,topic,question,answer,status,created_at,answered_at,
            CASE WHEN attachment_filename<>'' THEN 1 ELSE 0 END AS has_attachment
            FROM student_doubts WHERE student_id=? ORDER BY id DESC""", (sid,)).fetchall()
        return [dict(r) for r in rows]

@app.get("/api/admin/doubts", dependencies=[Depends(require_admin)])
def list_admin_doubts(status: str = "All"):
    if status not in {"All", "Pending", "Answered", "Resolved"}:
        raise HTTPException(400, "Invalid doubt status.")
    with db() as conn:
        ensure_doubts_table(conn)
        where = "" if status == "All" else "WHERE d.status=?"
        params = () if status == "All" else (status,)
        rows = conn.execute(f"""SELECT d.id,d.student_id,s.name AS student_name,s.email,d.subject,d.topic,d.question,
            d.answer,d.status,d.created_at,d.answered_at,CASE WHEN d.attachment_filename<>'' THEN 1 ELSE 0 END AS has_attachment
            FROM student_doubts d JOIN students s ON s.id=d.student_id {where} ORDER BY
            CASE d.status WHEN 'Pending' THEN 0 WHEN 'Answered' THEN 1 ELSE 2 END,d.id DESC""", params).fetchall()
        return [dict(r) for r in rows]

@app.put("/api/admin/doubts/{doubt_id}", dependencies=[Depends(require_admin)])
def answer_student_doubt(doubt_id: int, item: DoubtAnswer):
    with db() as conn:
        ensure_doubts_table(conn)
        cur = conn.execute("""UPDATE student_doubts SET answer=?,status=?,answered_at=CURRENT_TIMESTAMP,
            answered_by='Admin' WHERE id=?""", (item.answer.strip(), item.status, doubt_id))
        if not cur.rowcount:
            raise HTTPException(404, "Doubt not found.")
        row = conn.execute("SELECT student_id,subject FROM student_doubts WHERE id=?", (doubt_id,)).fetchone()
        if row:
            add_student_notification(conn,row["student_id"],f"doubt_answer_{doubt_id}_{item.status}",
                "Doubt answered","Your doubt has been answered",f"Your {row['subject']} doubt has received an answer. Open the Doubt-Solving Centre to view it.")
    return {"ok": True, "message": "Answer saved."}

@app.get("/api/doubts/{doubt_id}/attachment")
def get_doubt_attachment(doubt_id: int, request: Request):
    sid = _student_id(request)
    is_admin = _valid_session(request.cookies.get(SESSION_COOKIE))
    if sid is None and not is_admin:
        raise HTTPException(401, "Login required.")
    with db() as conn:
        ensure_doubts_table(conn)
        row = conn.execute("SELECT student_id,attachment_filename FROM student_doubts WHERE id=?", (doubt_id,)).fetchone()
        if not row or not row["attachment_filename"]:
            raise HTTPException(404, "Attachment not found.")
        if sid is not None and sid != row["student_id"]:
            raise HTTPException(403, "Not allowed.")
        path = ROOT / "uploads" / "doubts" / row["attachment_filename"]
        if not path.is_file():
            raise HTTPException(404, "Attachment file not found.")
        return FileResponse(path)



# Phase 3.20: optional AI Learning Assistant
class LearningChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list)

@app.post("/api/student/learning-assistant")
def student_learning_assistant(item: LearningChatInput, request: Request):
    require_student(request)
    api_key = os.getenv("KOUPLAB_AI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="AI assistant is not configured yet. Set KOUPLAB_AI_API_KEY in the server environment."
        )
    import urllib.request
    import urllib.error
    endpoint = os.getenv("KOUPLAB_AI_BASE_URL", "https://api.openai.com/v1/chat/completions").strip()
    model = os.getenv("KOUPLAB_AI_MODEL", "gpt-4o-mini").strip()
    safe_history = []
    for turn in item.history[-10:]:
        role = turn.get("role")
        content = str(turn.get("content", ""))[:4000]
        if role in ("user", "assistant") and content:
            safe_history.append({"role": role, "content": content})
    messages = [{
        "role": "system",
        "content": (
            "You are KoupLab's educational learning assistant for Indian competitive-exam learners. "
            "Explain concepts clearly at the student's level, using simple English or Hinglish when requested. "
            "For MCQs, explain the reasoning and why alternatives are less suitable. "
            "Do not invent official exam dates, answer keys, citations, or syllabus facts. "
            "If uncertain, say so. Encourage learning, not cheating in live assessments. "
            "Keep answers structured and reasonably concise."
        )
    }] + safe_history + [{"role": "user", "content": item.message.strip()}]
    payload = json.dumps({"model": model, "messages": messages, "temperature": 0.35}).encode("utf-8")
    req = urllib.request.Request(
        endpoint, data=payload,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = data["choices"][0]["message"]["content"].strip()
        if not answer:
            raise ValueError("Empty AI response")
        return {"answer": answer, "model": model}
    except urllib.error.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"AI provider returned HTTP {exc.code}. Check API key, model and account access.")
    except Exception:
        raise HTTPException(status_code=502, detail="The AI service could not be reached. Please try again later.")

app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "index.html")

@app.get('/api/topics/{topic_id}')
def get_topic(topic_id: int):
    with db() as conn:
        row = conn.execute('''SELECT t.*, c.title AS chapter_title, s.name AS subject_name, s.slug AS subject_slug
            FROM topics t JOIN chapters c ON c.id=t.chapter_id JOIN subjects s ON s.id=c.subject_id
            WHERE t.id=?''', (topic_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Topic not found')
        result = dict(row)
        notes = conn.execute("SELECT id,title,content,youtube_url,pdf_filename FROM topic_notes WHERE topic_id=? AND is_published=1 ORDER BY id DESC", (topic_id,)).fetchall()
        result["materials"] = [{**dict(n), "pdf_url": f"/materials/{n['id']}/pdf" if n["pdf_filename"] else "", "pdf_download_url": f"/materials/{n['id']}/pdf?download=true" if n["pdf_filename"] else ""} for n in notes]
        return result

# Dedicated page routes. The page content is rendered by the shared frontend scripts.
@app.get('/study')
def study_page():
    return FileResponse(ROOT / 'static' / 'study.html')

@app.get('/subjects/{slug}')
def subject_page(slug: str):
    return FileResponse(ROOT / 'static' / 'subject.html')

@app.get('/topics/{topic_id}')
def topic_page(topic_id: int):
    return FileResponse(ROOT / 'static' / 'topic.html')

@app.get('/current-affairs')
def current_affairs_page():
    return FileResponse(ROOT / 'static' / 'current-affairs.html')

@app.get('/tests')
def tests_page():
    return FileResponse(ROOT / 'static' / 'tests.html')

@app.get('/student')
def student_page():
    return FileResponse(ROOT / 'static' / 'student.html')

@app.get('/student/dashboard')
def student_dashboard_page():
    return FileResponse(ROOT / 'static' / 'student-dashboard.html')

@app.get('/about')
def about_page():
    return FileResponse(ROOT / 'static' / 'about.html')


# ---------------- Phase 3.11: Personal Study Planner ----------------
class StudyPlanCreate(BaseModel):
    subject: str = Field(min_length=2, max_length=100)
    topic: str = Field(default="", max_length=150)
    task: str = Field(min_length=3, max_length=250)
    study_date: str = Field(min_length=10, max_length=10)
    study_time: str = Field(default="", max_length=5)
    priority: str = Field(default="Medium", pattern="^(Low|Medium|High)$")
    notes: str = Field(default="", max_length=1000)

class StudyPlanUpdate(BaseModel):
    status: str = Field(pattern="^(Pending|Completed)$")

def ensure_study_plans_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS student_study_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            subject TEXT NOT NULL, topic TEXT DEFAULT '', task TEXT NOT NULL,
            study_date TEXT NOT NULL, study_time TEXT DEFAULT '',
            priority TEXT NOT NULL DEFAULT 'Medium' CHECK(priority IN ('Low','Medium','High')),
            notes TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Completed')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

@app.get("/api/student/study-planner")
def get_student_study_plans(request: Request):
    sid = require_student(request)
    with db() as conn:
        ensure_study_plans_table(conn)
        rows = conn.execute("""SELECT id,subject,topic,task,study_date,study_time,priority,notes,status,created_at
            FROM student_study_plans WHERE student_id=?
            ORDER BY study_date ASC, CASE WHEN study_time='' THEN 1 ELSE 0 END, study_time ASC, id ASC""",(sid,)).fetchall()
        from datetime import date as _date, timedelta as _timedelta
        today = _date.today()
        start = today - _timedelta(days=today.weekday())
        end = start + _timedelta(days=6)
        week_rows = [dict(r) for r in rows if start.isoformat() <= r["study_date"] <= end.isoformat()]
        return {"tasks":[dict(r) for r in rows],
                "summary":{"total":len(week_rows),"completed":sum(r["status"]=="Completed" for r in week_rows),
                           "pending":sum(r["status"]=="Pending" for r in week_rows)}}

@app.post("/api/student/study-planner")
def create_student_study_plan(item: StudyPlanCreate, request: Request):
    sid = require_student(request)
    from datetime import date as _date
    try:
        if _date.fromisoformat(item.study_date).isoformat() != item.study_date: raise ValueError()
    except ValueError:
        raise HTTPException(400,"Enter a valid study date.")
    if item.study_time and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",item.study_time):
        raise HTTPException(400,"Enter a valid study time.")
    with db() as conn:
        ensure_study_plans_table(conn)
        cur=conn.execute("""INSERT INTO student_study_plans(student_id,subject,topic,task,study_date,study_time,priority,notes)
            VALUES(?,?,?,?,?,?,?,?)""",(sid,item.subject.strip(),item.topic.strip(),item.task.strip(),item.study_date,item.study_time,item.priority,item.notes.strip()))
        return {"ok":True,"id":cur.lastrowid}

@app.put("/api/student/study-planner/{task_id}")
def update_student_study_plan(task_id: int, item: StudyPlanUpdate, request: Request):
    sid=require_student(request)
    with db() as conn:
        ensure_study_plans_table(conn)
        cur=conn.execute("UPDATE student_study_plans SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND student_id=?",(item.status,task_id,sid))
        if not cur.rowcount: raise HTTPException(404,"Study task not found.")
    return {"ok":True}

@app.delete("/api/student/study-planner/{task_id}")
def delete_student_study_plan(task_id: int, request: Request):
    sid=require_student(request)
    with db() as conn:
        ensure_study_plans_table(conn)
        cur=conn.execute("DELETE FROM student_study_plans WHERE id=? AND student_id=?",(task_id,sid))
        if not cur.rowcount: raise HTTPException(404,"Study task not found.")
    return {"ok":True}

@app.get("/api/admin/study-planner/summary", dependencies=[Depends(require_admin)])
def admin_study_planner_summary():
    with db() as conn:
        ensure_study_plans_table(conn)
        row=conn.execute("""SELECT COUNT(*) AS total_tasks,COUNT(DISTINCT student_id) AS participating_students,
            SUM(CASE WHEN status='Completed' THEN 1 ELSE 0 END) AS completed_tasks,
            SUM(CASE WHEN status='Pending' THEN 1 ELSE 0 END) AS pending_tasks FROM student_study_plans""").fetchone()
        return dict(row)


# ---------------- Phase 3.12: Student Notification Centre ----------------
class NotificationBroadcast(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    message: str = Field(min_length=3, max_length=1500)
    category: str = Field(default="Announcement", pattern="^(Announcement|New test|Study material|General)$")

def ensure_notifications_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS student_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            notification_key TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'General',
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            read_at TEXT DEFAULT '',
            UNIQUE(student_id, notification_key)
        )
    """)

def add_student_notification(conn, student_id, key, category, title, message):
    ensure_notifications_table(conn)
    conn.execute("""INSERT OR IGNORE INTO student_notifications
        (student_id,notification_key,category,title,message)
        VALUES(?,?,?,?,?)""",(student_id,key,category,title,message))

@app.get("/api/student/notifications")
def get_student_notifications(request: Request):
    sid = require_student(request)
    with db() as conn:
        ensure_notifications_table(conn)
        # Create one reminder per pending planner task on its scheduled date.
        try:
            ensure_study_plans_table(conn)
            today = time.strftime("%Y-%m-%d")
            due = conn.execute("""SELECT id,subject,task FROM student_study_plans
                WHERE student_id=? AND study_date=? AND status='Pending'""",(sid,today)).fetchall()
            for task in due:
                add_student_notification(conn,sid,f"planner_due_{task['id']}_{today}","Study reminder",
                    "Study plan reminder",f"Today's task: {task['subject']} — {task['task']}")
        except sqlite3.OperationalError:
            pass
        rows=conn.execute("""SELECT id,category,title,message,is_read,created_at
            FROM student_notifications WHERE student_id=? ORDER BY id DESC LIMIT 100""",(sid,)).fetchall()
        unread=conn.execute("SELECT COUNT(*) FROM student_notifications WHERE student_id=? AND is_read=0",(sid,)).fetchone()[0]
        return {"notifications":[dict(r) for r in rows],"unread_count":unread}

class NotificationRead(BaseModel):
    notification_id: int | None = None

@app.put("/api/student/notifications/read")
def mark_student_notifications_read(item: NotificationRead, request: Request):
    sid=require_student(request)
    with db() as conn:
        ensure_notifications_table(conn)
        if item.notification_id is None:
            conn.execute("UPDATE student_notifications SET is_read=1,read_at=CURRENT_TIMESTAMP WHERE student_id=? AND is_read=0",(sid,))
        else:
            cur=conn.execute("UPDATE student_notifications SET is_read=1,read_at=CURRENT_TIMESTAMP WHERE id=? AND student_id=?",(item.notification_id,sid))
            if not cur.rowcount: raise HTTPException(404,"Notification not found.")
    return {"ok":True}

@app.post("/api/admin/notifications", dependencies=[Depends(require_admin)])
def admin_broadcast_notification(item: NotificationBroadcast):
    with db() as conn:
        ensure_notifications_table(conn)
        students=conn.execute("SELECT id FROM students").fetchall()
        stamp=int(time.time())
        for student in students:
            add_student_notification(conn,student["id"],f"broadcast_{stamp}_{secrets.token_hex(5)}",
                item.category,item.title.strip(),item.message.strip())
        return {"ok":True,"recipients":len(students)}

@app.get("/api/admin/notifications/summary", dependencies=[Depends(require_admin)])
def admin_notification_summary():
    with db() as conn:
        ensure_notifications_table(conn)
        row=conn.execute("""SELECT COUNT(*) AS sent,
            SUM(CASE WHEN is_read=1 THEN 1 ELSE 0 END) AS read_count,
            SUM(CASE WHEN is_read=0 THEN 1 ELSE 0 END) AS unread_count,
            COUNT(DISTINCT student_id) AS students_reached FROM student_notifications""").fetchone()
        return {k:(v or 0) for k,v in dict(row).items()}


# ---------------- Phase 3.13: Student Performance Reports ----------------
@app.get("/api/student/performance-report")
def student_performance_report(request: Request):
    sid = require_student(request)
    base_report = student_analytics(request)
    with db() as conn:
        trend = conn.execute("""
            SELECT date(submitted_at) AS report_date,
                   ROUND(AVG(percentage),1) AS average_percentage,
                   COUNT(*) AS tests
            FROM test_attempts
            WHERE student_id=? AND status='completed'
              AND date(submitted_at) >= date('now','-29 days')
            GROUP BY date(submitted_at)
            ORDER BY report_date ASC
        """, (sid,)).fetchall()
        totals = conn.execute("""
            SELECT COALESCE(SUM(correct_count),0) AS correct_answers,
                   COALESCE(SUM(attempted_count),0) AS attempted_questions,
                   COALESCE(SUM(total_marks),0) AS total_marks,
                   COALESCE(SUM(score),0) AS total_score
            FROM test_attempts WHERE student_id=? AND status='completed'
        """, (sid,)).fetchone()
    overall = base_report["overall"]
    attempted = int(totals["attempted_questions"] or 0)
    correct = int(totals["correct_answers"] or 0)
    return {
        "overall": overall,
        "subjects": base_report["subjects"],
        "topics": base_report["topics"],
        "recent": base_report["recent"],
        "trend": [dict(x) for x in trend],
        "question_summary": {
            "attempted": attempted,
            "correct": correct,
            "accuracy": round((correct / attempted) * 100, 1) if attempted else 0
        }
    }

@app.get("/api/admin/performance-reports", dependencies=[Depends(require_admin)])
def admin_performance_reports():
    with db() as conn:
        totals = conn.execute("""
            SELECT COUNT(*) AS completed_attempts,
                   COUNT(DISTINCT student_id) AS students_with_attempts,
                   ROUND(COALESCE(AVG(percentage),0),1) AS average_percentage
            FROM test_attempts WHERE status='completed' AND student_id IS NOT NULL
        """).fetchone()
        subjects = conn.execute("""
            SELECT COALESCE(s.name,'Uncategorized') AS subject,
                   COUNT(a.id) AS attempts,
                   ROUND(COALESCE(AVG(a.percentage),0),1) AS average_percentage
            FROM test_attempts a JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.status='completed'
            GROUP BY t.subject_id,s.name ORDER BY attempts DESC,subject
        """).fetchall()
        challenging = conn.execute("""
            SELECT tp.title AS topic, COALESCE(s.name,'Uncategorized') AS subject,
                   COUNT(a.id) AS attempts,
                   ROUND(COALESCE(AVG(a.percentage),0),1) AS average_percentage
            FROM test_attempts a JOIN tests t ON t.id=a.test_id
            JOIN topics tp ON tp.id=t.topic_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.status='completed'
            GROUP BY tp.id,tp.title,s.name HAVING COUNT(a.id)>=1
            ORDER BY average_percentage ASC,attempts DESC LIMIT 10
        """).fetchall()
    return {"totals":dict(totals),"subjects":[dict(x) for x in subjects],
            "challenging_topics":[dict(x) for x in challenging]}



# Phase 3.22: Exam Readiness & Score Projection
@app.get("/api/student/exam-readiness")
def student_exam_readiness(request: Request):
    """Estimate a student's current practice-score range from their own completed tests."""
    sid = require_student(request)
    with db() as conn:
        rows = conn.execute("""
            SELECT a.id, a.percentage, a.correct_count, a.attempted_count,
                   a.submitted_at, t.title AS test_title,
                   COALESCE(s.name, 'Uncategorized') AS subject
            FROM test_attempts a
            JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            ORDER BY a.id DESC LIMIT 10
        """, (sid,)).fetchall()
        subjects = conn.execute("""
            SELECT COALESCE(s.name, 'Uncategorized') AS subject,
                   COUNT(a.id) AS tests,
                   ROUND(AVG(a.percentage),1) AS average_percentage,
                   ROUND(MAX(a.percentage),1) AS best_percentage
            FROM test_attempts a
            JOIN tests t ON t.id=a.test_id
            LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE a.student_id=? AND a.status='completed'
            GROUP BY t.subject_id, s.name
            ORDER BY average_percentage DESC
        """, (sid,)).fetchall()

    attempts = [dict(r) for r in rows]
    scores = [max(0.0, min(100.0, float(r["percentage"] or 0))) for r in attempts]
    count = len(scores)
    if count:
        recent_avg = sum(scores[:5]) / min(5, count)
        overall_avg = sum(scores) / count
        best = max(scores)
        low = min(scores[:5])
        high = max(scores[:5])
        consistency = max(0.0, 100.0 - (sum((x-recent_avg)**2 for x in scores[:5]) / min(5,count))**0.5)
    else:
        recent_avg = overall_avg = best = low = high = consistency = 0.0

    if count >= 2:
        latest = sum(scores[:min(5,count)]) / min(5,count)
        prior_scores = scores[5:10]
        previous = sum(prior_scores)/len(prior_scores) if prior_scores else overall_avg
        trend_delta = round(latest-previous,1) if prior_scores else None
    else:
        trend_delta = None

    if count == 0:
        level = "Start with your first mock test"
        guidance = "Complete a published test while logged in. Your readiness view will be calculated from your own results."
    elif count < 5:
        level = "Early progress"
        guidance = "Complete at least five tests to build a more useful score pattern. Treat this early estimate as provisional."
    elif recent_avg >= 80:
        level = "Strong practice performance"
        guidance = "Maintain this level and review mistakes to improve consistency across subjects."
    elif recent_avg >= 60:
        level = "Developing readiness"
        guidance = "Prioritise the subjects below your overall average and practise timed tests."
    else:
        level = "Build your fundamentals"
        guidance = "Use topic-wise practice, revise explanations and retake tests to strengthen accuracy."

    # A broad planning band, not a prediction or guarantee of an actual exam result.
    margin = 5.0 if count >= 5 else 10.0
    score_band = {
        "lower": round(max(0.0, recent_avg-margin),1),
        "upper": round(min(100.0, recent_avg+margin),1)
    } if count else None

    return {
        "completed_tests": count,
        "recent_average": round(recent_avg,1),
        "overall_average": round(overall_avg,1),
        "best_score": round(best,1),
        "recent_range": {"low": round(low,1), "high": round(high,1)} if count else None,
        "consistency_indicator": round(consistency,1) if count else 0,
        "trend_delta": trend_delta,
        "score_planning_band": score_band,
        "readiness_level": level,
        "guidance": guidance,
        "subjects": [dict(r) for r in subjects],
        "recent_tests": attempts,
        "methodology": "Uses up to the 10 most recent completed tests from this student's account. The planning band is recent average ± a small buffer; it is not an actual exam score or rank prediction.",
        "rank_estimate": None,
        "rank_note": "A reliable rank estimate is not available because comparable, exam-specific cohort data is not currently collected."
    }

# Phase 3.21: Smart Revision & Memory System
class FlashcardCreateInput(BaseModel):
    front: str = Field(min_length=1, max_length=1200)
    back: str = Field(min_length=1, max_length=3000)
    subject: str = Field(default="General", max_length=120)
    topic: str = Field(default="", max_length=180)

class FlashcardReviewInput(BaseModel):
    rating: str

@app.get("/api/student/flashcards")
def list_student_flashcards(request: Request):
    sid = require_student(request)
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS student_flashcards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                front TEXT NOT NULL,
                back TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'General',
                topic TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL,
                interval_days INTEGER NOT NULL DEFAULT 0,
                review_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        rows = conn.execute("""
            SELECT * FROM student_flashcards
            WHERE student_id=? ORDER BY due_date,id DESC LIMIT 300
        """, (sid,)).fetchall()
    return {"cards":[dict(r) for r in rows]}

@app.post("/api/student/flashcards")
def create_student_flashcard(item: FlashcardCreateInput, request: Request):
    sid = require_student(request)
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS student_flashcards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                front TEXT NOT NULL, back TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'General',
                topic TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL,
                interval_days INTEGER NOT NULL DEFAULT 0,
                review_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur = conn.execute("""
            INSERT INTO student_flashcards(student_id,front,back,subject,topic,due_date)
            VALUES(?,?,?,?,?,?)
        """, (sid,item.front.strip(),item.back.strip(),item.subject.strip() or "General",
              item.topic.strip(),time.strftime("%Y-%m-%d")))
        card_id = cur.lastrowid
    return {"ok":True,"id":card_id}

@app.post("/api/student/flashcards/{card_id}/review")
def review_student_flashcard(card_id: int, item: FlashcardReviewInput, request: Request):
    sid = require_student(request)
    intervals = {"again":0, "hard":1, "good":3, "easy":7}
    if item.rating not in intervals:
        raise HTTPException(400,"Rating must be again, hard, good or easy")
    days = intervals[item.rating]
    due = time.strftime("%Y-%m-%d", time.localtime(time.time()+days*86400))
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS student_flashcards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                front TEXT NOT NULL, back TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'General',
                topic TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL,
                interval_days INTEGER NOT NULL DEFAULT 0,
                review_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur = conn.execute("""
            UPDATE student_flashcards
            SET due_date=?, interval_days=?, review_count=review_count+1
            WHERE id=? AND student_id=?
        """,(due,days,card_id,sid))
        if not cur.rowcount:
            raise HTTPException(404,"Flashcard not found")
    return {"ok":True,"due_date":due,"interval_days":days}

@app.delete("/api/student/flashcards/{card_id}")
def delete_student_flashcard(card_id: int, request: Request):
    sid = require_student(request)
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS student_flashcards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                front TEXT NOT NULL, back TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'General',
                topic TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL,
                interval_days INTEGER NOT NULL DEFAULT 0,
                review_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur=conn.execute("DELETE FROM student_flashcards WHERE id=? AND student_id=?",(card_id,sid))
        if not cur.rowcount:
            raise HTTPException(404,"Flashcard not found")
    return {"ok":True}

