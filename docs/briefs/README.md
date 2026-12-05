# Team briefs

One person, one chat, one brief. Read `00-shared-contract.md` first, then
your own file. Work on branch `agent/<name>`; open a PR to `main`.

| # | Brief | Owner | Depends on |
|---|---|---|---|
| 00 | Shared contract | everyone | — |
| — | Foundation (`core/`, `app.py`, demo data, stubs) | Deepak | — |
| 01 | Chat Analyzer | | foundation |
| 02 | Customer Agent | | foundation (+ Analyzer's classifications at integration) |
| 03 | Inventory | | foundation |
| 04 | Finance | | foundation (+ Inventory recommendations at integration) |
| 05 | Leads | | foundation |
| 06 | Daily Brief | | foundation (+ everyone's outputs at integration) |
| 07 | Screens | | foundation |

Start order: foundation merges to `main` first (target: within the first
hour). Everyone pulls `main`, then branches. Agents 01–06 and 07 run in
parallel. Integration (wire, run 7 days, fix mismatches, rehearse) is done
together at the end on `main`.

The full design is `docs/superpowers/specs/2026-12-05-dukaan-team-design.md`.
The build plan is `docs/superpowers/plans/2026-12-05-dukaan-team-build.md`.
