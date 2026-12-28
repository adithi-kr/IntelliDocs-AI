# IntelliDocs AI 📚

An AI study desk for students. Upload a PDF and get a **summary, study notes, key points, viva flashcards and an MCQ quiz**, then ask an AI tutor questions about it.

## Features
- PDF upload → AI-generated study pack (via OpenRouter), written in the background with live progress
- Viva flashcards (tap to reveal) and an MCQ quiz
- **Revision**: quiz questions come back after 1, 3, 7, 14 and 30 days; wrong answers start again
- **Search inside every PDF**, with the page number and matching words highlighted
- Chat with any document: finds the most relevant passages (BM25 retrieval), answers from them and cites the page numbers
- Failed AI sections can be retried without uploading again
- Download the notes as a PDF
- Accounts with JWT auth; each user only sees their own documents
- Light-blue / light-brown theme with a night mode, responsive on mobile

## Tech stack
**Frontend:** React 19, Vite, React Router, Axios, Bootstrap Icons
**Backend:** FastAPI, SQLAlchemy (SQLite), pypdf, ReportLab, PyJWT, OpenRouter API

## Run locally

**1. Backend** (http://127.0.0.1:8000)
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
echo "OPENROUTER_API_KEY=your_key_here" > .env
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))" >> .env
uvicorn app.main:app --reload --port 8000
```

**2. Frontend** (http://localhost:5173)
```bash
cd frontend
npm install
npm run dev
```

### Tests
```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```
The tests use a temporary database and a fake AI, so they need no API key.

### Chat search quality
```bash
python evaluation/evaluate.py uploads
```
Checks how often chat search finds the right page for the questions in `evaluation/questions.csv`. No AI is called. Results on 40 questions about two sets of course notes (36 pages):

| Word matching | Right page first | In the first 3 | MRR |
|---|---|---|---|
| Plurals only (before) | 80% | 100% | 0.89 |
| Word stems (now) | 85% | 100% | 0.92 |

This is a small test on short documents, so treat it as a check for changes, not as a general score.

### Environment variables (`backend/.env`)
| Variable | Required | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | yes | AI notes, quizzes and chat |
| `SECRET_KEY` | yes | Signs login tokens. Must be private and at least 32 characters |
| `OPENROUTER_MODEL` | no | AI model to use (default `openrouter/free`) |
| `DAILY_STUDY_PACKS`, `DAILY_QUESTIONS` | no | AI limits per user per day (default 20 and 100) |
| `TIMEZONE` | no | Decides when a new day starts (default `Asia/Kolkata`) |
| `EXTRA_ORIGINS` | no | Extra comma-separated CORS origins |

## GitHub Pages
Every push to `main` deploys the **frontend** to GitHub Pages (`.github/workflows/pages.yml`).
Pages only hosts static files, so the backend must run somewhere else:
- **Default:** the Pages site talks to a backend running on your own machine (`http://127.0.0.1:8000`). Start the backend first.
- **Hosted backend:** set a repository variable `VITE_API_URL` (Settings → Secrets and variables → Actions → Variables) to its URL, and add the Pages URL to `EXTRA_ORIGINS`.

## How it works
- **Background jobs:** an upload saves the PDF, adds a job to the database and answers at once. Worker threads write the sections and save each one as it finishes. After a restart, unfinished jobs continue with the missing sections. A unique index allows only one unfinished job per document. This is built for one server process.
- **AI failures:** only temporary errors (busy, timeout) are tried again, after 3 and then 10 seconds. Quiz questions are requested as JSON, and any without four different options and one valid answer are dropped.
- **Search:** an SQLite FTS5 index over the pages, kept in step by triggers. It needs SQLite.
- **Lists:** they skip the full text of each PDF, and dashboard totals are counted in SQL.

## Project structure
```
backend/   FastAPI app (routers, models, services)
frontend/  React + Vite app (pages, components, styles)
```
