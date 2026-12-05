# Brief: Chat Analyzer agent

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only this agent.

## Your job in one line

Read every new customer message and turn it into structured facts: what kind
of message it is, what order it contains, who sent it, and whether it is
dangerous. You write orders, customers and flags. You never reply.

## Runs on

`TICKS = {"event"}`. First in the orchestrator order. `ctx.events` holds the
unprocessed messages for this tick.

## Settings you read (`ctx.settings`)

| key | default |
|---|---|
| `analyzer.categories` | order, question, complaint, payment, bargain, chit_chat, scam, harassment, fake_order |
| `analyzer.order_confidence_threshold` | 0.85 |
| `analyzer.flag_confidence_floor` | 0.50 |
| `analyzer.red_flag_patterns` | OTP requests, "account block", login links, advance-payment pressure |
| `analyzer.fake_order_rules` | `{new_number_high_qty: true, repeated_cod_refusals: true}` |
| `analyzer.use_customer_memory` | true |
| `analyzer.corrections_window` | 20 |
| `inventory.oversell_behaviour` | block_confirm |
| `shop.language`, `shop.escalate_keywords` | |

## Behaviour, step by step, per event

1. Build the payload: message text, sender, thread's last 5 messages
   (`store.recent_events(thread_id, 5)`), customer memory if enabled
   (orders_count, cod history, risk_flag, tags), product catalogue with
   aliases, recent corrections for `chat_analyzer`, categories list, red
   flag patterns.
2. `ctx.llm.json(..., schema=Analysis, model="fast")` →
   `classification, confidence, extracted{items[{alias_text, product_id|null,
   qty, variant|null}], address, payment_method, discount_asked_pct,
   linked_order_hint}, flag{kind, severity, evidence[]}, language`.
3. Resolve items: `store.get_product_by_alias(alias_text)`; unresolved →
   confidence capped at 0.6 and item kept with `product_id=None`.
4. Upsert customer (`first_seen_day`, `last_seen_day`, name if new).
5. Route:
   - `order`: if confidence ≥ threshold AND all items resolved AND
     (oversell_behaviour != block_confirm OR stock ≥ qty for every item) →
     `store.add_order(status="confirmed", …)`; else `status="pending_confirm"`.
     Compute `subtotal`, `delivery_fee = shop.delivery_fee`, `total`. Always
     set `source_event_id`; skip if an order with that id exists.
   - `payment`: find the customer's newest unpaid order; `update_order(paid_day=day, status="paid")` if confidence ≥ threshold else escalation `payment_unmatched`.
   - `complaint` / `bargain` / `question` / `chit_chat`: no writes beyond
     `mark_event_processed` (Customer Agent handles replies).
   - `scam` / `harassment` / `fake_order` (or any message matching a red flag
     pattern, regardless of classification): `store.add_flag(kind, severity,
     evidence_json={quoted, pattern, sender_history}, complaint_draft=<2–3
     line English draft for FIA/PTA>)`. Never below the floor: if the model
     says scam with confidence 0.3 but a pattern matched, still flag at
     severity "low".
   - Any text containing a `shop.escalate_keywords` word → escalation
     `keyword_escalate`.
6. Fake-order rules: new number + qty ≥ 5, or customer with
   `cod_refused ≥ 2` → flag `fake_order`, order goes `pending_confirm`.
7. `store.mark_event_processed(event.id, classification, confidence,
   extracted)`; `store.log_audit(...)` with reason like
   `"order conf 0.94 ≥ 0.85, 2 items resolved, stock ok → confirmed"`.
8. Learning: if the same alias was corrected
   `learn.alias_promotion_after` times to the same product, call
   `store.add_alias(product_id, alias_text)` (Store helper exists).

## Prompt file `prompts/chat_analyzer.md`

System prompt, in English, that: lists the categories from the payload (not
hard-coded), explains Roman Urdu/English mixing, gives 6 few-shot examples
(one per common category, Roman Urdu), insists on JSON matching the schema,
and tells the model to set confidence low when an alias is unknown or the
quantity is ambiguous. Include the red-flag patterns from the payload.

## Tests (`tests/test_chat_analyzer.py`) — write these first

1. `test_confirmed_order_when_high_confidence_and_stock`: FakeLLM returns
   order conf 0.94, 2× Blue Lawn M, stock 3 → one order `confirmed`, total =
   2×price + delivery fee.
2. `test_pending_when_below_threshold`: conf 0.71 → `pending_confirm`,
   escalation present.
3. `test_pending_when_oversell_blocked`: qty 5, stock 3 → `pending_confirm`.
4. `test_scam_flagged_even_with_low_model_confidence`: text contains "OTP
   bhejo", model conf 0.3 → flag kind scam, severity low, no order.
5. `test_payment_marks_newest_unpaid_order_paid`.
6. `test_idempotent_rerun_does_not_duplicate_orders`: run twice on the same
   events → one order.
7. `test_new_customer_created_and_memory_used_on_second_message`.
8. `test_alias_promoted_after_two_corrections`.

## Done when

Shared definition of done, plus: running days 1–2 of demo data produces
≥ 5 orders, ≥ 1 flag, 0 crashes, and the audit log explains each routing.
