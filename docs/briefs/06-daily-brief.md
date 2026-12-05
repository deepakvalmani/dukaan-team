# Brief: Daily Brief agent

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only this agent.

## Your job in one line

Tell the seller, in their language, what happened today and what needs
them; once a week, what the team learned; and turn the seller's chat
commands into settings changes.

## Runs on

`TICKS = {"day", "weekly"}`. Last in order. Also exposed as
`handle_owner_command(store, ctx, text) -> str` for the Brief screen's chat box.

## Settings you read

| key | default |
|---|---|
| `brief.time` | 21:00 |
| `brief.language` | inherits `shop.language` |
| `brief.sections` | sales, cod, stock, leads, flags, handled_vs_needed, tomorrow |
| `brief.weekly_day` | sunday |
| `brief.tone` | short |
| `brief.accept_chat_commands` | true |
| `learn.escalation_tuning` | true |
| `learn.escalation_floor_kinds` | scam, harassment, dispute |

## Inputs (all from the store, written earlier today)

`settings["finance.summary"]`, `settings["inventory.recommendations"]`,
`settings["finance.reorder_notes"]`, `settings["inventory.patterns"]`,
`store.list_leads("open")` with `next_touch_day == day`,
`store.list_flags(day)`, `store.list_replies(day)`, orders created today,
`store.due_reminders(day+1)`, `settings["customer.suggestions"]`,
escalations count from today's audit, and the owner-touched count
(orders confirmed/edited by owner + drafts sent + flags handled today).

## Behaviour — day tick

1. Assemble a `sections` dict with numbers computed in code (never let the
   model do arithmetic): sales count and revenue, COD pending, stock
   warnings with the Finance note, top 3 leads, flags, auto-sent vs drafted
   replies, `handled_vs_needed = {messages_in, owner_touched}`, tomorrow's
   reminders.
2. `ctx.llm.json(model="strong", schema=BriefText{text})` with the sections,
   language, tone. The prompt forbids changing any number and asks for ≤ 8
   short lines in Roman Urdu (or the configured language), one line per
   section present, friendly, no emoji.
3. `store.save_brief(day, text, sections)`; audit.

## Behaviour — weekly tick (on `brief.weekly_day`)

1. Learnings: new customers this week, aliases promoted, pattern changes
   (`inventory.patterns` diff vs last week), earned-autonomy suggestions,
   escalation-threshold changes.
2. **Escalation tuning** (if enabled): for each flag kind not in
   `learn.escalation_floor_kinds`, if the owner dismissed ≥ 80% of that
   kind's flags over the last 2 weeks (≥ 5 flags), raise that kind's
   threshold in `settings["analyzer.kind_thresholds"][kind]` by 0.05 (max
   0.9). Never touch floor kinds. Audit with counts.
3. Append a "Is hafte maine seekha:" block to the brief; save with
   `weekly_learnings`.

## Owner chat commands (`handle_owner_command`)

`ctx.llm.json(model="fast", schema=Command{intent, key, value, confidence})`
over the registry of setting keys (`core/settings_registry.py` exports
`REGISTRY` with key, type, label, help). Examples: "Fridays se brief 9 baje
bhejo" → `brief.time=09:00` (and a note that day-specific times are not
supported yet, so it sets the daily time); "discount max 15%" →
`customer.max_discount_pct=15`; "price questions auto kar do" →
`customer.mode.price=auto`. Confidence < 0.8 or key not in registry →
reply asking to confirm, change nothing. Otherwise `set_setting(key, value,
day, reason="owner command: <text>")` and reply with the change in the
owner's language.

## Tests (`tests/test_daily_brief.py`)

1. `test_sections_numbers_computed_in_code` (FakeLLM text ignores numbers;
   assert `sections` has correct revenue).
2. `test_brief_saved_once_per_day`.
3. `test_weekly_learnings_present_on_weekly_day_only`.
4. `test_escalation_tuning_raises_threshold_for_ignored_kind`.
5. `test_escalation_tuning_never_touches_floor_kinds`.
6. `test_command_sets_known_key`.
7. `test_command_low_confidence_changes_nothing`.
8. `test_handled_vs_needed_counts`.

## Done when

Shared definition of done, plus: demo day 7 produces a Roman Urdu brief with
"47 messages, aap ne 4 dekhe" style line and a learnings block.
