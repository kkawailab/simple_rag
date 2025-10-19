# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A minimal Japanese RAG (Retrieval-Augmented Generation) system using FastAPI + Chroma + SentenceTransformers + Ollama. This is a local-first, offline-capable system that indexes documents from `docs/` directory (PDF/TXT/Markdown), performs vector search, and generates answers using local LLM.

**Architecture**: Single-file FastAPI application (app.py) with on-startup indexing, Chroma for vector storage, SentenceTransformers for embeddings, and Ollama for generation.

## Development Commands

### Setup & Installation
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Install Ollama separately: https://ollama.com/
ollama pull qwen2.5:3b  # or any preferred model
```

### Running the Application
```bash
# Method 1: Direct uvicorn
uvicorn app:app --host 0.0.0.0 --port 8000

# Method 2: Python entry point
python app.py

# With hot reload for development
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

### Testing the API
```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"このプロジェクトの目的は?"}'
```

## Architecture & Data Flow

### Startup Sequence
1. **On application start** (`build_index()` runs automatically):
   - Scans `docs/` for `*.md`, `*.txt`, `*.pdf` files
   - Extracts text (pypdf for PDFs, UTF-8 for text files)
   - Normalizes whitespace (`clean_text`)
   - Chunks text (default: 600 chars, 100 overlap)
   - Prepends filename to each chunk for context
   - Computes embeddings via SentenceTransformers (normalized)
   - Stores in Chroma with incremental ID check (only new chunks)

### Query Flow (`/ask` endpoint)
1. Receive question → embed with `query:` prefix (optimized for e5 models)
2. Chroma cosine search → top-k chunks (default: 4)
3. Build prompt with retrieved contexts + strict Japanese instructions
4. Send to Ollama chat API → generate answer
5. Return JSON: `{"answer": "...", "sources": ["file1.pdf", ...]}`

### Key Components

**Embedding Model** (`get_embedder()`):
- Default: `intfloat/multilingual-e5-small` (SentenceTransformers)
- Embeddings are normalized for cosine similarity via dot product
- Query embeddings use `query:` prefix for better retrieval

**Vector DB** (Chroma):
- Persistent storage at `./chroma_db` (configurable via `RAG_DB_DIR`)
- Collection name: `mini_rag`
- No auto-embedding function (manual control via `embed_batch`)
- Incremental indexing: checks existing IDs before adding

**Document Processing**:
- PDF: pypdf (PdfReader) - known limitation: some PDFs may need pdfminer.six
- Text files: UTF-8 with error ignore
- Chunking: character-based sliding window (no sentence splitting)
- Each chunk ID: `{md5_hash[:10]}-{chunk_index}`

**LLM Generation** (Ollama):
- Default: `qwen2.5:3b` (configurable)
- Uses `ollama.chat()` Python client (requires Ollama daemon running)
- Prompt engineering: strict Japanese, context-only answering, concise format

## Environment Configuration

All settings use `RAG_*` prefix and have sensible defaults:

- `RAG_DOC_DIR`: Document source directory (default: `./docs`)
- `RAG_DB_DIR`: Chroma persistence path (default: `./chroma_db`)
- `RAG_EMBED_MODEL`: SentenceTransformer model (default: `intfloat/multilingual-e5-small`)
- `RAG_LLM`: Ollama model name (default: `qwen2.5:3b`)
- `RAG_CHUNK_SIZE`: Characters per chunk (default: 600)
- `RAG_CHUNK_OVERLAP`: Overlap characters (default: 100)
- `RAG_TOP_K`: Number of chunks to retrieve (default: 4)
- `RAG_CORS_ALLOW_ORIGINS`: CORS origins (default: `*`)

See `.env.example` for reference.

## Important Implementation Details

### Indexing Strategy
- Runs on every application startup via module-level `build_index()` call
- Incremental only: checks existing IDs via `collection.get()` before adding
- No delete/update mechanism - to reset, delete `chroma_db/` directory
- Large document sets: consider separating indexing into batch job

### Japanese-Specific Optimizations
- Embedding model is multilingual-capable (e5-small)
- For better Japanese accuracy: upgrade to `intfloat/multilingual-e5-base` or `bge-m3`
- Prompt template emphasizes strict Japanese response format
- Chunk size (600 chars) chosen for Japanese text density

### Known Limitations & Workarounds
- **pypdf extraction failures**: Switch to `pdfminer.six` if needed (requires code change in `read_text()`)
- **Hallucination control**: Prompt instructs "answer 不明 if unknown" and "context-only"
- **No re-ranking**: Currently cosine-only; BM25 hybrid can be added as extension
- **Memory with large corpora**: Initial embedding batch may spike RAM; consider chunked processing

## Code Modification Patterns

### Adding a New Document Format
1. Extend `read_text()` function with new file extension check
2. Add extraction logic (return plain text string)
3. Add glob pattern to `build_index()` loop

### Changing Embedding Model
1. Set `RAG_EMBED_MODEL` environment variable
2. Delete `chroma_db/` to force re-indexing
3. Restart application

### Adding Re-ranking or Hybrid Search
1. Modify `retrieve()` function in app.py:149
2. Fetch larger k from Chroma
3. Apply secondary scoring (BM25, cross-encoder, etc.)
4. Return top-k after re-ranking

### WordPress/Frontend Integration
- API endpoint: `POST /ask` with `{"question": "..."}`
- CORS is enabled by default (restrict via `RAG_CORS_ALLOW_ORIGINS`)
- For production: use reverse proxy (nginx/Apache) or same-domain deployment
- See README.md section 5 for minimal HTML+JS snippet

## Security & Deployment Notes

- No authentication by default - add Basic Auth or network restriction for public deployment
- CORS wildcard (`*`) should be restricted in production
- Document content is not sanitized - ensure `docs/` contains only trusted files
- Ollama daemon must be accessible (default: localhost:11434)
