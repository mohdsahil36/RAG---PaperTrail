# RAG Document Assistant

A Retrieval-Augmented Generation (RAG) system that answers questions strictly from the content of uploaded documents. Upload a PDF or DOCX, ask anything — the system retrieves the most relevant passages, grounds the answer in those passages only, and returns cited sources alongside the response.

Multi-turn conversations are supported. The system remembers prior questions within a session and rewrites follow-up queries before retrieval so pronouns like "that" and "it" resolve correctly. Long-term facts about the user are extracted from older turns and injected into every prompt.

If the answer is not in the document, the system says so.

---

## Design decisions

These choices shape every part of the system — worth reading before the diagrams.

| Concern | Approach |
|---|---|
| **Retrieval** | Hybrid dense + BM25, fused with Reciprocal Rank Fusion (RRF) |
| **Candidate quality** | Score gates → gated query rewrite → cross-encoder rerank |
| **Hallucination control** | Service short-circuits before the LLM call if retrieval returns nothing |
| **Citations** | Parsed from `[n]` markers, range-checked against retrieved chunk count — not model-reported |
| **Citation validation** | JSON path: validated before response. Stream path: tokens sent live; citations validated on `done` event |
| **Answer delivery** | Structured JSON (`POST /answer`), token-by-token SSE (`POST /answer/stream`), tool-calling path (`POST /answer/tools`), and agent path (`POST /answer/agent`) |
| **Tool calling** | Gemini rewrites the search query via a `FunctionDeclaration` on call 1; grounded answer generated on call 2 |
| **Agent loop** | `run_agent` keeps state across steps and asks Gemini to request `search_documents` or return a cited answer. A repeated query skips the search and lets Gemini choose again while steps remain. Passages from earlier searches are kept, one per parent section. At most 3 steps. Served by `POST /answer/agent`, which has no conversation memory |
| **Model fallback** | `_call_with_fallback` wrapper swaps to `GEMINI_FALLBACK_MODEL` on 429 / 404 |
| **Prompt injection** | `GROUNDING_RULES` explicitly marks passages as untrusted data; injection break-attempt test passes |
| **Conversation history** | Last 10 turns stored in SQLite per session; injected into the prompt; history-aware query rewrite resolves pronouns before retrieval |
| **Long-term memory** | Evicted turns are summarized by `summarize_turn`; if the summary is empty, `extract_facts` saves individual facts; newest-first injection capped at 4 items; best-effort — turns deleted even if memory saving fails |
| **Multi-format ingest** | PDF and DOCX supported; routed by magic bytes in `file_loader.py`; identical chunking pipeline downstream |
| **Evaluation** | Offline retrieval eval suite: Hit@5, MRR, latency per query; regression suite (7 live Gemini tests) |
| **Tests** | 128 tests collected (121 offline + 7 live regression); Gemini and ChromaDB mocked in the offline agent and ask tests |

**Dense retrieval** uses sentence-transformer embeddings (MiniLM-L6-v2) stored in ChromaDB.  
**BM25** is a classic keyword-based ranking function that complements dense search on exact or rare terms.  
**RRF (Reciprocal Rank Fusion)** merges the two ranked lists by position, without normalising scores.  
**Cross-encoder rerank** (`ms-marco-MiniLM-L-6-v2`) rescores the fused candidates by reading query and chunk together — more accurate than embedding similarity alone.

---

## End-to-end flow

```mermaid
flowchart TD
    subgraph INGEST["Ingest path"]
        A[PDF/DOCX Upload] --> B[Parse pages]
        B --> C[Split into sections]
        C --> D[Chunk text]
        D --> E[Embed — MiniLM-L6-v2]
        E --> F[(ChromaDB)]
    end

    subgraph ASK["Ask path"]
        G[Question] --> G1[Fetch history\n+ long-term memory]
        G1 --> G2[Rewrite query\nusing history context]
        G2 --> H1[Dense retrieval]
        G2 --> H2[BM25 sparse retrieval]
        H1 --> I[RRF Fusion]
        H2 --> I
        I --> J[Score gates]
        J --> K{Score below floor?}
        K -- yes --> L[Re-retrieve]
        K -- no --> M[Cross-encoder rerank]
        L --> M
        M --> N{Results found?}
        N -- no --> O[NOT_FOUND — LLM never called]
        N -- yes --> P[Build prompt\nwith history + memories]
        P --> Q[Gemini]
        Q --> R1[POST /answer\nStructured JSON]
        Q --> R2[POST /answer/stream\nSSE token stream]
        R1 --> S[Parse and extract citations]
        R2 --> S
        S --> T[Save history to SQLite]
        T --> U[Grounded answer + sources]
    end
    
    subgraph STORE["Persistence"]
        V[(SQLite:\nconversation_history\nuser_memories)]
    end
    
    T -.-> V
    G1 -.-> V
```

---

## Retrieval pipeline

```mermaid
flowchart LR
    Q[Query] --> D[Dense — ChromaDB]
    Q --> B[BM25 — keyword]
    D --> F[RRF Fusion]
    B --> F
    F --> G[Score gates]
    G --> C{Confidence\ncheck}
    C -- low --> RW[Rewrite + re-retrieve]
    C -- ok --> RE[Cross-encoder rerank]
    RW --> RE
    RE --> K[Top-k chunks]
```

The pipeline runs entirely on local models up to the LLM call. No external embedding or reranking API.

**Offline retrieval eval (1 document, 8 questions, retrieval only — Gemini excluded):** Hit@5 = 8/8 · MRR = 0.73 · median retrieve latency ~26 ms

---

## Answer generation

```mermaid
flowchart TD
    C[Top-k chunks] --> P[Prompt builder]
    H[Conversation history] --> P
    M[Long-term memory] --> P
    Q[Question] --> P
    
    P --> GROUNDING["Apply GROUNDING_RULES\nshared ruleset"]
    GROUNDING --> J[POST /answer]
    GROUNDING --> S[POST /answer/stream]

    J --> JR[Gemini with response schema]
    S --> SR[Gemini generate_content_stream]

    JR --> JP[answer · found · citations · sources]
    SR --> SP[token events → done event with sources]

    JP --> V[Range-check citations]
    SP --> V
    V --> A[Verified answer + sources]
```

Both endpoints share one grounding ruleset and one user-prompt template — only the system prompt differs. The prompt builder injects a summary of the conversation history and long-term user facts between RAG context and the question. Citations (`[n]`) are parsed from the model's output and range-checked against the retrieved chunk count. Any citation with a number outside the valid range is dropped before the response is returned.

---

## Conversation memory

**Short-term (session history):** Conversation turns are stored in SQLite per session. The stored history keeps the last 10 turns. Older turns are evicted in batches of 10, after a summary of those turns is saved.

**Long-term (user facts):** When turns are evicted, `summarize_turn` summarizes them into one fact. If that summary is empty, `extract_facts` saves individual facts instead. These memories are stored by `user_id` and injected into later prompts, newest-first. The current conversation is also summarized by `summarize_turn` before it is added to the prompt.

**Injection cap:** At most 4 items (facts or summaries) reach the prompt, selected newest-first. When a user's memory table grows, older facts drop out; summaries always rank after facts in recency order.

**Best-effort policy:** If fact extraction fails during turn eviction, turns are deleted anyway — they are not retained. This is intentional: conversation history is bounded to prevent unbounded growth. Extraction failures are wrapped and never block the response.

---

## Stack

| Layer | Technology |
|---|---|
| API | FastAPI + Uvicorn |
| Embeddings | `sentence-transformers` MiniLM-L6-v2 (local) |
| Vector store | ChromaDB (persistent, on-disk) |
| Sparse retrieval | BM25 (`rank-bm25`) |
| Reranking | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| LLM | Google Gemini (`google-genai`) |
| Frontend | Next.js 14 — App Router, Route Handlers, `flushSync` for streaming |
| Tests | pytest + unittest.mock |

---

## Project structure

```
backend/
  src/rag_assistant/
    ingestion/      PDF + DOCX loading, section-aware chunking, embedding
    storage/        ChromaDB interface
    services/
      retrieval/    bm25.py · rrf.py · query_rewrite.py · rerank.py
      ask_service   orchestration: history → rewrite → search → prompt → LLM → citation parse
      agent_service run_agent: agent loop, tool calls, repeated-query handling, citation checks
      session_store SQLite conversation_history + user_memories tables
    generation/     llm_client.py (JSON + stream + rewrite + agent decision) · prompt_builder.py · system_prompts.py
    models/         agent_state.py (AgentState, MAX_STEPS) · conversation.py
    controller/     HTTP error mapping (LLMError → 503, else 500)
    routes/         FastAPI route definitions
    schemas/        Pydantic models
    data/           conversations.db (SQLite) · chroma/ (vector store)
  tests/            128 tests collected (121 offline · 7 live regression)
frontend/           Next.js chat UI
```

---

## Roadmap

**Memory**
- Retrieval-based memory — embed and retrieve relevant past facts rather than injecting all of them

**Ingest**
- HTML loader — same pipeline seam as DOCX, only the loader changes
- OCR for scanned PDFs (later)

**Agent layer**

The first agent loop is implemented in `run_agent` in `backend/src/rag_assistant/services/agent_service.py`. It keeps an `AgentState` with the question, step count, tried queries, passages found so far, and a repeated query. On each step, `choose_next_action` asks Gemini to request the `search_documents` tool or to answer from the passages. The answer is returned only when it cites a stored passage.

If Gemini requests a query that was already tried, the loop skips that search. While steps remain, Gemini is asked again, and the next decision message names the repeated query. The loop allows at most `MAX_STEPS = 3` steps. When the limit is reached and passages are stored, `generate_answer` writes a final answer from those passages, and the citations are checked.

Each new search adds its passages to the earlier ones. Passages are matched by `parent_id`, or by `chunk_id` when there is no parent, so one section is not sent twice.

Still open for this loop:

- `POST /answer/agent` ignores `session_id`, so the agent has no conversation memory.
- The chat UI does not call the agent.
- Answer quality can differ between runs of the same question. This is not measured yet.
- The agent has one tool, `search_documents`.

After the first agent is finished, evaluation with RAGAS is planned before the next agent-framework step. RAGAS is not installed.

---

## Setup

**Backend**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ./backend
```

Copy `.env.example` to `.env` and set your Gemini API key:

```
GEMINI_API_KEY=your_key_here
```

**Frontend**

```bash
cd frontend && npm install
```

Create `frontend/.env.local`:

```
API_BASE_URL=http://127.0.0.1:8000
```

---

## Running

Backend — `http://127.0.0.1:8000`:

```bash
source .venv/bin/activate
cd backend
uvicorn rag_assistant.main:app --reload --port 8000
```

Frontend — `http://localhost:3000`, second terminal:

```bash
cd frontend
npm run dev
```

Swagger UI: `http://127.0.0.1:8000/docs`

---

## Tests

```bash
cd backend && pytest
```

121 tests pass offline (128 collected; 7 regression tests deselected by default). Run the live suite with `pytest -m regression`. The 19 agent tests in `tests/test_agent_service.py` mock Gemini decisions and the search tool. Coverage spans the ingestion pipeline, retrieval stages, hybrid fusion, reranking, the JSON and streaming ask paths, tool calling path, the agent loop, citation parsing, model fallback, prompt injection, conversation history, long-term memory, DOCX ingest, and error handling.
