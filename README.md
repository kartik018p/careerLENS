# CareerLens — AI-Powered Resume Intelligence & Career Skill Gap Analyzer

CareerLens is a modular full-stack web application built with **Python, Flask, MongoDB, Gemini Structured Outputs, Pydantic, PyMuPDF, ReportLab, and Chart.js**. It evaluates how well a candidate's resume aligns with a target job role or custom job description, explains skill matches and gaps using concrete resume evidence, computes a transparent deterministic alignment score, and generates an adaptive multi-week learning roadmap.

---

## Key Capabilities

1. **In-Memory Resume Extraction (PDF & DOCX)**
   - Uses **PyMuPDF (`pymupdf`)** for PDFs and **python-docx** for Word documents (including tables).
   - Validates file extensions, headers, empty files, oversized files (5 MB default), and detects scanned/image-only PDFs cleanly with an explicit message that OCR is not enabled.
   - Processes uploaded files strictly in memory (`io.BytesIO`) without permanently storing original resumes.

2. **Predefined & Custom Role Interpretation**
   - Supports 10 predefined engineering and data roles (*Python Developer, Backend Developer, Full Stack Developer, Data Analyst, Data Scientist, Machine Learning Engineer, Software Engineer, DevOps Engineer, Cloud Engineer, Database Developer*) plus custom job descriptions.
   - Separates mandatory technical skills, preferred skills, soft skills, and experience expectations.

3. **Hybrid Skill Extraction & Evidence-Backed Matching**
   - Combines rule-based alias normalization (`services/skill_extractor.py`) with Gemini semantic evaluation (`services/skill_matcher.py`).
   - Context-aware rules prevent ambiguous abbreviations (e.g., `py` only maps to `Python` when programming context is present).
   - Classifies every requirement as **Matched**, **Partial**, or **Missing** with factual resume citations and honest gap explanations.

4. **Deterministic Python Scoring Engine**
   - Alignment scores are calculated deterministically in Python (`services/scoring_engine.py`), never guessed by the LLM:
     - **60%** Mandatory Technical Skills
     - **20%** Preferred Technical Skills
     - **10%** Relevant Experience & Projects
     - **10%** Soft Skills
   - Partial matches receive `0.5` credit, and weights normalize automatically when any category has zero items.

5. **Adaptive Multi-Week Learning Roadmap & Progress Tracking**
   - Generates tailored beginner/intermediate topics, weekly learning stages, exercises, and mini-projects for missing and partially matched skills while skipping fundamentals already demonstrated in the resume.
   - Interactive dashboard built with Vanilla JS and **Chart.js** (Doughnut distribution, Category bar chart, Priority breakdown chart).

6. **Validated JSON & PDF Reporting + Consent-Gated History**
   - Strict **Pydantic v2** validation (`models/schemas.py`) for AI outputs and exported JSON.
   - Formatted PDF downloads generated with **ReportLab** (`services/report_generator.py`).
   - MongoDB persistence (`users`, `resume_analyses`, `learning_progress`) strictly requires user consent, with one-click deletion of individual reports or all user data.

---

## Project Structure

```text
CareerLens/
├── app.py                        # Flask application factory, ProxyFix, security headers, rate limiter
├── wsgi.py                       # Production WSGI entry point (Gunicorn / Waitress)
├── config.py                     # Environment-driven configuration & TestConfig
├── requirements.txt              # Python dependencies
├── Dockerfile                    # Non-root production container with healthcheck
├── Procfile                      # PaaS start command (Render / Railway / Heroku)
├── .env.example                  # Sample environment configuration
├── ARCHITECTURE.md               # System architecture & technical decisions
├── routes/
│   ├── auth.py                   # Consent & user data deletion APIs
│   ├── resume.py                 # Resume upload & PDF/DOCX extraction API
│   ├── analysis.py               # Role listing & end-to-end analysis pipeline API
│   ├── roadmap.py                # Roadmap topic progress tracking API
│   └── reports.py                # Validated JSON/PDF export & history CRUD APIs
├── services/
│   ├── gemini_service.py         # Gemini SDK wrapper, timeouts, retries, Pydantic validation
│   ├── resume_parser.py          # PyMuPDF + python-docx extraction & sanitization
│   ├── job_analyzer.py           # Predefined roles & JD requirement extraction
│   ├── skill_extractor.py        # Rule-based taxonomy & context-aware normalizer
│   ├── skill_matcher.py          # Hybrid semantic + rule-based comparison
│   ├── scoring_engine.py         # Deterministic 60/20/10/10 Python scoring engine
│   ├── roadmap_generator.py      # Adaptive multi-week learning plan generator
│   └── report_generator.py       # Validated JSON & ReportLab PDF export builder
├── models/
│   ├── schemas.py                # Pydantic v2 models for requests, AI outputs, & reports
│   └── database.py               # PyMongo manager (Local + Atlas) with graceful fallback
├── prompts/
│   ├── job_analysis_prompt.py    # Prompt & injection guards for JD analysis
│   ├── resume_analysis_prompt.py # Prompt & injection guards for resume extraction/matching
│   └── roadmap_prompt.py         # Adaptive roadmap prompt
├── templates/
│   ├── base.html
│   ├── index.html                # Landing page
│   ├── upload.html               # Resume upload & text preview
│   ├── analysis.html             # Role selection & custom JD setup
│   ├── dashboard.html            # Analytics, Chart.js charts, skill table & roadmap
│   └── history.html              # Saved history & privacy controls
├── static/
│   ├── css/styles.css
│   ├── js/                       # common.js, upload.js, analysis.js, dashboard.js, history.js
│   └── images/logo.svg
└── tests/
    ├── test_resume_parser.py
    ├── test_skill_matcher.py
    ├── test_scoring.py
    └── test_api.py
```

---

## Setup & Installation

### 1. Prerequisites
- Python 3.10+
- A Gemini API key
- MongoDB (local Community Server or MongoDB Atlas free cluster)

### 2. Install Dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your credentials:
```bash
cp .env.example .env
```

Sample `.env`:
```ini
FLASK_ENV=development
FLASK_DEBUG=0
SECRET_KEY=your-long-random-secret-key
PORT=5000

GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-4-hydrogen
GEMINI_TIMEOUT_SECONDS=45
GEMINI_MAX_RETRIES=2

# Local MongoDB or MongoDB Atlas SRV URI
MONGO_URI=mongodb://localhost:27017
MONGO_DB_NAME=careerlens
MONGO_TIMEOUT_MS=3000

MAX_UPLOAD_MB=5
RATELIMIT_ENABLED=1
```

### 4. MongoDB Setup
- **Local MongoDB:** Start `mongod` on port `27017` and keep `MONGO_URI=mongodb://localhost:27017`.
- **MongoDB Atlas:** Create a cluster, whitelist your IP, create a database user, and set `MONGO_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority`.
- Collections (`users`, `resume_analyses`, `learning_progress`) and indexes are created automatically on connection.
- If MongoDB is temporarily offline, CareerLens still runs analyses and exports JSON/PDF reports while returning a clear `503` message for history persistence endpoints.

---

## Running & Testing

### Start the Development Server
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your browser.

### Run the Automated Test Suite
```bash
pytest -v
```
Tests run cleanly in isolation using `mongomock` and mock Gemini responses (no external API calls or local MongoDB daemon required).

---

## REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Check Flask, MongoDB connectivity, and Gemini configuration status |
| `POST` | `/api/resume/upload` | Validate & extract text from PDF/DOCX (`multipart/form-data`, field `file`) |
| `GET` | `/api/roles` | List the 10 supported predefined target roles |
| `POST` | `/api/analysis/run` | Run full extraction, matching, deterministic scoring, & roadmap pipeline |
| `POST` | `/api/reports/export/json` | Validate and download a JSON report from payload |
| `POST` | `/api/reports/export/pdf` | Generate and download a ReportLab PDF report from payload |
| `GET` | `/api/reports/<report_id>/json` | Download validated JSON for a saved MongoDB report |
| `GET` | `/api/reports/<report_id>/pdf` | Download formatted PDF for a saved MongoDB report |
| `POST` | `/api/history/save` | Save a validated report to MongoDB (requires `consent_given: true`) |
| `GET` | `/api/history?user_id=...` | List saved analyses for a user session |
| `GET` | `/api/history/<report_id>` | Retrieve a full saved analysis report |
| `DELETE` | `/api/history/<report_id>` | Delete a saved report and its roadmap progress |
| `GET` / `POST` | `/api/roadmap/<report_id>/progress` | Fetch or toggle completion of roadmap topics |
| `POST` | `/api/auth/consent` | Store/update user consent settings |
| `DELETE` | `/api/auth/user/<user_id>` | Permanently delete user profile, all saved analyses, and progress |

---

## Production Deployment

CareerLens includes production-ready deployment files:
- [`wsgi.py`](wsgi.py) — WSGI entry point (`wsgi:app`)
- [`Procfile`](Procfile) — Gunicorn configuration with `--timeout 120` for Gemini pipeline calls
- [`Dockerfile`](Dockerfile) — Non-root `python:3.12-slim` image with `/api/health` healthcheck

### Option 1: Render / Railway (PaaS)
1. Push the repository to GitHub (`.gitignore` excludes `.env`, `.venv`, and runtime caches).
2. Create a new Web Service pointing to the repo.
3. Render/Railway will install `requirements.txt` and detect `Procfile` (`gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`).
4. Set environment variables in the platform dashboard:
   - `FLASK_ENV=production`
   - `FLASK_DEBUG=0`
   - `SECRET_KEY=<random-64-char-secret>`
   - `GEMINI_API_KEY=<your-gemini-key>`
   - `GEMINI_MODEL=gemini-4-hydrogen`
   - `MONGO_URI=<your-mongodb-atlas-srv-uri>`
   - `CORS_ORIGINS=https://your-app-domain.onrender.com`

### Option 2: Docker
```bash
docker build -t careerlens:latest .
docker run -d -p 5000:5000 --env-file .env --name careerlens careerlens:latest
```

### Option 3: Direct WSGI Server
- **Linux (Gunicorn):** `gunicorn wsgi:app --bind 0.0.0.0:5000 --workers 2 --threads 4 --timeout 120`
- **Windows (Waitress):** `waitress-serve --host=0.0.0.0 --port=5000 wsgi:app`
