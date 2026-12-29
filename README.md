# IntelliDocs AI

[![Tests](https://github.com/adithi-kr/IntelliDocs-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/adithi-kr/IntelliDocs-AI/actions/workflows/tests.yml)

Upload a PDF and get study notes, flashcards and a quiz, then ask questions and see the pages the answers came from.

![Search inside every PDF, with page numbers](docs/screenshots/search.png)

## Problem statement

Lecture PDFs are long, and reading them again is a weak way to revise. General AI chatbots can summarise them, but don't show where an answer came from, and don't remember what a student keeps getting wrong.

## Objectives

- Turn a PDF into material that makes students practise, not just read.
- Base answers on the document, and show the pages so they can be checked.
- Bring weak questions back at the right time.
- Stay usable when the AI is slow, busy or returns broken output.

## Key features

- **Study pack:** summary, notes, key points, viva flashcards and an MCQ quiz, written in the background with live progress.
- **Chat with page numbers:** finds the best-matching passages, answers from them, and lets you open the original text.
- **Search inside every PDF**, with the page and matching words highlighted.
- **Revision:** quiz questions return after 1, 3, 7, 14 and 30 days. A wrong answer starts again.
- **Retry:** only the sections the AI failed on are written again.
- **Accounts:** private libraries and a daily AI limit per user.
- Notes as a PDF download, and a dark theme.

## Technology stack

| Layer | Used |
| --- | --- |
| Frontend | React 19, Vite, React Router, Axios |
| Backend | Python, FastAPI, SQLAlchemy, Pydantic |
| Database and search | SQLite, FTS5 |
| AI | Any model on OpenRouter, through the OpenAI client |
| PDF | pypdf (reading), ReportLab (download) |
| Security | JWT logins, Argon2 password hashes |
| Testing | pytest, oxlint, GitHub Actions |

## System architecture

```mermaid
flowchart LR
    U[React app] -->|REST + JWT| API[FastAPI routers]
    API -->|upload: save, queue job| DB[(SQLite)]
    W[Worker threads] -->|take job, save each section| DB
    W --> AI[OpenRouter]
    API -->|search| F[[FTS5 index]]
    F --- DB
    API -->|question + best passages| AI
```

- **Background jobs.** An upload is answered at once, and worker threads write the pack. Jobs are stored in the database, so after a restart they continue with the missing sections. This is built for one server process.
- **Chat search.** BM25 ranking over word stems, written for this project. It is keyword search, not embeddings. Page numbers the AI invents are removed.
- **Broken AI output.** Quiz questions are requested as JSON, and any without four different options and one valid answer are dropped. Only temporary AI errors are tried again.

## Folder structure

```
backend/
  app/routers/      auth, upload, documents, chat, revision
  app/services/     jobs, AI calls, retrieval, search, quiz, limits, PDF
  app/models/       database tables
  evaluation/       chat search test: questions and script
  tests/            72 tests
frontend/
  src/pages/  src/components/  src/api/  src/utils/  src/styles/
.github/workflows/  tests, and frontend deployment to GitHub Pages
```

## Database design

```mermaid
erDiagram
    users ||--o{ documents : owns
    users ||--o{ usage : "daily counts"
    documents ||--o{ jobs : "written by"
    documents ||--o{ passages : "split into"
    documents ||--o{ cards : "quizzed by"
    cards ||--o{ reviews : "answered in"
    users { int id PK
        string username
        string email UK
        string password "hash" }
    documents { int id PK
        int user_id FK
        string filename
        string subject
        text content
        text notes
        int pages }
    jobs { int id PK
        int document_id FK
        string status
        json sections
        json written }
    passages { int id PK
        int document_id FK
        int page
        text text }
    cards { int id PK
        int document_id FK
        text question
        json options
        int answer
        int box
        date due_on }
    reviews { int id PK
        int card_id FK
        bool correct
        date answered_on }
    usage { int user_id PK
        date day PK
        string kind PK
        int count }
```

- A partial unique index allows only one unfinished job per document.
- `passages_fts` indexes the passages without storing the text twice, and triggers keep it in step.
- Deleting a document also deletes its jobs, passages, cards and reviews.

## Installation

Requires Python 3.13 or newer, Node.js 22 and an [OpenRouter](https://openrouter.ai) API key.

```bash
git clone https://github.com/adithi-kr/IntelliDocs-AI.git
cd IntelliDocs-AI/backend
python3 -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cd ../frontend && npm install
```

## Local setup

```bash
cd backend
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"      # use this as SECRET_KEY
```

Open `backend/.env` and fill in the two required values:

| Variable | Required | Purpose |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | yes | Notes, quizzes and chat |
| `SECRET_KEY` | yes | Signs login tokens; at least 32 characters |
| `OPENROUTER_MODEL` | no | AI model (default `openrouter/free`) |
| `DAILY_STUDY_PACKS`, `DAILY_QUESTIONS` | no | Daily limits per user (default 20 and 100) |
| `JOB_WORKERS` | no | Study packs written at the same time (default 2) |
| `TIMEZONE` | no | Decides when a new day starts (default `Asia/Kolkata`) |
| `EXTRA_ORIGINS` | no | More allowed website addresses, separated by commas |

## Run the app

In two terminals:

```bash
cd backend && source venv/bin/activate && uvicorn app.main:app --port 8000
cd frontend && npm run dev
```

Open http://localhost:5173. The API documentation is at http://127.0.0.1:8000/docs.

**GitHub Pages** hosts only the frontend. By default it talks to a backend on your own computer. To use a hosted one, set the repository variable `VITE_API_URL` and add the Pages address to `EXTRA_ORIGINS`.

## Screenshots

| Study desk | Upload |
| --- | --- |
| ![Study desk](docs/screenshots/dashboard.png) | ![Upload page](docs/screenshots/upload.png) |

| Study pack | Chat with page numbers | Revision |
| --- | --- | --- |
| _To be added: `docs/screenshots/study-pack.png`_ | _To be added: `docs/screenshots/chat.png`_ | _To be added: `docs/screenshots/revision.png`_ |

The documents shown are made up.

## Testing

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

The tests use a temporary database and a fake AI, so they need no key. They also run on GitHub after every push.

**Chat search quality** is measured separately with `python evaluation/evaluate.py uploads`, using 40 questions about two sets of course notes (36 pages). The PDFs are not in this repository, so the exact numbers can't be repeated without them.

| Word matching | Right page first | In the first 3 | MRR |
| --- | --- | --- | --- |
| Plurals only (before) | 80% | 100% | 0.89 |
| Word stems (now) | 85% | 100% | 0.92 |

This is a small test on short documents: a check for changes, not a general score.

## Future enhancements

- A hosted backend, so the public site works without a local server
- Text recognition for scanned PDFs, which can't be read yet
- Comparing embeddings with the current keyword search on the same questions
- Automated tests for the frontend

## Author and contributing

Built by **Adithi K R**, Computer Science student at New Horizon College of Engineering, Bangalore. GitHub: [@adithi-kr](https://github.com/adithi-kr)

Bug reports and suggestions are welcome as [issues](https://github.com/adithi-kr/IntelliDocs-AI/issues). For a code change, open an issue first, keep the pull request to one topic, and make sure `python -m pytest` in `backend` and `npm run lint` in `frontend` pass. To report a security problem, see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
