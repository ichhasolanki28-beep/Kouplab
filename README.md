# KoupLab — Phase 1 foundation

A responsive competitive-exam learning portal built with FastAPI, SQLite, HTML, CSS and JavaScript.

## Included in this starter
- Homepage with Daily News + Exam Current Affairs areas
- Advertisement placeholders: banner and sidebar
- Seven subject cards
- Subject → Chapter → Topic browsing API and starter UI
- Free test section placeholders
- Latest study material section
- SQLite database with starter subject data and sample Computer Fundamentals chapter
- API endpoints for subjects, chapters/topics, published news, ads and health check

## Run locally

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and API docs at http://127.0.0.1:8000/docs.

## Important current limitations
- News and advertisements are placeholders until an admin interface and publishing workflow are built.
- Test cards are design placeholders; the MCQ engine is planned for a later phase.
- No login, student accounts, payment, or tracking is included.
- Add only news you have verified and have permission to republish; link to original sources where appropriate.

## Next phase
Build a secure admin dashboard to create subjects, chapters, topics, notes, YouTube links, news items and ad placements. Then implement the free MCQ test engine.
