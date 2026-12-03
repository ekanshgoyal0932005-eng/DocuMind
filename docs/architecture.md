# DocuMind Architecture & Security Design

## 1. Service Boundaries

DocuMind uses a clean **modular service-based architecture**:

- **`api/v1/*`**: Thin FastAPI routers validating inputs via Pydantic v2 and delegating to services.
- **`services/storage_service.py`**: Sanitizes filenames, enforces file-size limits, validates extension + binary magic bytes (`%PDF-`, ZIP/DOCX `[Content_Types].xml`), and stores files in workspace-scoped paths (`storage/{workspace_id}/{document_id}/`).
- **`parsers/`**: Implements `BaseParser` and `ParserRegistry`. `PdfParser` uses PyMuPDF (`fitz`) with automatic `RapidOCR` fallback for scanned pages; `DocxParser` preserves headings and formats tables as Markdown.
- **`services/ingestion_service.py`**: Runs asynchronous ingestion stages (`parsing` → `ocr` → `chunking` → `embedding` → `summarizing` → `ready`), persisting page previews to MongoDB and chunk vectors to Qdrant.
- **`services/ai_service.py`**: Abstracts LLM and embedding calls through **LiteLLM**, defaulting to **Google Gemini** (`gemini/gemini-2.5-flash` and `gemini/gemini-2.5-pro`) while remaining extensible to OpenAI and Anthropic Claude via model configuration.
- **`services/rag_service.py`**: Embeds user questions, runs user/workspace-filtered Qdrant similarity search (with MongoDB page-text fallback), wraps retrieved excerpts in `<document_chunk>` boundaries to mitigate prompt injection, streams SSE events (`citations`, `token`, `done`), and persists conversation turns.
- **`services/intelligence_service.py`**: Produces structured JSON outputs for summaries, entity extraction, multi-document comparisons, and comprehension quizzes with grading.

## 2. Security & Multi-Tenant Isolation

1. **JWT Verification**: Clerk session tokens are verified via `PyJWT` + JWKS (`CLERK_JWKS_URL`) with signature, expiration, and issuer checks.
2. **Ownership Enforcement**: Every MongoDB query includes `user_id` (and `workspace_id` where applicable). Every Qdrant query enforces a mandatory `Filter` on `user_id` and `workspace_id`. Cross-user access returns `404 Not Found`.
3. **Upload Hardening**: Rejects empty files, oversized files (`413`), disallowed extensions (`415`), and spoofed file headers (`400`). Serves stored files with `X-Content-Type-Options: nosniff`.
4. **Cascading Cleanup**: Deleting a document removes its Qdrant vectors, stored binary files, and MongoDB document record.
