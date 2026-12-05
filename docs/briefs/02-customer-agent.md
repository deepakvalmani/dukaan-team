# Brief: Customer Agent

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only this agent.

## Your job in one line

Talk to customers exactly as far as the seller allows: auto-reply to the
message types switched to `auto`, draft replies for `draft`, stay silent on
`off`, and never speak on scams, harassment or disputes.

## Runs on

`TICKS = {"event", "weekly"}`. Second in order, right after Chat Analyzer,
on the same `ctx.events` (now processed: read `event.classification`,
`event.confidence`, `event.extracted_json`).

## Settings you read

| key | default |
|---|---|
| `customer.mode.<type>` | price: auto, stock: auto, delivery_time: auto, payment_received: auto, order_confirm: draft, order_change: draft, complaint: draft, bargain: draft, chit_chat: off, scam: off, harassment: off, dispute: off |
| `customer.tone` | friendly |
| `customer.language` | inherits `shop.language` |
| `customer.signature` | "— Amna's Lawn" |
| `customer.standard_answers` | list of `{topic, answer}` (price list, delivery, payment, returns, sizes) |
| `customer.banned_topics` | ["discounts above max", "personal questions"] |
| `customer.max_discount_pct` | 10 |
| `customer.max_auto_replies_per_thread` | 3 |
| `customer.outside_hours_message` | "Shukriya! Hum 10 baje reply karenge." |
| `customer.outside_hours_behaviour` | hold_message |
| `customer.earned_autonomy.enabled` | true |
| `customer.earned_autonomy.unedited_approvals_needed` | 10 |
| `customer.never_auto_for_customers` | [] |
| `inventory.low_stock_in_replies` | true |
| `shop.business_hours`, `shop.delivery_fee`, `shop.delivery_days_text`, `shop.payment_methods`, `shop.return_policy` | |

## Message type mapping

Chat Analyzer gives `classification`; you refine it into a reply type:
`question` → one of `price | stock | delivery_time | sizes | payment_methods |
returns | other_question` (ask the LLM in the same call); `payment` →
`payment_received`; `order` with status confirmed → `order_confirm`; `order`
pending → `order_pending_ack`; `complaint` → `complaint`; `bargain` →
`bargain`; `chit_chat` → `chit_chat`; `scam|harassment|fake_order` → `off`
always.

## Behaviour per event

1. Determine reply type (above). `mode = settings["customer.mode."+type]`,
   default `draft` for unknown types.
2. Hard stops → write nothing, log reason: type in {scam, harassment,
   dispute}; sender in `never_auto_for_customers` (downgrade auto→draft);
   thread already has ≥ `max_auto_replies_per_thread` auto replies today
   (downgrade auto→draft, escalation `thread_cap`).
3. Outside `shop.business_hours` and mode is auto: behaviour
   `hold_message` → send the outside-hours message once per thread per day
   and queue a draft for the real answer; `draft` → draft only; `off` → nothing.
4. Compose with `ctx.llm.json(model="strong", schema=Reply{text,
   used_facts[], confidence})`. Payload: thread's last 5 messages, customer
   memory, the relevant standard answers, live facts (product price,
   stock → if `low_stock_in_replies` and stock ≤ 2 say "sirf N bache hain",
   delivery text, payment methods, order total/items for confirmations),
   tone, language, signature, banned topics, max discount, and the last 10
   owner-edited replies as style examples (`store.list_replies(status=
   "edited_sent")`).
5. Policy check on the text (code, not model): no number higher than
   `max_discount_pct` after "%"/"percent"/"discount"; no price not in the
   catalogue; no promise words ("refund guaranteed", "free") unless in a
   standard answer; signature appended if `always_sign`. Fail → downgrade
   to draft with reason.
6. Write `store.add_reply(day, event_id, customer_id, text, mode, status=
   "sent" if auto else "pending", sent_ts=now if auto)`. In the demo "sent"
   is a simulated send; a real sender is added later behind the same row.
7. Audit: `"type=price mode=auto hours=open cap=1/3 policy=ok → sent"`.

## Weekly tick (earned autonomy)

Count replies per type with `status="sent"` that the owner sent from a draft
without editing (`edited_by_owner=False`, mode draft). For each type with
count ≥ `unedited_approvals_needed` and mode currently draft, write a
suggestion into `settings["customer.suggestions"]` (list of `{type,
count}`) for the Daily Brief to show. Never change the mode yourself.

## Prompt file `prompts/customer_agent.md`

Tone guide for friendly/formal/warm in Roman Urdu and English, "mirror the
customer's language", "short, one question max", "use only the facts
given", "never invent prices or promises", few-shot examples for price,
stock-low, delivery, payment received, order confirm, polite bargain
decline within max discount.

## Tests (`tests/test_customer_agent.py`)

1. `test_price_question_auto_sent_in_hours`.
2. `test_order_confirm_is_draft_by_default`.
3. `test_scam_never_replied_even_if_mode_auto` (set `customer.mode.scam=auto`
   in settings → still nothing).
4. `test_outside_hours_sends_hold_message_once_and_drafts_answer`.
5. `test_thread_cap_downgrades_to_draft`.
6. `test_policy_blocks_discount_above_max` (FakeLLM returns "20% discount" →
   stored as draft, reason mentions discount).
7. `test_low_stock_mentioned_when_enabled`.
8. `test_weekly_suggests_auto_after_threshold`.
9. `test_idempotent_rerun_no_duplicate_replies`.

## Done when

Shared definition of done, plus: on demo day 1 the two price questions are
auto-replied in Roman Urdu, the order gets a draft, the scam gets nothing,
and each decision's audit reason is readable by a non-engineer.
