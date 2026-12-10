# FinAgent — Stateful Multi-Agent Financial Intelligence Platform

Upload annual reports, earnings reports and financial statements, then ask questions that need retrieval, multi-step reasoning, **deterministic calculations**, cross-document comparison, optional web research and **evidence verification**. FinAgent is a research and document-analysis tool — it does not give investment advice or price predictions.

## 1. Problem
Basic RAG retrieves passages but struggles with multi-step questions, arithmetic, table-heavy data, cross-document comparison, conflicting evidence and unsupported claims. FinAgent addresses this with a LangGraph multi-agent workflow, deterministic tools, a verification agent and a bounded corrective-retrieval loop.

## 2. Architecture
```
Next.js ──REST/SSE──► FastAPI ──► LangGraph ──► Retrieval / Calculation / Research agents
                         │                               │            │             │
                    PostgreSQL                        Qdrant     Python tools   Web search
                                                         └──────────┴─────────────┘
                                                                    ▼
                                              Verification ─ PASS ─► Final answer + citations
                                                    └─ FAIL ─► rewrite query ─► retrieve again (max 3)
```
Details: [docs/architecture.md](docs/architecture.md).

## 3. Agent workflow
| Agent | Responsibility |
|---|---|
| Supervisor | Routing + follow-up resolution ("What about 2025?"). Never answers. |
| Retrieval | Query rewriting, per-entity filtered hybrid search, rerank, evidence selection |
| Calculation | LLM extracts numbers (with quoted source text); Python computes % change, CAGR, margin, ratio… |
| Research | Controlled web search; results labelled as external |
| Verification | Citation / number / calculation / claim checks; confidence from measurable signals |

## 4. RAG pipeline
Structure-aware chunking (headings, tables, page-aware) → embeddings (HuggingFace or OpenAI) → Qdrant; query → dense + BM25 → weighted fusion (`HYBRID_ALPHA`, `HYBRID_BETA`) → metadata filter (user/document) → cross-encoder rerank → context.

## 5. Tech stack
Python · FastAPI · LangGraph · Qdrant · PostgreSQL · SQLAlchemy/Alembic · Next.js 14 · React · TypeScript · Tailwind · TanStack Query · Zustand · Recharts · Langfuse · Docker. LLMs: OpenAI, Gemini or Ollama via `LLM_PROVIDER`.

## 6. API (all under `/api`, JWT bearer)
| Method | Path | |
|---|---|---|
| POST | `/auth/register`, `/auth/login`; GET `/auth/me` | auth |
| POST | `/documents/upload`; GET `/documents`, `/documents/{id}`, `/documents/{id}/chunks`; DELETE `/documents/{id}` | documents |
| POST/GET | `/conversations`, `/conversations/{id}`; PATCH/DELETE | conversations |
| POST | `/chat/stream` (SSE), `/chat`, `/chat/feedback` | chat |
| POST/GET | `/evaluations/run`, `/evaluations`, `/evaluations/summary` | evaluation |
| GET | `/analytics`, `/health` | meta |

SSE events: `conversation`, `agent_status`, `token`, `citations`, `calculation`, `verification`, `done`, `error`. Interactive docs: `http://localhost:8000/docs`.

## 7. Installation

### Docker (full stack)
```bash
cp .env.example .env        # set JWT_SECRET and your LLM provider (+ key)
docker compose up --build
```
Frontend http://localhost:3000 · API http://localhost:8000/docs · Qdrant http://localhost:6333/dashboard · Langfuse http://localhost:3001 (create a project, put its keys in `.env`).
With `LLM_PROVIDER=ollama`, run Ollama on the host (`ollama pull llama3.1`).

### Local development
```bash
# backend (Python 3.11)
cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d postgres qdrant                              # or point DATABASE_URL at sqlite
uvicorn app.main:app --reload

# frontend
cd frontend && npm install && npm run dev
```
Tests: `cd backend && pytest` (uses a scripted LLM, in-memory Qdrant and SQLite — no models or network needed).

## 8. Evaluation
`evaluation/` contains a 200-question benchmark (20% factual, 20% multi-hop, 20% calculation, 15% comparison, 15% reasoning, 10% unanswerable) over a synthetic three-company corpus with exactly known answers, and a runner comparing **Baseline RAG** against the **Multi-Agent** system on faithfulness, answer relevance, context precision/recall, citation accuracy, calculation accuracy, hallucination rate, latency and tokens. See [evaluation/README.md](evaluation/README.md).

### Results
**No results are reported here yet.** Run the benchmark with your configured model and paste the generated table from `evaluation/results/*.md`. Do not quote numbers that did not come from a real run.

| Metric | Baseline RAG | Multi-Agent |
|---|---|---|
| _run `python -m evaluation.runner --system both`_ | | |

## 9. Security
JWT auth, bcrypt hashing, per-user data isolation (PostgreSQL + Qdrant payload filter), upload validation (type, MIME, magic bytes, size), rate limiting, CORS allow-list, untrusted-document handling (prompt-injection defences), no arbitrary code execution. Set a strong `JWT_SECRET`; never commit `.env`.

## 10. Project layout
```
backend/     FastAPI app (api, agents, rag, tools, llm, models, services) + tests + Alembic
frontend/    Next.js app (dashboard, documents, chat, conversations, evaluations, analytics, settings)
evaluation/  benchmark builder, runner, metrics, report
docs/        architecture
docker-compose.yml  .env.example  LICENSE
```

## 11. Known limitations / future work
* Scanned PDFs need OCR (not included); table extraction is heuristic, not layout-model based.
* In-memory rate limiter and per-process state — use Redis for multi-instance deployments.
* Final answers are generated, verified, then streamed (so unverified text is never shown); true token streaming of the draft is not used.
* Per-message token usage is not yet persisted for the Analytics token chart.
* Optional extras from the spec (structured financial-table extraction, auto-charts from tables, trend analysis) are not implemented.
