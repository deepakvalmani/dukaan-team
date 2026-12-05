# Dukaan Team Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working multi-agent back office for a chat-based seller, demoable over a simulated 7-day week, built by several people in parallel against one frozen contract.

**Architecture:** One SQLite store plus an audit log and a settings registry; six agents that each implement `run(store, ctx) -> AgentResult` and never call each other; an orchestrator that runs event ticks and day ticks; a Streamlit UI that reads the store. Agent behaviour is driven entirely by settings.

**Tech Stack:** Python 3.11+, SQLite (stdlib `sqlite3`), `google-genai` (Gemini), `pydantic` v2, Streamlit 1.3x, pytest.

**Spec:** `docs/superpowers/specs/2026-12-05-dukaan-team-design.md`

## Global Constraints

- Agents own only `agents/<name>.py`, `prompts/<name>.md`, `tests/test_<name>.py`, `tests/fixtures/<name>/`, plus one registration line. Everything else is the foundation's.
- Every threshold and behaviour comes from `ctx.settings`; defaults live only in `core/settings_registry.py`.
- Every write goes through `Store`; every decision logs an audit row with a readable `reason`.
- Idempotent ticks: running the same tick twice produces no duplicate rows.
- Below-threshold confidence never enters the books; it goes to `pending_confirm`, `flags` or `draft`.
- No auto-reply ever on `scam`, `harassment`, `dispute`.
- Money in PKR integers; `day` is an int; timestamps ISO strings.
- Tests never touch the network: `FakeLLM` from `tests/conftest.py`.
- Model ids are read from env: `GEMINI_FAST_MODEL`, `GEMINI_STRONG_MODEL` (defaults set in `core/llm.py`).

## Review Focus

1. A WhatsApp export line with a multi-line message (continuation lines without a timestamp) must attach to the previous event, not be dropped. Test in Task 0 (`test_ingest_multiline_message`).
2. An order message naming a product alias the catalogue does not know must land in `pending_confirm` with the raw alias preserved for the owner to map. Test in Task 1 (`test_pending_when_alias_unknown`).
3. A customer who writes outside business hours in `auto` mode must receive the hold message at most once per thread per day, even across two event ticks. Test in Task 2 (`test_hold_message_once_across_ticks`).
4. A day tick re-run after a crash mid-tick must not double-deduct stock or double-write ledger lines. Tests in Tasks 3 and 4 (idempotency tests already listed).
5. An owner command that names a key outside the registry (e.g. "delete all orders") must change nothing and say so. Test in Task 6 (`test_command_unknown_key_refused`).

---

### Task 0: Foundation (owner: Deepak)

**Files:**
- Create: `requirements.txt`, `.gitignore`, `README.md`, `app.py`,
  `core/__init__.py`, `core/schema.sql`, `core/models.py`, `core/store.py`,
  `core/settings_registry.py`, `core/llm.py`, `core/context.py`,
  `core/ingest.py`, `core/orchestrator.py`, `agents/__init__.py`,
  `agents/_stub.py`, `screens/__init__.py`, `screens/settings.py`,
  `screens/_placeholder.py`, `dukaan_team/__init__.py`, `dukaan_team/run_demo.py`,
  `demo/catalogue.json`, `demo/customers_seed.json`, `demo/day_1.json`,
  `demo/day_2.json`, `demo/export_sample.txt`, `tests/conftest.py`
- Test: `tests/test_store.py`, `tests/test_ingest.py`, `tests/test_orchestrator.py`, `tests/test_settings_registry.py`

**Interfaces:**
- Produces everything in `docs/briefs/00-shared-contract.md`: `Store` methods, `RunContext`, `AgentResult`, `LLM.json`, `REGISTRY`, `run_event_tick(store, day, events)`, `run_day_tick(store, day)`, `ingest_whatsapp_export(store, file, day) -> list[Event]`, `ingest_day_json(store, path) -> list[Event]`.

- [ ] **Step 1: Write `tests/test_store.py`** — `test_schema_creates_all_tables` (asserts the 16 tables from spec §6 exist), `test_add_order_logs_audit_with_reason`, `test_set_setting_overrides_default_and_get_merges`, `test_recent_corrections_limits_n`, `test_adjust_stock_negative_blocked_when_insufficient_and_block_confirm`.
- [ ] **Step 2: Run** `pytest tests/test_store.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement `core/schema.sql` (spec §6 verbatim) and `core/models.py` dataclasses; `core/store.py` with `class Store(path: str)` and the helpers listed in the shared contract, each write calling `log_audit` when `reason` is given.**
- [ ] **Step 4: Run** `pytest tests/test_store.py -v` → PASS.
- [ ] **Step 5: Write `tests/test_settings_registry.py`** — `test_every_spec_key_present` (all keys in spec §8), `test_defaults_types_match`, `test_merge_for_agent_returns_agent_plus_shop_plus_learn`.
- [ ] **Step 6: Implement `core/settings_registry.py`: `REGISTRY: list[Setting(key, type, default, label_en, label_ur, help, agent)]`, `defaults() -> dict`, `for_agent(name, overrides) -> dict`.** Run tests → PASS.
- [ ] **Step 7: Write `tests/test_ingest.py`** — `test_ingest_parses_whatsapp_line`, `test_ingest_multiline_message`, `test_ingest_dedupes_same_ts_sender_text`, `test_ingest_day_json`.
- [ ] **Step 8: Implement `core/ingest.py`** (regex `^\[(\d{1,2}/\d{1,2}/\d{2,4}), (\d{1,2}:\d{2}(?::\d{2})?)\] ([^:]+): (.*)$`; continuation lines append to the previous event). Run → PASS.
- [ ] **Step 9: Implement `core/llm.py`: `class LLM` with `json(system, user, schema, model="fast")`, retry ×2, `LLMError`; `class FakeLLM(responses)` in `tests/conftest.py`.** Pin `google-genai` in `requirements.txt`.
- [ ] **Step 10: Implement `core/context.py` (`RunContext`, `AgentResult`) and `agents/_stub.py` (`make_stub(name, ticks)` returning an agent that logs one audit row).**
- [ ] **Step 11: Write `tests/test_orchestrator.py`** — `test_event_tick_runs_event_agents_in_order`, `test_day_tick_runs_day_agents_and_weekly_on_day_7`, `test_tick_summary_audit_row`.
- [ ] **Step 12: Implement `core/orchestrator.py`: `ORDER = ["chat_analyzer","customer_agent","inventory","finance","leads","daily_brief"]`, `run_event_tick`, `run_day_tick` (weekly when `day % 7 == 0`), escalations collected into `settings["orchestrator.escalations.<day>"]`.** Run → PASS.
- [ ] **Step 13: Demo data: `demo/catalogue.json` (6 products × variants per spec §13), `demo/customers_seed.json` (12), `demo/day_1.json` and `demo/day_2.json` (≥ 7 events each, including one OTP scam and one "wo blue wala" order), `demo/export_sample.txt` (10 lines, one multi-line).**
- [ ] **Step 14: `dukaan_team/run_demo.py`: `--days N --only <agent>`; seeds the store, ingests days, runs ticks, prints summaries.** Run `python -m dukaan_team.run_demo --days 2` → prints 2 days of stub summaries, exit 0.
- [ ] **Step 15: `app.py` + `screens/settings.py` (generated from REGISTRY) + `screens/_placeholder.py` for the other screens; sidebar with Upload / Next day / Fast-forward.** Run `streamlit run app.py` once, click Next day, see day counter move.
- [ ] **Step 16: Commit and push `main`; announce in the group that briefs 01–07 can start.**

### Task 1: Chat Analyzer — `docs/briefs/01-chat-analyzer.md`
Tests, files and behaviour are in the brief. Add `test_pending_when_alias_unknown` (Review Focus 2). PR `agent/chat-analyzer`.

### Task 2: Customer Agent — `docs/briefs/02-customer-agent.md`
Add `test_hold_message_once_across_ticks` (Review Focus 3). PR `agent/customer-agent`.

### Task 3: Inventory — `docs/briefs/03-inventory.md`
PR `agent/inventory`.

### Task 4: Finance — `docs/briefs/04-finance.md`
PR `agent/finance`.

### Task 5: Leads — `docs/briefs/05-leads.md`
PR `agent/leads`.

### Task 6: Daily Brief — `docs/briefs/06-daily-brief.md`
Add `test_command_unknown_key_refused` (Review Focus 5). PR `agent/daily-brief`.

### Task 7: Screens — `docs/briefs/07-screens.md`
PR `screens`.

### Task 8: Integration (everyone, on `main`)

- [ ] Merge PRs in order 1, 3, 4, 2, 5, 6, 7 (resolves `agents/__init__.py` conflicts once).
- [ ] Finish `demo/day_3.json` … `day_7.json` per spec §13 (Blue M runs out day 5; 47 messages total; one bargainer; one COD refusal; one complaint).
- [ ] Run `python -m dukaan_team.run_demo --days 7`; fix cross-agent mismatches (field names, settings keys) until exit 0 and all six summaries print each day.
- [ ] Run `pytest -q` → all green.
- [ ] Click through the demo script (spec §13) in Streamlit; record a fallback screen capture.
- [ ] Optional if ≥ 45 min remain: Twilio sandbox webhook (`core/webhook.py`, FastAPI, writes to `events` and calls `run_event_tick`) or ADK wrapper around the orchestrator.
- [ ] Tag `v0.1-hackathon`.
