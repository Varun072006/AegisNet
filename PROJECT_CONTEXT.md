# AegisNet — Project Context

Summary of the project analysis and strategy discussion (2026-12-13). Companion file: [BUILD_PLAN.md](BUILD_PLAN.md).

> Note: findings below come from reading the code, not from running it. Files read: `gateway.py`, `auth.py`, `security_engine.py`, `quality_evaluator.py`, `routes/chat.py`, `workflow_engine.py`, `config.py`, `main.py`, `README.md`, the first 80 lines of `report.md`, `docker-compose.yml`, `requirements.txt`. Not yet read: `router_engine.py`, the adapters, the frontend, SDKs, CLI, Kubernetes files.

---

## 1. Vision

A system that **automatically picks the right AI model for each user request**, so that it:
- **optimizes tokens and cost**,
- **saves outputs** so they can be reused, audited and replayed,
- **returns correct answers** and reduces hallucination (measurably, not by guarantee).

Honest positioning: no gateway can guarantee zero hallucination. The credible claim is "hallucinations measured and reduced, with proof on your own data."

---

## 2. What exists today

**Stack**
- Backend: FastAPI, async SQLAlchemy + Postgres, Redis (rate limit, cache, RQ worker), Prometheus metrics (~2,000 lines).
- Frontend: React + Vite (Dashboard, Analytics, Logs, Models, Playground), served via nginx.
- Ecosystem: CLI (`cli/aegis.py`), Python and TS SDKs, LangChain provider, Docker Compose, Kubernetes manifests.
- Adapters: local (Ollama), OpenAI, Gemini.

**Request flow** (`routes/chat.py` -> `gateway.process_chat`)
1. API key check -> Redis rate limit -> Redis cache lookup.
2. Security filter: regex injection block, PII redaction.
3. Model selection (`router_engine`), then policy engine (force local / force quality).
4. Adapter call with failover.
5. Quality heuristics, retry on a bad response.
6. Metrics + compliance log to Postgres.

`workflow_engine` chains several of these calls with state passed between steps.

---

## 3. Known bugs (from code reading)

| # | Location | Problem |
|---|---|---|
| 1 | `auth.py:15` | Uses `credentials.data`; the attribute is `.credentials`. Every authenticated endpoint raises `AttributeError` (500). |
| 2 | `gateway.py:222` | Streaming unpacks `check_prompt` into 2 values; it returns 3. `/chat/stream` always fails. Streaming also skips policy, sanitization, logging, failover. |
| 3 | `routes/chat.py` | Cache key uses `hash(str(messages))`: randomized per process, ignores `max_tokens`/`temperature`, and cached hits bypass security/policy/logging. |
| 4 | `gateway.py` | `FAILOVER_CHAIN = ["local"]`, so a low-quality retry has nowhere to go and ends in "All providers failed". It also logs a quality miss as a provider failure in metrics. |
| 5 | `quality_evaluator.py` | Requires a ``` block in every "coding" answer, causing needless retries. |
| 6 | `workflow_engine.py` | Workflow ID is the constant `"wf_1000"`. |
| 7 | `workflow_engine.py` | `prompt_template.format(...)` on user-supplied templates (format-string attribute access); `input` also passed twice. |

## 4. Security and design concerns
- Hardcoded defaults: API key `ag-1234567890`, secret `change-me...`, Postgres password `postgres`.
- CORS `*` with credentials; a single shared key; `get_current_user_role` always returns `admin`, so RBAC is decorative.
- Injection detection is a short regex list; the credit-card regex over-matches; only the **last** message is checked.
- Sanitization mutates `messages[-1]` in place; the audit log stores raw prompts, so redaction does not protect the stored data.
- Unused/duplicate code: duplicate `select_model` import; `benchmarks.py`, `evaluation_lab.py`, `cost_optimizer.py`, `worker.py` barely wired in.
- Docs: README leaderboard is hardcoded though labeled "auto-generated"; README uses a local `C:/Users/...` image path and `file:///` link; `report.md` still describes SQLite.
- No tests, no CI, no migrations (tables created on startup); stale `.git/worktrees/sleepy-pot`.

---

## 5. Gap between the pitch and the code

| Goal | Today | Missing |
|---|---|---|
| Pick model automatically | Keyword task classifier + latency/success stats | No quality signal, though the "Elite score" weights quality at 40% |
| Save tokens | Exact-match cache (broken key) | Semantic cache, prompt compression, per-task output limits, cheap-first routing |
| No hallucination | Regex for phrases like "As an AI language model" | Detects refusals, not false claims |
| Save output | Postgres audit log | Replay, export, evaluation sets |

---

## 6. Strategy: what makes it extraordinary

1. **Cascade routing** (core): cheapest capable model first, verify, escalate only on failure. Dashboard shows "saved $X vs. always using the top model."
2. **Token savings**: semantic cache, history compression/summarization, provider prompt caching, per-task `max_tokens`, per-user/team budgets.
3. **Layered hallucination reduction**: grounding check with citations (RAG), self-consistency / two-model agreement for high-stakes requests, small judge model replacing the regex evaluator, `confidence` / `needs_review` fields in responses, honest abstention.
4. **Learning feedback loop**: thumbs up/down + judge scores feed the router, which makes "self-optimizing" true.
5. **Evidence**: replay-on-your-traffic benchmark ("same prompts on 3 models: cost vs. quality") and a public benchmark.

## 7. What users need most (by demand)
1. Cost control (savings reports, budgets, alerts).
2. Reliability (cross-provider failover).
3. Privacy/compliance (redaction, keep sensitive prompts local, audit trail — which requires storing *redacted* text).
4. Trust (verifiable answers, sources, confidence).
5. Easy adoption: an **OpenAI-compatible endpoint** (`/v1/chat/completions`) so users change one URL.

## 8. Delivery model
- **Phase A: self-hosted, free.** Docker images on GHCR/Docker Hub, `docker compose up`, guided first run.
- **Phase B: hosted cloud.** Accounts, per-key auth, billing (needs work first).
- **Phase C: enterprise.** Kubernetes, SSO, audit export, support.
- Deliverables: gateway API, dashboard, SDKs (`pip`, `npm`) and CLI, docs site, hosted read-only demo.
- Launch channels: GitHub releases, PyPI/npm, Product Hunt, Show HN, r/LocalLLaMA, r/selfhosted, LinkedIn/X with a savings chart.

---

## 9. Decisions and open questions
- Decided in discussion: self-hosted first; order is **fix -> package -> demo -> publish**.
- Recommended next step: crash fixes + first-run secret generation, then read `router_engine.py` and draft the cascade design before changing it.
- Open: target audience (portfolio/final-year project vs. real product), which providers to prioritize (Anthropic/Ollama adapters), license, hosting choice.
