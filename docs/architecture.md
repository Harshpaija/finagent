# Architecture

```
Next.js (React/TS) ──REST + SSE──► FastAPI ──► Application services ──► LangGraph
                                      │                                    │
                              PostgreSQL (app data)        Agents ─► RAG (Qdrant + BM25 + reranker) / Python tools / web search
                                                                    │
                                                              Langfuse (traces)
```

## Request flow (`POST /api/chat/stream`)
1. `chat_service` loads the conversation, folds old turns into a rolling summary (> `HISTORY_SUMMARY_THRESHOLD` messages), stores the user message and emits `conversation`.
2. `agents.graph.stream_chat` runs the compiled LangGraph; nodes push `agent_status` events to a queue which FastAPI relays as SSE.
3. Verified answer tokens, `citations`, `calculation`, `verification` and `done` events follow; `chat_service` persists the assistant message and one `agent_runs` row per agent.

## Graph
```
supervisor ─► retrieval ─► [calculation] ─► [research] ─► response ─► verification ─► PASS ─► finalize
                  ▲                                                        │
                  └───────────── rewrite (iteration += 1) ◄──── FAIL ──────┘   (bounded by MAX_ITERATIONS=3)
```
* **Supervisor** – routing only. Structured LLM plan (needs_retrieval / calculation / research, comparison, entities, resolved follow-up query) with a regex fallback; a deterministic scope guard declines price prediction and investment advice.
* **Retrieval** – LLM query rewrite → per-entity filtered hybrid search → rerank → merged evidence (kept across iterations).
* **Calculation** – the LLM only *extracts* numbers plus the literal text it saw; Python tools compute. Each quoted figure must appear verbatim in the cited chunk (`verified_inputs`).
* **Research** – web search through a controlled tool (http/https results only, sanitised, truncated); output is labelled external.
* **Response** – drafts with `[Document, p.N]` citations; excerpts are wrapped as untrusted data.
* **Verification** – deterministic checks (citations exist in evidence, every number grounded in evidence or a tool result, calculations re-run) + an LLM claim-support judge. `confidence` is the mean of measurable signals — never the LLM's self-reported number.
* **Finalize** – streams the answer; if still failing after the last iteration it appends an explicit "could not be fully verified" note. No evidence ⇒ explicit abstention.

## Retrieval
`dense (Qdrant cosine, filtered by user_id/document_ids)` + `BM25` → min-max normalise → `α·dense + β·keyword` (`HYBRID_ALPHA/BETA`) → cross-encoder rerank (lexical fallback if the model can't load) → top `RERANK_TOP_N`. If Qdrant is down the pipeline degrades to keyword-only.

## Ingestion
Upload validation (extension, MIME, magic bytes, size) → background task: load (page-aware) → clean → metadata (company, fiscal years) → structure-aware chunking (headings, tables kept intact, sentence packing, page/section preserved) → embeddings → Qdrant + PostgreSQL. Status: Uploading → Processing → Chunking → Embedding → Indexing → Ready | Failed.

## Database
`users, documents, document_chunks, conversations, messages, agent_runs, evaluations` (see `backend/app/models/__init__.py`). Migrations: `alembic upgrade head` (the app also runs `create_all` on startup as a fallback).

## Security
JWT + bcrypt, per-user isolation in PostgreSQL and in the Qdrant payload filter, upload validation, size limits, in-memory rate limiting, CORS allow-list, security headers, prompt-injection defences (untrusted-data wrapping, delimiter neutralisation, injection flagging), no code execution (AST-only calculator).
