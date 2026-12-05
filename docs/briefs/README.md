# Team briefs

**Current build: Home Chef Customer Agent (briefs 10–16).** Briefs 00–07 are
the earlier six-agent back-office plan; keep them for reference only.

One person, one chat, one brief. Read `10-homechef-shared-contract.md`
first, then your own file. Each brief has a ready-to-paste prompt for your
AI chat. Work on branch `agent/<name>`; open a PR to `main`.

| # | Brief | Type | Owner | Start |
|---|---|---|---|---|
| 10 | Shared contract | read | everyone | minute 0 |
| 11 | Customer Agent (store tables, guards, `handle_inbound`, `chef_decide`, prompt) | code | | minute 0 |
| 12 | Chef dashboard (Streamlit board, live chat, menu, activity) | code | | minute 0 (stub agent) |
| 13 | Twilio WhatsApp sandbox (`webhook.py`, `outbound.py`) | setup + code | | setup at 0, code after T0 |
| 14 | Menu, rules, demo conversations (`demo/`) | content | | minute 0 |
| 15 | Pitch script, slides, Q&A, proposal page | writing | | minute 0 |
| 16 | QA scenarios, preflight, rehearsal, fallback video | test | | after 11 merges |

Checkpoints: **T0** at 40 min (simulator demo end to end), **T1** +25
(robust UI, editors), **T2** +20 (Twilio from a phone). Integration is done
together on `main` at each checkpoint.

Design: `docs/superpowers/specs/2026-12-05-homechef-design.md`.
Plan: `docs/superpowers/plans/2026-12-05-homechef-build.md`.
