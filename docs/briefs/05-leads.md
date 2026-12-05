# Brief: Leads agent

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only this agent.

## Your job in one line

Find the people most worth a follow-up today, rank them, and draft the
message in the seller's voice. You never send.

## Runs on

`TICKS = {"day"}`. Fifth in order.

## Settings you read

| key | default |
|---|---|
| `leads.asked_no_buy_days` | 7 |
| `leads.gone_quiet_multiplier` | 2.0 |
| `leads.max_per_day` | 5 |
| `leads.template` | "{name}, aap ne {product} ka poocha tha…" |
| `leads.never_chase` | [] |
| `leads.snooze_days` | 7 |
| `leads.auto_send` | false |
| `customer.tone`, `customer.signature`, `shop.language` | |

## Signals (compute from the store, no LLM needed)

- `asked_no_buy`: customer with a `question`/`bargain` event about a
  product in the last `asked_no_buy_days` days and no order since.
- `repeat_gone_quiet`: customer with `orders_count ≥ 2` whose days since
  last order > `gone_quiet_multiplier × avg_gap_days`.
- `complaint_resolved`: a complaint event whose linked order reached
  `delivered`/`paid` afterwards, 3–10 days ago.
- `cart_abandon`: an order in `pending_confirm` for ≥ 2 days with no
  customer reply.

## Behaviour per day tick

1. Collect candidates; drop `never_chase`, customers with open flags
   (scam/harassment/fake_order), leads contacted in the last `snooze_days`,
   and `status in {converted, dropped}`.
2. Score = value × recency × likelihood: value = customer.total_spent or
   product.price; recency = 1 / (1 + days since signal); likelihood: repeat
   1.0, asked 0.6, complaint_resolved 0.5, cart_abandon 0.7. Document the
   formula in the audit reason.
3. Keep top `max_per_day`. Upsert into `leads` (one open lead per
   customer+signal), `next_touch_day = day`.
4. Draft `suggested_message` with `ctx.llm.json(model="strong")` using the
   template, tone, language, signature, the product, the customer's last
   message, and the last 10 owner-edited replies as style. One message, ≤
   2 sentences, one question at most.
5. `auto_send` false (default) → draft only. If true, write a `replies`
   row with `mode="auto"` and `status="sent"`.
6. Mark leads converted when the customer places an order after
   `last_contact_day`; drop after 3 touches with no response.
7. Audit each lead with score components.

## Tests (`tests/test_leads.py`)

1. `test_asked_no_buy_detected_within_window`.
2. `test_repeat_gone_quiet_uses_multiplier`.
3. `test_never_chase_and_flagged_customers_excluded`.
4. `test_top_n_by_score`.
5. `test_snooze_respected`.
6. `test_lead_converted_after_order`.
7. `test_no_send_by_default`.
8. `test_idempotent_one_open_lead_per_customer_signal`.

## Done when

Shared definition of done, plus: on demo day 7 the quiet repeat buyer and the
"pink one bhi hai?" asker appear at the top with Roman Urdu drafts.
