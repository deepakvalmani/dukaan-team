# Dukaan Team — design (v2)

Multi-agent back office for chat-based sellers, built for the GDG on Campus @ KSBL
agentic-AI event, 2026-12-05. This document is the single source a builder works
from. Section 12 splits it into a hackathon build (hours) and the product that
follows (weeks), so no one has to guess what "done today" means.

---

## 1. The four answers

**Problem.** A real business runs inside a chat app with no back office. The
seller is the order book, cashier, customer-service desk and security guard,
one message at a time, alone. Nothing records what was sold, what is left,
what it cost or who still owes.

**Pain points.** (1) Orders lost in the scroll. (2) Every question needs the
owner. (3) Stock is a guess. (4) Prices set without numbers. (5) No books, so
no bank, platform or supplier takes the business seriously. (6) Warm leads go
cold. (7) The inbox is unsafe: scams, fake COD, harassment.

**Audience.** Chat-based sellers with 10–100 orders/month, Rs 50k–5 lakh
revenue, one phone, no software, no staff, Roman Urdu. Launch market: women
running clothing businesses from home over WhatsApp/Instagram. Then home food
sellers, artisans, small agencies.

**Solution.** Six agents on one shared memory read the seller's chats and run
the back office. Each agent is configured by the seller. Uncertain items go to
a confirm list; every action is logged; the system learns from corrections.
The Customer Agent speaks to customers only for message types the seller has
switched to auto-reply.

## 2. Goals, non-goals, anti-goals

**Goals**
- From raw chat exports (and later a live feed), produce correct orders,
  stock, finances, leads and customer replies with no manual data entry.
- Every agent's behaviour is a seller-editable setting, changeable from a
  settings screen or by telling the Daily Brief in chat.
- Visible learning over days: customers, aliases, patterns, corrections,
  escalation tuning, earned autonomy for the Customer Agent.
- Full audit: every agent action has a reason and can be undone.
- Demo: one shop over a simulated week in three minutes, decisions live.

**Non-goals (this build)**
- Live WhatsApp/Instagram connection (design for it; build the export path).
- Payments, order placement with suppliers, courier booking: recommend and
  draft only.
- Multi-tenant hosting, auth, billing.

**Anti-goals**
- Silent wrong data. Anything below confidence threshold is confirmed by a
  human first.
- A scripted demo. All agent outputs are live model calls on fixed data.
- The Customer Agent ever auto-replying to scams, harassment, disputes or
  anything the seller has not explicitly allowed.

## 3. Constraints

- Gemini API (`GEMINI_API_KEY`), Python 3.11+, SQLite, Streamlit for the
  hackathon UI. Google ADK wrapper optional at the end.
- Several people building in parallel chats: shared contracts in §6–§8 are
  frozen before agent work starts; agents own only their own files.
- Laptop demo; everything local.

## 4. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Plain Python + Gemini + SQLite + Streamlit | Fastest, lowest risk, easy to debug across chats. No framework badge. |
| B | Google ADK from the start | GDG-friendly; +1h setup and framework friction late in the day. |
| C | A first, ADK wrapper on the orchestrator if ≥45 min remain | Working demo guaranteed, badge if time allows. |

**Picked: C.** Working demo beats framework badge; C allows both. (My call.)

## 5. Architecture

```
 chat export (.txt) / simulated day (.json) / later: WhatsApp webhook
                         │
                      Ingest ──► events
                         │
                   Orchestrator (per tick)
   ┌──────────┬──────────┼──────────┬──────────┬──────────┐
 Chat     Customer   Inventory   Finance     Leads    Daily Brief
 Analyzer  Agent
   └──────────┴──────────┼──────────┴──────────┴──────────┘
                     Store (SQLite) + audit log + settings
                         │
                   Streamlit UI (7 screens, §10)
```

Principles: agents never call each other; they read and write the store.
The orchestrator decides order. Every write passes through `Store`, which
logs to `audit`. Every agent reads its config from `settings` before running.

### 5.1 Tick model

- **Event tick**: when new events arrive (an upload, a simulated day, later a
  webhook), run Chat Analyzer on unprocessed events, then Customer Agent on
  the resulting classifications.
- **Day tick** ("Next day" button, later a scheduler): Inventory → Finance →
  Leads → Daily Brief, plus the weekly learning pass every 7th day.
- Both ticks are idempotent: re-running a day does not double-count.

## 6. Data model (SQLite) — frozen contract

All money PKR integers; `day` is an integer simulated-day counter;
timestamps ISO strings. JSON columns hold agent-specific detail.

```
shop(id, name, owner_name, language, currency, business_hours_json, created_at)

customers(id, phone, name, first_seen_day, last_seen_day, orders_count,
          total_spent, cod_on_time, cod_late, cod_refused, avg_gap_days,
          risk_flag, tags_json, notes_json)

products(id, name, variant, sku, cost, price, stock, reorder_point,
         lead_time_days, supplier_id, aliases_json, active)

suppliers(id, name, phone, last_prices_json, lead_time_days, notes)

events(id, day, ts, channel, thread_id, sender_phone, sender_name, text,
       direction, media_json, processed, classification, confidence,
       extracted_json)

orders(id, customer_id, created_day, status, items_json, subtotal, delivery_fee,
       discount, total, payment_method, paid_day, courier, tracking,
       address_text, source_event_id, confidence, notes)
   status: pending_confirm → confirmed → packed → shipped → delivered → paid
           | cancelled | refused

replies(id, day, event_id, customer_id, text, mode, status, sent_ts,
        edited_by_owner, template_id)
   mode: auto | draft | off ; status: sent | pending | dismissed | edited_sent

leads(id, customer_id, product_id, signal, score, last_contact_day,
      suggested_message, status, next_touch_day)
   signal: asked_no_buy | repeat_gone_quiet | complaint_resolved | cart_abandon
   status: open | contacted | converted | dropped | snoozed

ledger(id, day, kind, amount, ref_type, ref_id, category, note)
   kind: sale | cogs | expense | refund | delivery_fee | discount

expenses(id, day, amount, category, note, receipt_json)

flags(id, day, event_id, customer_id, kind, severity, evidence_json, status,
      complaint_draft)
   kind: scam | harassment | fake_order | dispute | abusive | spam

corrections(id, day, agent, entity, entity_id, field, agent_value,
            owner_value, context_json)

settings(key, value_json, updated_day)        -- §8 lists every key

audit(id, day, ts, agent, action, entity, entity_id, inputs_json,
      decision_json, reason, undo_json)

reminders(id, due_day, kind, payload_json, done)

briefs(id, day, text, sections_json, weekly_learnings_json)
```

Indexes on `events(processed)`, `orders(status)`, `customers(phone)`,
`leads(status,next_touch_day)`, `audit(day)`.

## 7. Agent contract — frozen

```python
# agents/<name>.py
NAME = "inventory"
def run(store: Store, ctx: RunContext) -> AgentResult: ...
```

- `Store`: typed helpers over SQLite (`get_customer_by_phone`, `upsert_order`,
  `adjust_stock`, `add_ledger`, `log_audit`, `get_setting`, `set_setting`,
  `recent_corrections(agent, n)`, …). Built in the foundation step.
- `RunContext`: `day`, `tick` (`event`|`day`|`weekly`), `events` (slice),
  `settings` (dict for this agent + global), `llm`.
- `llm.json(system, user, schema, model="fast"|"strong")` returns validated
  JSON; every classification/extraction schema has `confidence: float`.
- `AgentResult`: `{writes, escalations:[{kind, entity, id, reason}], summary}`.
- Agents read config via `ctx.settings`; never hard-code thresholds.
- Agents never import each other.

## 8. Settings — every seller-editable knob

Stored as rows in `settings`; the Settings screen is generated from this
registry so adding a knob is one line. Each entry: key, type, default, label
(English + Roman Urdu), help text, which agent reads it.

### Global
| key | type | default |
|---|---|---|
| shop.name | str | "Amna's Lawn" |
| shop.language | enum roman_urdu/english/mixed | roman_urdu |
| shop.business_hours | {start,end,days} | 10:00–22:00, all days |
| shop.currency | str | PKR |
| shop.delivery_fee | int | 200 |
| shop.delivery_days_text | str | "2–3 din Karachi, 4–5 din baqi Pakistan" |
| shop.payment_methods | list | [COD, JazzCash, Easypaisa, bank] |
| shop.return_policy | str | "7 din, unused, tag ke saath" |
| shop.escalate_keywords | list | ["refund","complaint","fraud","police"] |

### Chat Analyzer
| key | type | default |
|---|---|---|
| analyzer.categories | list | order, question, complaint, payment, bargain, chit_chat, scam, harassment, fake_order |
| analyzer.order_confidence_threshold | float | 0.85 |
| analyzer.flag_confidence_floor | float | 0.50 (safety floor; cannot be raised above 0.7) |
| analyzer.red_flag_patterns | list | OTP requests, "account block", links to login pages, advance-payment pressure |
| analyzer.fake_order_rules | {new_number_high_qty, repeated_cod_refusals} | on |
| analyzer.use_customer_memory | bool | true |
| analyzer.corrections_window | int | 20 |

### Customer Agent
| key | type | default |
|---|---|---|
| customer.mode.<type> | enum auto/draft/off | price: auto, stock: auto, delivery_time: auto, payment_received: auto, order_confirm: draft, order_change: draft, complaint: draft, bargain: draft, chit_chat: off, scam: off, harassment: off, dispute: off |
| customer.tone | enum friendly/formal/warm | friendly |
| customer.language | enum | inherits shop.language |
| customer.signature | str | "— Amna's Lawn" |
| customer.standard_answers | list of {topic, answer} | price list, delivery, payment, returns, sizes |
| customer.banned_topics | list | discounts above 10%, personal questions |
| customer.max_discount_pct | int | 10 |
| customer.max_auto_replies_per_thread | int | 3 then escalate |
| customer.outside_hours_message | str | "Shukriya! Hum 10 baje reply karenge." |
| customer.outside_hours_behaviour | enum hold_message/draft/off | hold_message |
| customer.earned_autonomy.enabled | bool | true |
| customer.earned_autonomy.unedited_approvals_needed | int | 10 |
| customer.always_sign | bool | true |
| customer.never_auto_for_customers | list of phone | [] |

### Inventory
| key | type | default |
|---|---|---|
| inventory.default_reorder_point | int | 3 |
| inventory.velocity_window_days | int | 14 |
| inventory.weekday_weighting | bool | true |
| inventory.stockout_warning_days | int | 3 |
| inventory.track_variants | bool | true |
| inventory.low_stock_in_replies | bool | true (Customer Agent says "sirf 2 bache hain") |
| inventory.oversell_behaviour | enum block_confirm/allow_flag | block_confirm |

### Finance
| key | type | default |
|---|---|---|
| finance.week_start | enum | monday |
| finance.margin_alert_pct | int | 20 |
| finance.cod_pending_alert | int | 15000 |
| finance.expense_categories | list | fabric, packaging, courier, ads, tailoring, other |
| finance.include_delivery_in_revenue | bool | false |
| finance.underpricing_rule | {no_bargain_weeks, margin_below_pct} | 3 weeks, 25% |
| finance.reorder_affordability_buffer | int | 5000 |

### Leads
| key | type | default |
|---|---|---|
| leads.asked_no_buy_days | int | 7 |
| leads.gone_quiet_multiplier | float | 2.0 × customer's avg gap |
| leads.max_per_day | int | 5 |
| leads.template | str | "{name}, aap ne {product} ka poocha tha…" |
| leads.never_chase | list of phone | [] |
| leads.snooze_days | int | 7 |
| leads.auto_send | bool | false (Leads never sends unless seller flips this) |

### Daily Brief
| key | type | default |
|---|---|---|
| brief.time | time | 21:00 |
| brief.language | enum | inherits |
| brief.sections | list | sales, cod, stock, leads, flags, handled_vs_needed, tomorrow |
| brief.weekly_day | enum | sunday |
| brief.tone | enum | short/detailed |
| brief.accept_chat_commands | bool | true |

### Learning & safety (global)
| key | type | default |
|---|---|---|
| learn.escalation_tuning | bool | true |
| learn.escalation_floor_kinds | list | scam, harassment, dispute (never tuned down) |
| learn.alias_promotion_after | int | 2 corrections |
| privacy.share_with_platforms | bool | false |
| audit.retention_days | int | 365 |

Chat commands: the Daily Brief parses owner messages like "Fridays se brief
9 baje", "discount max 15%", "price questions auto kar do" into setting
changes, confirms back, and logs them to `audit`.

## 9. The agents in detail

### 9.1 Chat Analyzer (event tick)
Input: unprocessed events, customer memory, product catalogue + aliases,
last N corrections, settings.
Steps per message: (1) classify into `analyzer.categories` with confidence;
(2) if order: extract items (alias → product id), qty, variant, address,
payment method, delivery area, any discount asked; (3) if payment: match to
an open order; (4) if complaint/order_change: link to order; (5) if red flag:
collect evidence (quoted text, pattern matched, sender history) → `flags`,
draft a complaint text; (6) upsert customer; (7) write `events.processed`,
`events.classification`, `extracted_json`.
Order routing: confidence ≥ threshold → `orders.status=confirmed` (unless
`inventory.oversell_behaviour=block_confirm` and stock insufficient → pending);
else `pending_confirm`.
Learning: injects customer history + corrections; after
`learn.alias_promotion_after` identical corrections, writes alias to
`products.aliases_json`.

### 9.2 Customer Agent (event tick, after Analyzer) — NEW
Input: each classified event, its order/customer context, standard answers,
inventory levels, settings.
Steps: (1) look up `customer.mode.<classification>`; (2) `off` → do nothing
but record escalation if kind is in escalate list; (3) compose reply using
tone, language, standard answers, live data (price, stock "sirf 2 bache
hain", delivery text, order total), signature; (4) policy check: banned
topics, max discount, business hours, per-thread auto-reply cap,
`never_auto_for_customers`; (5) `auto` and policy passes → `replies.status=
sent` (simulated send in demo; real send via API later), else → `draft`
pending owner; (6) log audit with the reason for the mode chosen.
Earned autonomy: weekly pass counts drafts the owner sent unedited per type;
≥ threshold → suggest switching that type to `auto` in the weekly brief
(never auto-switch; owner confirms).
Never: reply to scam/harassment/dispute; promise refunds; quote a price not
in the catalogue; exceed max discount.

### 9.3 Inventory (day tick)
Deduct confirmed orders not yet deducted (idempotent via audit); compute
velocity per variant over `velocity_window_days` with weekday weights;
days-to-stockout; recommendations {product, qty, supplier, cost, reason};
oversell detection; write recommendations to `settings["inventory.
recommendations"]` and audit. Reads `expenses` for received stock (a
purchase expense with product ids increases stock).

### 9.4 Finance (day tick)
Ledger entries for new orders (sale, cogs from `products.cost`, delivery fee,
discount), payments (mark paid, COD aging), refunds; margin per product;
COD pending total + aging buckets; underpricing rule; reorder affordability
= cash on hand (paid sales − expenses − buffer) vs recommendation cost;
daily and week-to-date P&L; expense capture from owner messages/photos
("courier 1,200" → expense). Annotates Inventory recommendations.

### 9.5 Leads (day tick)
Signals from events/customers/orders per §6; score = value × recency ×
likelihood (repeat buyers highest); respect `max_per_day`, `never_chase`,
snoozes; draft message from template in the owner's tone using corrections
history; `auto_send` false by default → drafts only.

### 9.6 Daily Brief (day tick, weekly on `brief.weekly_day`)
Compose from today's writes: sales and revenue, COD pending, stock warnings
with Finance's note, top leads, flags, replies auto-sent vs drafted,
"X messages, you touched Y", tomorrow's reminders. Weekly: what I learned
(new customers, aliases, patterns, threshold changes, earned-autonomy
suggestions). Parses owner chat commands into settings (§8).

### 9.7 Orchestrator + Ingest (foundation)
Ingest parses WhatsApp export format `[dd/mm/yy, hh:mm:ss] Name: text` and
`demo/day_N.json`; dedupes by (ts, sender, text). Orchestrator runs ticks
per §5.1, handles escalations into the Needs-You queue, and writes a tick
summary to audit.

## 10. Application features and screens (Streamlit, hackathon)

Sidebar: shop name, day counter, **Upload export**, **Next day ▶**,
**Fast-forward to day 7**, screen switcher.

1. **Inbox** — today's messages, classification chip, confidence, the
   agent's reply (sent / draft with Send-Edit-Dismiss / none), customer
   memory card on hover, "why" popover from audit.
2. **Needs you** — confirm list: pending orders (edit qty/variant/price,
   confirm, cancel), drafts awaiting send, flags (view evidence, mark
   handled, copy complaint draft), oversell conflicts. Counter "47 · 4".
3. **Orders** — table by status with filters; drill into an order: items,
   customer, timeline, replies, ledger lines; status buttons (packed,
   shipped + tracking, delivered, paid, refused).
4. **Stock** — products × variants with stock, velocity, days-to-stockout
   bar, reorder recommendations with Finance's affordability note; add
   product, adjust stock, record purchase.
5. **Finance** — today/week/month tiles (revenue, COGS, margin, expenses,
   profit), COD pending with aging, margin-per-product chart, underpricing
   alerts, add expense, export CSV.
6. **Customers & Leads** — customer list with history and risk; today's
   lead list with suggested message (copy / mark contacted / snooze / drop).
7. **Settings** — one tab per agent generated from the §8 registry
   (toggles, sliders, lists, text), plus Customer Agent mode matrix
   (message type × auto/draft/off), standard answers editor, business hours,
   banned topics; "reset to defaults"; shows last changed day.
8. **Brief & Activity** — today's brief, weekly learnings, chat box for
   owner commands, and the live agent activity log (audit) with undo on
   reversible actions.

Cross-cutting: every agent write visible in the activity log; undo for
stock adjustments, order status, replies (mark unsent in demo); Roman Urdu
labels alongside English; keyboard-free demo (big buttons).

## 11. Learning mechanisms (where each lives)

1. Customer memory → `customers`, surfaced in Analyzer, Customer Agent, Leads.
2. Corrections → `corrections`; last N injected per agent; alias promotion.
3. Patterns → Inventory/Finance compute daily into `settings[*.patterns]`.
4. Escalation tuning → weekly pass adjusts thresholds within bounds; floor
   kinds untouched.
5. Earned autonomy → weekly suggestion per message type (§9.2).
6. Owner-tone model → Customer Agent and Leads use the owner's edited
   replies as few-shot style examples.

## 12. Scope tiers

**Tier 0 — hackathon (target ≤ 5 h).** Foundation; all six agents at the
behaviour in §9 with the defaults in §8; screens 1, 2, 4, 5, 7 (Customer
Agent matrix + Finance + Inventory tabs editable; others shown with
defaults), 8; demo data days 1–7; simulated sends. Optional: Twilio
sandbox webhook (45 min), ADK wrapper (45 min).

**Tier 1 — pilot (1–2 weeks).** WhatsApp Business API; real sends with the
mode matrix; screens 3 and 6 complete; mobile layout; onboarding wizard
(import catalogue from photos, set standard answers); expense capture from
receipt photos; CSV/PDF exports; nightly scheduler instead of "Next day".

**Tier 2 — product.** Multi-shop accounts and auth; Urdu voice brief;
Supplier Agent (price research, reorder drafts); courier integrations
(TCS/Leopards tracking); bank-ready statements; opt-in credit profile;
Instagram DM connector; team roles (helper vs owner).

## 13. Demo data and script

Shop "Amna's Lawn": 6 products × 2–3 variants, 12 customers, 7 days,
~50 messages mixing Roman Urdu and English. Includes: 1 OTP scam,
1 harassment thread, 1 repeat buyer, 1 bargainer, 1 COD refusal,
1 "small change" complaint, 1 alias ("wo blue wala"), 2 price questions
(auto-replied), 1 payment screenshot (auto-acknowledged), stock set so Blue
M runs out on day 5.

Script (3 min): Day 1 upload → inbox sorts live, price question auto-answered
in Roman Urdu, one order to confirm, owner fixes 1→2 pieces. Day 2 → scam
flagged with evidence; nothing auto-replied to it. Day 5 → stock-out warning
+ Finance "affordable, Rs 18k in COD". Settings: flip "order_confirm" to
auto, show next message auto-confirmed. Day 7 → weekly brief, "47 messages,
you touched 4", "what I learned", earned-autonomy suggestion.

## 14. Build split (parallel chats)

**Step 0 — Foundation (one chat, ~60 min):** repo, schema + `Store`,
`llm`, `RunContext`/`AgentResult`, settings registry + loader, Ingest,
orchestrator with stub agents, Streamlit shell with sidebar + Settings
screen generated from the registry, demo days 1–2, `make demo` green.

**Step 1 — Six agent chats in parallel (~60–75 min each):** each owns
`agents/<name>.py`, `prompts/<name>.md`, `tests/test_<name>.py`, one line in
`agents/__init__.py`. Each receives this doc + its §9 section + §8 keys.

**Step 2 — Screens chat (parallel with Step 1, ~75 min):** Inbox, Needs you,
Stock, Finance, Brief & Activity against the store (uses stub outputs until
agents land).

**Step 3 — Integration (one chat, ~60 min):** wire agents, run 7 days, fix
mismatches, finish demo data, rehearse; optional Twilio/ADK.

Repo layout:
```
dukaan_team/
  app.py  screens/ (inbox.py needs_you.py orders.py stock.py finance.py customers.py settings.py brief.py)
  core/ store.py schema.sql llm.py context.py orchestrator.py ingest.py settings_registry.py
  agents/ __init__.py chat_analyzer.py customer_agent.py inventory.py finance.py leads.py daily_brief.py
  prompts/ <agent>.md
  demo/ day_1.json … day_7.json export_sample.txt catalogue.json
  tests/
  docs/superpowers/specs/
```

## 15. Left to the builder

Gemini model ids per `fast`/`strong`; JSON-schema mechanism; exact Roman
Urdu phrasing; Streamlit layout details; whether Orchestrator run order
becomes model-decided (polish only); Twilio vs Meta for the live path.
