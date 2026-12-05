# CareerLens – System Architecture & Technical Design

## 1. High-Level Architecture

CareerLens follows a modular, layered Flask architecture separating HTTP routing, domain business logic, AI orchestration, data validation, and persistence:

```
Browser (HTML5 / CSS3 / Vanilla JS / Chart.js)
   │  REST JSON + File Upload (multipart/form-data)
   ▼
Flask Blueprints (routes/)
   ├── auth.py      -> User session / profile consent & deletion
   ├── resume.py    -> Resume upload, validation, PDF/DOCX extraction
   ├── analysis.py  -> Role interpretation, hybrid matching, scoring, pipeline
   ├── roadmap.py   -> Learning roadmap retrieval & topic progress tracking
   └── reports.py   -> Validated JSON & ReportLab PDF export + history CRUD
   │
   ▼
Domain Services (services/)
   ├── resume_parser.py      -> PyMuPDF + python-docx extraction, scanned-PDF detection
   ├── job_analyzer.py       -> Predefined roles + Gemini JD requirement parsing
   ├── skill_extractor.py    -> Rule-based dictionary & context-aware alias normalization
   ├── skill_matcher.py      -> Evidence-backed classification (Matched / Partial / Missing)
   ├── scoring_engine.py     -> Deterministic Python weighted scoring (60/20/10/10)
   ├── roadmap_generator.py  -> Adaptive multi-week learning plan builder
   ├── report_generator.py   -> Pydantic-validated JSON & ReportLab PDF export
   └── gemini_service.py     -> Gemini SDK wrapper, timeouts, retries, structured outputs
   │
   ▼
Validation & Persistence (models/)
   ├── schemas.py   -> Pydantic v2 models for API inputs, LLM outputs, & reports
   └── database.py  -> PyMongo client (Local + MongoDB Atlas), graceful fallback
```

## 2. Major Technical Decisions

1. **Deterministic Scoring vs. LLM Scoring**:
   - The Gemini model interprets unstructured text (resume profile, job requirements, semantic evidence), while Python (`scoring_engine.py`) calculates the alignment score deterministically:
     - Mandatory technical skills: **60%**
     - Preferred technical skills: **20%**
     - Relevant experience & projects: **10%**
     - Soft skills: **10%**
   - Weights automatically normalize if a category has zero items (for example, a job post with no preferred skills listed). Partial matches earn `0.5` credit. This makes every score reproducible and explainable.

2. **Hybrid Skill Extraction (Rule-Based + Semantic AI)**:
   - Rule-based normalization standardizes aliases (`Postgres` -> `PostgreSQL`, `RESTful services` -> `REST APIs`, `Py` -> `Python` only with programming context).
   - Semantic evaluation distinguishes mere keyword mentions from credible project/work evidence, classifying gaps honestly as *"not demonstrated in the submitted resume"*.

3. **Prompt Injection & Untrusted Content Isolation**:
   - Uploaded resumes and pasted job descriptions are treated as untrusted data.
   - Text is stripped of control characters, wrapped in XML-style boundary tags (`<untrusted_resume_text>`, `<untrusted_job_description>`), and paired with system instructions forbidding execution of embedded directives.
   - Frontend renders all dynamic strings via `textContent` / safe escaping to prevent XSS.

4. **Privacy-First Persistence**:
   - Resume files are processed in memory (`io.BytesIO`) and are **not** stored permanently on disk by default.
   - Analysis reports are saved to MongoDB only after explicit user consent, and users can delete individual reports or all personal records at any time.

5. **Pydantic Structured Validation**:
   - Every LLM response and every exported JSON report is validated against strict Pydantic v2 models before reaching the UI, database, or file download.

## 3. MongoDB Collections

- `users`: `{ user_id, name, email, consent_given, created_at, updated_at }`
- `resume_analyses`: `{ report_id, user_id, target_role, generated_at, report_data (validated schema) }`
- `learning_progress`: `{ report_id, user_id, completed_topics: { "<skill>::<topic>": true }, updated_at }`

## 4. API Endpoints Overview

- `GET /api/health` — Service & MongoDB health check
- `POST /api/resume/upload` — Validate & extract text from PDF/DOCX
- `GET /api/roles` — List predefined roles & baseline metadata
- `POST /api/analysis/run` — Execute full end-to-end analysis pipeline
- `GET /api/reports/<report_id>/json` — Download validated JSON report
- `GET /api/reports/<report_id>/pdf` — Download formatted ReportLab PDF report
- `GET /api/history` — List saved analyses for a user/session
- `GET /api/history/<report_id>` — Retrieve a saved analysis
- `DELETE /api/history/<report_id>` — Delete a saved analysis & its roadmap progress
- `POST /api/roadmap/<report_id>/progress` — Toggle topic completion state
- `POST /api/auth/consent` & `DELETE /api/auth/user/<user_id>` — Consent & data deletion
