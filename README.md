# DocuMind — AI-Powered Document Intelligence SaaS Platform

**DocuMind** is a multi-tenant AI document intelligence SaaS platform built with **React + TypeScript + Vite**, **FastAPI**, **MongoDB**, **Qdrant**, **LiteLLM (Google Gemini primary)**, and **Clerk Authentication**. Upload PDFs (native or scanned via OCR) and Word documents (`.docx`), inspect them in a multi-pane workbench, map cross-document intelligence with **Knowledge Impact Radar**, and query your corpus with **streaming RAG answers anchored to clickable page-level citations**.

---

## Key Features

- **Dark-First Enterprise UI**: Sophisticated midnight-navy (`#090D18` / `#111827` / `#172033`) and electric-violet/cyan (`#8B5CF6` / `#38BDF8`) design system inspired by Linear, Notion, and Stripe, with polished light mode support and Framer Motion micro-interactions.
- **Knowledge Impact Radar (Standalone Feature)**: Analyzes all indexed documents in a workspace across 5 corpus axes (`Coverage`, `Connectivity`, `Actionability`, `Consistency`, `Verification`), surfaces cross-document connections & topic clusters, ranks document centrality, and identifies high-impact risks, contradictions, dependencies, and coverage gaps.
- **Multi-Pane Document Workbench**: Interactive `PDF.js` canvas viewer and paginated DOCX text viewer paired with:
  - **Context Rail**: Clickable **Document Outline**, **Metadata**, and **Related Documents**.
  - **Streaming AI Chat**: SSE-streamed RAG responses with clickable `[1] p.X` citations and highlighted evidence.
  - **Automatic Summarization**, **Entity & Action Item Extraction**, and **Interactive Comprehension Quizzes**.
- **Real-Time Analytics Dashboard & Activity Timeline**: Live workspace velocity chart (7-day uploads & AI queries), format/pipeline distribution, recently accessed documents, AI insights, Knowledge Impact Radar summary, and full chronological `/activity` log.
- **Multi-Document Comparison & Semantic Search**: Side-by-side structured comparison across 2–5 documents and Qdrant vector similarity search with keyword fallback.
- **Production Hardening**: Clerk RS256 JWKS verification (Google OAuth supported), strict `user_id` + `workspace_id` isolation in MongoDB and Qdrant, magic-byte & DOCX zip-bomb upload validation, per-user sliding-window API rate limiting, Nginx `client_max_body_size 30m`, and startup recovery for interrupted ingestion jobs.

---

## Architecture Overview

```text
DocuMind/
├── frontend/                   # React + TypeScript + Vite + Tailwind + shadcn/ui
│   ├── src/
│   │   ├── components/         # AppShell, DashboardCharts, DocumentViewer, ChatPanel, IntelligenceTabs
│   │   ├── pages/              # Dashboard, Documents, DocumentWorkbench, Chat, Compare, Search, Radar, Activity, Settings
│   │   ├── stores/             # Zustand UI state (workspace, viewer page, citation target)
│   │   └── lib/                # Typed API + SSE client, Clerk safe auth wrapper
│   ├── e2e/                    # Playwright end-to-end tests
│   └── Dockerfile
├── backend/                    # Python 3.12 + FastAPI + Pydantic v2
│   ├── app/
│   │   ├── api/v1/             # REST + SSE endpoints (workspaces, documents, chat, intelligence, radar)
│   │   ├── core/               # Settings, Clerk JWKS verification, sliding-window rate limiter, logging
│   │   ├── db/                 # MongoDB (Motor) & Qdrant async managers with dimension validation
│   │   ├── parsers/            # Modular BaseParser, PdfParser (PyMuPDF+OCR), DocxParser, Chunker
│   │   └── services/           # Storage, Document, Ingestion, AI (LiteLLM), RAG, Intelligence, Radar, Activity
│   ├── tests/                  # Pytest unit, API integration, security & isolation suite
│   └── Dockerfile
├── docs/
│   └── architecture.md         # Detailed architecture & security notes
└── docker-compose.yml          # MongoDB 7 + Qdrant + optional full-stack containers
```

---

## Quick Start (Local Development)

### 1. Start Databases (MongoDB + Qdrant)

```bash
docker compose up -d mongodb qdrant
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` (and optionally `frontend/.env.local` and `backend/.env`):

```bash
cp .env.example .env
```

Required keys for full production features:
- `GEMINI_API_KEY`: Google Gemini API key for LLM completions, RAG chat, summaries, entities, comparisons, quizzes, Radar enrichment, and embeddings.
- `VITE_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `CLERK_JWKS_URL`, `CLERK_ISSUER`: Clerk credentials (enable Google OAuth in your Clerk dashboard).
- *Optional local preview*: For local development without Clerk keys, set `ALLOW_DEV_AUTH_FALLBACK=true` in `backend/.env` (strictly forbidden when `APP_ENV=production`).

### 3. Run the Backend API

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

API docs are available at `http://localhost:8000/docs`.

### 4. Run the Frontend App

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## Running Tests & Quality Checks

### Backend (Pytest + Ruff)

```bash
cd backend
pytest -v
ruff check app
```

### Frontend (Vitest + TypeScript Build + Playwright)

```bash
cd frontend
npm run test
npm run build
npm run test:e2e
```
