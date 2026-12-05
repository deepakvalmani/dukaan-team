# 11 · Customer Agent (store tables + `customer_agent.py` + prompt)

Read `10-homechef-shared-contract.md` first. You own the brain of the demo.
Target: T0 tasks done in 35 minutes.

## Prompt to paste into your chat

```
You are building the Customer Agent for "Dukaan Team for Home Chefs" in the
repo at <path>. Read docs/briefs/10-homechef-shared-contract.md and
docs/superpowers/specs/2026-12-05-homechef-design.md sections 3, 6, 7, 8.

Existing code to reuse: store.py (SQLite Store class with settings/audit
helpers), agents.py (llm_json(system, user) -> dict with retries and .env
loading; llm_available()). Do not write a new LLM wrapper.

Build, test-first with pytest, in this order:

1. store.py: add tables menu_items, rules, customers (phone unique),
   conversations, messages, orders (new schema from spec section 6), flags.
   Add the helpers listed in the shared contract exactly with those names
   and signatures. load_menu(path) reads demo/menu.json. If demo/menu.json
   is missing yet, create a 3-item placeholder matching the Menu JSON schema
   in the contract.

2. customer_agent.py:
   - apply_guards(store, conv, proposal, now) -> (proposal, reasons). Enforce:
     unit_price >= floor_price (else set to floor, reason "floor"); qty <=
     remaining capacity (daily_capacity - sold_today); requested_time >=
     now + sum(prep_minutes*qty capped by max_parallel) + buffer (else push
     and reason "time"); delivery area must be in rule delivery.areas else
     mode pickup (reason "area"); rounds >= negotiation.max_rounds -> state
     ready_for_chef with last_offer attached (reason "max_rounds"); text
     matching rule safety.block_patterns -> state blocked + flag (reason
     "scam"); state ready_for_chef only if cart non-empty, all prices >=
     floor, delivery or pickup set, requested_time set, customer name set
     (else state collecting_details, reason "missing:<field>").
   - handle_inbound(store, phone, name, text, channel="sim") -> dict as in
     the contract. Payload to the model: state, cart, rules, compact menu,
     last 10 messages, now, kitchen hours. Parse the JSON proposal
     {next_state, reply, cart, delivery, requested_time, offer_price,
     reason, flag}. On RuntimeError from llm_json use heuristic_turn()
     (keyword menu lookup; answer price/prep/ingredients; otherwise ask
     what they'd like) and set source="fallback (<reason>)". Run
     apply_guards. If a guard changed price/qty/time, rewrite the reply
     with a short Roman Urdu line explaining the new value (templates in
     code). Save in/out messages with state_after and reason. On
     ready_for_chef create order status awaiting_chef, set conversation
     awaiting_chef, reply "Chef se confirm karwa deti hoon, 2 min." Audit
     every decision: agent="customer_agent", action, entity, id, reason.
   - chef_decide(store, order_id, decision, eta_minutes=None, note="").
     confirm: order confirmed, ready_at=now+eta, conversation confirmed,
     message "Order confirmed ✅ {items}. {eta} min mein ready, {time} tak
     pohanch jayega. {signature}". counter: order countered, conversation
     negotiating with rounds=0, message with the note. reject: order
     rejected, conversation rejected, polite message with the note. Store
     the message as direction "out", source "chef". If channel is
     "whatsapp" and module outbound exists, call outbound.send(phone,
     text). Return {"customer_message", "state"}.

3. prompts/customer_agent.md: system prompt. Persona: the chef's assistant,
   warm, short Roman Urdu + English, never promises what the rules forbid,
   never confirms an order (only the chef does), negotiation style from
   rules (bundle_first: offer an add-on before dropping price; firm: never
   below price; flexible: down to floor in 2 steps). Must output only JSON
   with the fields above. Include 3 few-shot examples: price question,
   lowball offer, ready-to-hand-off.

Tests: tests/test_store.py (load_menu, rules), tests/test_guards.py (one
test per guard listed above), tests/test_flow.py::test_demo_script that
monkeypatches customer_agent.llm_json with canned proposals for the 3
demo messages ("biryani kitne ki hai? 2 plate chahiye, 900 mein do do" ->
counter at floor; "theek hai, Gulshan block 6, 8 baje" -> collecting name;
"Ali" -> ready_for_chef) and asserts an awaiting_chef order with total >=
floor total, then chef_decide confirm with eta 45 returns a message
containing "45".

Run python -m pytest -q until green. Then run one live turn:
python -c "from store import Store; import customer_agent as c; s=Store('live.sqlite'); s.load_menu('demo/menu.json'); print(c.handle_inbound(s,'+923001112222','Judge','biryani kitne ki hai?'))"
Commit after each numbered step on branch agent/<name>. Do not touch
app.py or ui/.
```

## Acceptance (T0)

- `python -m pytest -q` green.
- Live turn returns a Roman Urdu reply with `source == "llm"` on
  `gemini-3.5-flash-lite` (or a readable fallback reason).
- A lowball never ends in an agreed price below floor; verified by test and
  by reading the audit rows.

## T1 additions (if time)

- `heuristic_turn` handles add-on and portion questions.
- `summarize_for_chef(conv) -> str` one-line card summary for the board.
