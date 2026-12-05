# DocuMind Architecture & Security Design

## 1. Service Boundaries

DocuMind uses a modular service-based architecture:

- **`api/v1/*`**: Thin FastAPI routers validating inputs via Pydantic v2 and delegating to services.
- **`core/rate_limit.py`**: Async sliding-window per-user rate limiter (`429 Too Many Requests` + `Retry-After`) protecting upload, chat streaming, intelligence, and Radar scan routes.
- **`services/storage_service.py`**: Sanitizes filenames, enforces file-size limits, validates extension + binary magic bytes (`%PDF-`, ZIP/DOCX `[Content_Types].xml` + `word/document.xml` + zip-bomb entry/ratio limits), prevents symlink traversal, and writes files atomically.
- **`parsers/`**: Implements `BaseParser` and `ParserRegistry`. `PdfParser` uses PyMuPDF (`fitz`) with automatic `RapidOCR` fallback for scanned pages; `DocxParser` preserves headings and formats tables as Markdown.
- **`services/ingestion_service.py`**: Runs asynchronous ingestion stages (`parsing` → `ocr` → `chunking` → `embedding` → `summarizing` → `ready`), persists page previews to MongoDB, upserts chunk vectors to Qdrant, and recovers stale interrupted jobs on startup (`recover_stale_documents`).
- **`services/ai_service.py`**: Abstracts LLM and embedding calls through **LiteLLM**, defaulting to **Google Gemini** while remaining extensible to OpenAI and Anthropic Claude via model configuration.
- **`services/rag_service.py`**: Embeds user questions, runs user/workspace-filtered Qdrant similarity search (with MongoDB keyword fallback), wraps retrieved excerpts in untrusted-data JSON framing, streams SSE events (`citations`, `token`, `done`, `error`), and persists conversation turns.
- **`services/intelligence_service.py`**: Produces structured JSON outputs for summaries, entity extraction, multi-document comparisons, and comprehension quizzes with grading.
- **`services/radar_service.py`**: Computes Knowledge Impact Radar 5-axis telemetry, cross-document concept connections, topic clusters, document impact centrality, deterministic gap signals, and AI-enriched risk/contradiction signals.
- **`services/activity_service.py`**: Records and queries chronological workspace events (`upload`, `processing`, `chat`, `intelligence`, `radar`, `workspace`).

## 2. Security & Multi-Tenant Isolation

1. **JWT Verification**: Clerk session tokens are verified via `PyJWT` + JWKS (`CLERK_JWKS_URL`) with signature, expiration, and issuer checks. Production startup rejects `ALLOW_DEV_AUTH_FALLBACK=true` or missing `CLERK_JWKS_URL`.
2. **Ownership Enforcement**: Every MongoDB query includes `user_id` (and `workspace_id` where applicable). Every Qdrant query enforces a mandatory `Filter` on `user_id` and `workspace_id`. Cross-user access returns `404 Not Found`.
3. **Server-Enforced Model Routing**: Client requests cannot select arbitrary model providers; `RagService` and `IntelligenceService` strictly enforce server-configured models.
4. **Qdrant Dimension Validation**: `QdrantManager.ensure_collection()` validates that any pre-existing collection matches `EMBEDDING_DIMENSION` at startup.
5. **Upload & Proxy Hardening**: Rejects empty files, oversized files (`413`), disallowed extensions (`415`), and spoofed file headers (`400`). Nginx sets `client_max_body_size 30m` and security headers.
6. **Cascading Cleanup**: Deleting a document removes its Qdrant vectors, stored binary files, and MongoDB document record.
