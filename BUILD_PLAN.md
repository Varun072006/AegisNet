# AegisNet — Build Plan

Order of work: **fix -> package -> demo -> publish**, then deepen. Background and findings: [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md).

Each phase ends with a "Done when" check. Do not start a phase until the previous one passes.

---

## Phase 0 — Stabilize (blockers)
Goal: the existing app actually works.

- [x] `auth.py`: use `credentials.credentials` instead of `.data`.
- [x] `gateway.py`: fix the 3-value unpack in `process_chat_stream`; route streaming through the same security, sanitization, policy, logging and failover path as non-streaming.
- [x] `routes/chat.py`: replace `hash(...)` cache key with SHA-256 of the full payload (messages, model, strategy, `max_tokens`, `temperature`, user scope). Run the security check before serving a cached hit, and log hits.
- [x] `gateway.py`: when quality retry has no fallback, return the best response seen instead of "All providers failed"; do not count quality misses as provider failures.
- [x] `quality_evaluator.py`: drop the mandatory code-block rule.
- [x] `workflow_engine.py`: unique workflow IDs (uuid); replace `str.format` with a safe substitution.
- [x] Removed duplicate imports in `gateway.py`.
- [ ] Wire in or delete `benchmarks.py`, `evaluation_lab.py` (its `process_chat` call is missing required arguments).

**Status: done (2026-12-13), 13 tests in `backend/tests/test_phase0.py`.** Extra crashes found and fixed: stray `popd` in `openai_adapter.py` (app could not import), missing `Depends` import in `routes/models.py`, `GeminiAdapter` missing `health_check`, rq 2.x `Connection` import in `worker.py`, blocked prompts returned 500 instead of 400.

Done when: a script sends a normal, a streamed, a blocked-injection and a cached request, and all behave correctly.

## Phase 1 — Secure by default
- [x] No default API key, secret or DB password; generate secrets on first run and write them to `.env`.
- [x] Per-key identities with roles stored in the DB; `get_current_user_role` reads them.
- [x] Restrict CORS to configured origins.
- [x] Store **redacted** prompts in the audit log; make raw storage opt-in.
- [x] Scan every message (not only the last) for injection; tighten the credit-card regex (Luhn check).
- [x] Do not mutate the caller's `messages` list.
- [x] Add Alembic migrations; stop relying on `init_db` for schema changes.

**Status: done (2026-12-13), 11 tests in `backend/tests/test_phase1.py`.** Not verified: frontend build/lint (no `node_modules`), Docker/Compose and Kubernetes changes (not run).

Done when: a fresh clone starts with unique secrets, and a request with a wrong or missing key gets 401 (not 500).

## Phase 2 — Tests and CI
- [ ] pytest suite: security engine, quality evaluator, router, gateway (with a fake adapter), auth, cache key, workflow engine.
- [ ] GitHub Actions: lint, tests, build Docker images on every push; publish images on tags.
- [ ] Add `/health` readiness checks for DB and Redis.

Done when: CI is green on `main` and fails when a bug from Phase 0 is reintroduced.

## Phase 3 — Adoption: OpenAI-compatible API
- [ ] `POST /v1/chat/completions` (streaming and non-streaming) and `GET /v1/models`, mapping to the gateway.
- [ ] Accept `model: "auto"` (let AegisNet choose) or an explicit model.
- [ ] Return extra fields: chosen model, cost, `savings_usd`, `confidence`, `needs_review`.
- [ ] Verify with the official OpenAI Python/JS SDK and LangChain by changing only `base_url`.

Done when: an unmodified OpenAI SDK example works against AegisNet with one URL change.

## Phase 4 — Cascade routing (core differentiator)
Before starting: read `router_engine.py` and write a short design note.

- [ ] Task classifier with tiers (simple, reasoning, code, long-context); start rule-based, upgrade to a small model later.
- [ ] Model catalog with per-model cost, latency, context window, capability tier.
- [ ] Cascade: cheapest capable model first -> verify -> escalate on failure; cap escalations.
- [ ] Add provider adapters: Anthropic, Ollama (confirm local adapter), keep OpenAI/Gemini; build a real multi-provider `FAILOVER_CHAIN`.
- [ ] Record "baseline cost" (what the top model would have cost) for every request.

Done when: on a 100-prompt test set, the cascade costs less than the top model alone with no measurable drop in judged quality.

## Phase 5 — Token savings
- [ ] Semantic cache (embeddings, similarity threshold, per-tenant isolation, TTL, bypass flag).
- [ ] Conversation compression: summarize old turns beyond a token budget.
- [ ] Use provider prompt caching where available.
- [ ] Per-task `max_tokens` defaults instead of a flat 1024.
- [ ] Per-user/team token and spend budgets with alerts and hard limits.

Done when: dashboard shows tokens in vs. tokens saved, with cache hit rate.

## Phase 6 — Hallucination reduction (layered)
- [ ] Judge model scoring for support/consistency, replacing the regex evaluator (keep regex as a cheap pre-check).
- [ ] Grounding check for requests that include source context: verify claims against it, return citations.
- [ ] Self-consistency / two-model agreement option for high-stakes requests.
- [ ] `confidence` and `needs_review` in every response; abstain or escalate when low.
- [ ] Measure: hallucination rate with vs. without these layers on a labeled test set. Do not publish a claim without this number.

Done when: a documented eval shows a measured reduction on a fixed test set.

## Phase 7 — Learning loop and saved outputs
- [ ] Feedback endpoint (thumbs up/down) plus automatic judge scores stored per request.
- [ ] Router uses quality scores per (task type, model) when ranking; the "Elite score" now has real data.
- [ ] Replay: re-run past requests on other models and compare cost vs. quality.
- [ ] Export logs and outputs (CSV/JSON); build evaluation sets from saved requests.

Done when: after enough traffic, the router measurably shifts a task type to a cheaper model that scores equally well.

## Phase 8 — Dashboard
- [ ] Headline cards: money saved, tokens saved, cache hit rate, escalation rate, hallucination flags.
- [ ] Per-model and per-task breakdowns; replace the hardcoded README leaderboard with live data.
- [ ] Budget and alert settings; per-key usage.

Done when: the savings number on the dashboard matches a hand calculation from the logs.

## Phase 9 — Package and ship (self-hosted)
- [ ] Multi-stage Docker images; publish to GHCR/Docker Hub with version tags.
- [ ] `docker compose up` quickstart: first-run generates secrets, seeds sample data, prints the dashboard URL and API key.
- [ ] Publish `aegisnet` to PyPI and `aegisnet` to npm; update the CLI.
- [ ] Docs site: quickstart (under 5 minutes), configuration, API reference, security notes.
- [ ] Fix README: relative logo, honest benchmarks, remove `file:///` links; reconcile `report.md` (Postgres, not SQLite).
- [ ] Add LICENSE, CONTRIBUTING, SECURITY.md.

Done when: a person who has never seen the repo goes from clone to a first routed request in under 5 minutes.

## Phase 10 — Demo and launch
- [ ] Record a demo: same 100 prompts through the top model vs. AegisNet, showing cost, latency and quality.
- [ ] Publish the benchmark method and results.
- [ ] Host a read-only demo with sample data.
- [ ] Announce: GitHub release, Show HN, Product Hunt, r/LocalLLaMA, r/selfhosted, LinkedIn/X.

## Phase 11 — Later (hosted and enterprise)
- [ ] Accounts, billing, multi-tenant isolation, hosted deployment.
- [ ] SSO, audit export, Kubernetes hardening, support tiers.
- [ ] MCP server; more adapters and providers.

---

## Suggested milestones

| Milestone | Phases | Outcome |
|---|---|---|
| M1: Works | 0-2 | Stable, secure, tested |
| M2: Usable | 3 | Drop-in for any OpenAI client |
| M3: Differentiated | 4-6 | Cheaper, faster, verified answers |
| M4: Shippable | 7-9 | Self-hosted release |
| M5: Public | 10 | Demo and launch |

## Risks
- **Hallucination claims:** measure first, claim second.
- **Judge model cost:** the judge must be cheap relative to savings, or the cascade loses value; measure net savings.
- **Semantic cache leakage:** isolate per tenant and per user to avoid returning another user's data.
- **Scope:** phases 6 and 7 are the largest; ship M2 before starting them.

## Next action
Start Phase 0. First read `router_engine.py` so the later cascade design is grounded in the real code.
