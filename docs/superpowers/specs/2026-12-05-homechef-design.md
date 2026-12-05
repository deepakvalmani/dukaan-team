# Dukaan Team for Home Chefs — design (v3, supersedes v2)

GDG on Campus @ KSBL, 2026-12-05. MVP to demo to a panel. Real messaging APIs
come after the event; the demo runs on a simulated WhatsApp panel plus the
Twilio WhatsApp sandbox.

## 1. The four answers

**Problem.** A home chef does two full jobs: cooking, and handling every
customer conversation by hand. Menu questions, ingredients, prep time,
add-ons, haggling, time-wasters, address collection, confirmations: all in
WhatsApp and Instagram DMs, while the stove is on.

**Pain points.** (1) Every customer needs a live reply or they go elsewhere.
(2) The same questions all day: menu, price, ingredients, time. (3) Haggling
eats margin and patience. (4) Half the chats never become orders and still
cost time. (5) Orders get mis-noted: wrong portion, wrong address, wrong
time. (6) Capacity is promised twice. (7) No single view of what is
confirmed, cooking, or pending.

**Audience.** Home chefs and home-based food sellers taking 5–50 orders a day
over WhatsApp/Instagram: one person, one phone, no staff, Roman Urdu +
English. Later: small cloud kitchens and bakers.

**Solution.** A Customer Agent handles the whole conversation in a defined
flow and inside the chef's rules: menu, questions, negotiation down to a
floor price, add-ons, delivery details, capacity and prep time. When an
order is complete it lands on the chef's dashboard as "awaiting your
confirmation." The chef confirms with one tap and an ETA (or counters or
rejects); the agent tells the customer. The chef keeps the final call and
never types a negotiation again.

## 2. Goals / non-goals / anti-goals

**Goals.** Live conversation a judge can drive; visible negotiation inside
rules; chef confirmation loop closed end to end; a dashboard that reads at a
glance; every agent reply explains itself; works on the Twilio sandbox from a
real phone.

**Non-goals (this build).** Instagram DMs (no sandbox), payments, courier,
analytics, multi-chef accounts, voice.

**Anti-goals.** The agent confirming an order on its own. The agent going
below the floor price or promising capacity/time the rules do not allow. A
scripted demo: every reply is a live model call constrained by code.

## 3. Conversation flow (the Customer Agent's state machine)

```
new ──► browsing ──► asking ──► building_cart ──► negotiating ──► collecting_details
                                      ▲                │                  │
                                      └────────────────┘                  ▼
         rejected ◄── awaiting_chef ◄──────────────────────────── ready_for_chef
             │             │
             ▼             ▼
       customer told   confirmed ──► customer told (ETA) ──► closed
```

State lives in `conversations.state` + `conversations.cart_json`. Each
inbound message = one agent turn: the model gets the state, the menu, the
rules and the last 10 messages, and must return the next state, the cart
delta, the reply, and a reason. Code validates every transition and every
price before anything is saved or sent.

**Guards enforced in code, not by the model:**
- Agreed unit price ≥ item floor price. Below floor → agent counters with
  the floor or a bundle (rule: `negotiation.style`).
- Quantity ≤ remaining daily capacity for that item; else offers a smaller
  quantity or a later slot.
- Requested time ≥ now + prep_time(cart) + buffer; else proposes the
  earliest feasible time.
- Delivery area in `delivery.areas` else pickup offered.
- Max `negotiation.max_rounds` counter-offers, then "chef se pooch leti hoon"
  and hands off as `ready_for_chef` with the customer's last offer attached.
- Scam/harassment patterns → state `blocked`, no reply, flag for the chef.
- `ready_for_chef` requires: ≥1 item, agreed prices, delivery or pickup,
  time, name/phone.

## 4. Chef dashboard

Screens (one Streamlit app, custom components for the board and chat):

1. **Orders board** — four columns: *Negotiating* (live conversations with
   cart so far), *Awaiting you* (ready_for_chef, highlighted), *Confirmed*
   (with ETA and "ready at"), *Rejected/Lost*. Card: customer, items × qty,
   agreed total vs floor total (margin chip), delivery/pickup + time, last
   message, elapsed time. Click → drawer with full transcript, cart editor,
   buttons **Confirm** (ETA picker), **Counter** (price/time; agent relays),
   **Reject** (reason; agent relays politely).
2. **Live chat (simulator)** — WhatsApp-styled panel: pick or create a
   customer, type as them, see the agent reply within seconds, state chip
   and reason under each agent bubble. Same code path as the webhook.
3. **Menu & rules** — items: name, description, price, floor_price,
   prep_minutes, ingredients, allergens, add_ons [{name, price}], portions,
   daily_capacity, available_today. Rules: negotiation style
   (firm/flexible/bundle_first), max_discount_pct, max_rounds, delivery
   areas + fees, hours, buffer minutes, tone, language, signature. Validated;
   saved to store.
4. **Activity** — agent cards (Customer Agent, Guard, Chef) lighting up per
   turn with handoffs; log lines with reasons; "today: N conversations,
   M orders, chef touched K".
5. **Settings** (small) — shop name, hours, Twilio status.

## 5. Channels

- **Simulator**: in-app; `POST /inbound`-equivalent function
  `handle_inbound(store, phone, name, text) -> reply`.
- **Twilio WhatsApp sandbox**: `webhook.py` (FastAPI) receives Twilio form
  posts (`From`, `Body`, `ProfileName`), calls `handle_inbound`, returns
  TwiML with the reply. Exposed via ngrok; URL pasted into the sandbox
  config. Chef confirmations trigger an outbound message via Twilio REST
  (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`).
- Real WhatsApp Business API / Instagram: after the event; same
  `handle_inbound` + outbound sender interface.

## 6. Data model (SQLite)

```
menu_items(id, name, description, price, floor_price, prep_minutes, ingredients_json,
           allergens_json, add_ons_json, portions_json, daily_capacity, sold_today,
           available_today)
rules(key, value_json)                      -- negotiation/delivery/hours/tone
customers(id, phone, name, first_seen, last_seen, orders_count, notes)
conversations(id, customer_id, channel, state, cart_json, agreed_total, floor_total,
              delivery_json, requested_time, rounds, last_offer, created_at, updated_at,
              chef_note)
messages(id, conversation_id, ts, direction, text, state_after, reason, source)
orders(id, conversation_id, customer_id, items_json, total, status, eta_minutes,
       ready_at, created_at, decided_at, decision_note)
       status: awaiting_chef | confirmed | countered | rejected | delivered
flags(id, conversation_id, kind, evidence, status)
audit(id, ts, agent, action, entity, entity_id, reason)
```

## 7. Agent interface

```python
def handle_inbound(store, phone: str, name: str | None, text: str, channel="sim") -> dict
    # -> {"reply": str, "state": str, "conversation_id": int, "reason": str, "order_id": int|None}
def chef_decide(store, order_id: int, decision: "confirm"|"counter"|"reject",
                eta_minutes: int|None = None, note: str = "") -> dict
    # -> {"customer_message": str, "state": str}
```

Model call: `llm_json(system=prompts/customer_agent.md, user=payload)` →
`{next_state, reply, cart:[{item_id, qty, unit_price, add_ons[]}], delivery:{mode, area,
address}, requested_time, offer_price, reason, flag}`; code validates with the
guards in §3 and may rewrite `reply` (e.g. replace a below-floor acceptance
with a counter) and `next_state`.

## 8. Settings (rules)

| key | default |
|---|---|
| negotiation.style | bundle_first |
| negotiation.max_discount_pct | 10 |
| negotiation.max_rounds | 3 |
| negotiation.allow_free_addon_as_sweetener | true |
| delivery.areas | {"Gulshan":150,"Johar":150,"DHA":250,"Clifton":250} |
| delivery.pickup_allowed | true |
| kitchen.hours | 11:00–22:00 |
| kitchen.buffer_minutes | 15 |
| kitchen.max_parallel_orders | 4 |
| chat.language | roman_urdu |
| chat.tone | warm |
| chat.signature | "- Amna's Kitchen" |
| chat.outside_hours_message | "Kitchen 11 baje khulti hai, order note kar leti hoon." |
| safety.block_patterns | otp, account block, link, advance payment |

## 9. Demo script (3 min)

1. Open the board: 1 confirmed order cooking, 1 negotiating.
2. Judge types in the simulator (or their phone): "biryani kitne ki hai?
   2 plate chahiye, 900 mein do do" → agent shows price, counters at floor
   with a free raita, explains prep time.
3. Judge: "theek hai, Gulshan block 6, 8 baje" → agent checks capacity +
   time, collects name, hands off: "chef se confirm karwa deti hoon".
4. Card appears in *Awaiting you*; chef clicks Confirm, ETA 45 → customer
   gets "Confirmed, 8:00 pe pohanch jayegi."
5. Activity panel shows the handoff chain and the reasons; "today: 6 chats,
   4 orders, chef touched 4 buttons".

## 10. Scope tiers

- **T0 (40 min):** store, agent with guards, board (plain), simulator,
  activity log, menu from JSON.
- **T1 (+25 min):** styled board + chat + agent cards, menu editor with
  validation, error/empty states.
- **T2 (+20 min):** Twilio sandbox inbound + outbound on confirm.
- **Later:** WhatsApp Business API, Instagram, payments, analytics.
