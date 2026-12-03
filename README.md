# DocuMind — AI-Powered Document Intelligence Platform

**DocuMind** is a multi-tenant AI document intelligence SaaS platform built with **React + TypeScript + Vite**, **FastAPI**, **MongoDB**, **Qdrant**, **LiteLLM (Google Gemini primary)**, and **Clerk Authentication**. Upload PDFs (native or scanned via OCR) and Word documents (`.docx`), inspect them in a split-screen workbench, and query them with **streaming RAG answers anchored to clickable page-level citations**.

---

## Key Features

- **Authentication & Multi-Workspace Isolation**: Clerk authentication with Google OAuth support and strict `user_id` + `workspace_id` isolation across MongoDB and Qdrant vector queries.
- **Drag-and-Drop Document Ingestion**: Validated PDF & DOCX upload (extension, size, and binary magic-byte verification) with live pipeline status (`parsing` → `ocr` → `chunking` → `embedding` → `summarizing` → `ready`).
- **OCR & Modular Parsers**: Page-accurate PDF extraction via PyMuPDF, structured DOCX parsing (headings + Markdown tables) via `python-docx`, automatic RapidOCR fallback on scanned PDF pages, and an extensible `BaseParser` registry for future PPTX/XLSX formats.
- **Split-Screen Document Workbench**: Interactive `PDF.js` canvas viewer and paginated DOCX text viewer paired side-by-side with:
  - **Streaming AI Chat**: SSE-streamed RAG responses with clickable `[1] p.X` citations that navigate directly to the cited page and highlight the source snippet.
  - **Automatic Summarization**: Executive overview, key takeaways, and topic tags.
  - **Entity & Key Info Extraction**: People, organizations, dates, monetary values, locations, key terms, and action items.
  - **Interactive Comprehension Quizzes**: AI-generated multiple-choice quizzes with difficulty levels, instant grading, explanations, and page references.
- **Multi-Document Comparison**: Side-by-side structured comparison across 2–5 documents covering executive summary, similarities, differences, and a metric matrix.
- **Semantic Search & Filtering**: Vector similarity search via Qdrant (with keyword fallback), tag editing, renaming, reprocessing, and cascading delete.
- **Modern SaaS UI**: Linear/Notion/Stripe-inspired design system with light/dark themes, Framer Motion transitions, skeleton loaders, toast notifications, and responsive desktop/tablet/mobile layouts.

---

## Architecture Overview

```text
DocuMind/
├── frontend/                   # React 18 + TypeScript + Vite + Tailwind + shadcn/ui
│   ├── src/
│   │   ├── components/         # UI primitives, AppShell, DocumentViewer, ChatPanel, IntelligenceTabs
│   │   ├── pages/              # Dashboard, Documents, DocumentWorkbench, Chat, Compare, Search, Settings
│   │   ├── stores/             # Zustand UI state (active workspace, viewer page, citation target)
│   │   └── lib/                # Typed API + SSE client, Clerk safe auth wrapper
│   ├── e2e/                    # Playwright end-to-end tests
│   └── Dockerfile
├── backend/                    # Python 3.12 + FastAPI + Pydantic v2
│   ├── app/
│   │   ├── api/v1/             # REST + SSE endpoints (workspaces, documents, chat, intelligence)
│   │   ├── core/               # Settings, Clerk JWKS verification, structured logging
│   │   ├── db/                 # MongoDB (Motor) & Qdrant async managers
│   │   ├── parsers/            # Modular BaseParser, PdfParser (PyMuPDF+OCR), DocxParser, Chunker
│   │   └── services/           # Storage, Document, Ingestion, AI (LiteLLM), RAG, Intelligence
│   ├── tests/                  # Pytest unit, API integration, and tenant-isolation tests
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
- `GEMINI_API_KEY`: Google Gemini API key for LLM completions, RAG chat, summaries, entities, comparisons, quizzes, and embeddings.
- `VITE_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `CLERK_JWKS_URL`, `CLERK_ISSUER`: Clerk credentials (enable Google OAuth in your Clerk dashboard).
- *Optional local preview*: For offline/local UI preview without Clerk keys, set `ALLOW_DEV_AUTH_FALLBACK=true` in `backend/.env` (strictly disabled in `APP_ENV=production`).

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
