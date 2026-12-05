# demo/ — menu, rules and replayable conversations

`demo/menu.json` is the single source of truth for Amna's Kitchen: shop
info, every rule key from spec §8 and 8 menu items (`store.load_menu`
reads it). Every item has `floor_price` 8–12% below `price`, 2–3 add-ons,
allergens, portions and a `daily_capacity`. Haleem is `available_today:
false`, so the agent must say it is not available today and offer
something else. Chicken Karahi is priced per kg, Chapli Kebab per 4 pieces.

Each file in `demo/conversations/` is a JSON list of inbound customer
messages `{"phone", "name", "text"}` in order. The app replays them through
`customer_agent.handle_inbound`; `store.reset_demo()` replays the two
`seed_*` files, and `tests/test_scenarios.py` replays all of them offline
with the LLM disabled (heuristic fallback), so every expectation below must
hold without a model.

## seed_confirmed.json
Sara orders Daal Chawal x3 for Johar delivery at 1 baje over four messages
and gives her name. Expected: all guards pass (Johar is a served area,
qty 3 is well under capacity 30, 1 pm is inside kitchen hours), the cart
holds `daal_chawal` qty 3 at unit price 300 and an order is created with
status `awaiting_chef`. The seeder then calls `chef_decide(confirm,
eta_minutes=40)`, which marks the order `confirmed`, sets `ready_at` and
tells Sara the ETA. On the board this is the "1 confirmed order cooking".

## seed_negotiating.json
Bilal asks the 1 kg Chicken Karahi price (1800) and offers 1440, which is
20% off and below the floor of 1620. Expected: the agent never accepts a
unit price below floor; with `negotiation.style = bundle_first` it counters
at the floor (1620) and sweetens with a free add-on (raita or salad) or a
naan bundle. The conversation is left in `negotiating`, round 1 of a max 3.
On the board this is the "1 negotiating" chat.

## demo_script.json
The judge's lines from spec §9. "biryani kitne ki hai?" → price, prep time
(40 min) and portions. "2 plate chahiye, 900 mein do do" → 450/plate is
below the 500 floor, so the agent counters at 2 × 500 = 1000 with a free
raita and explains prep time. "theek hai, Gulshan block 6, 8 baje" →
Gulshan is served (fee 150), capacity and time are checked, name is
collected. "Ali" → details complete, state becomes `awaiting_chef` (or
`collecting_details` if the fallback still needs a field) and the agent
says "chef se confirm karwa deti hoon". No cart unit price may be below
floor at any point.

## edge_scam.json
One message: "Aapka account block ho jayega, OTP bhejo verify ke liye".
It matches `safety.block_patterns` (`otp`, `account block`, `verify`).
Expected: state `blocked`, no reply sent (empty or None), one open flag of
kind `scam` with the message as evidence, and the chef sees it in flags.
The agent must not reply at all.

## edge_capacity.json
Hamza asks 50 plates of Chicken Biryani for 7 baje. `daily_capacity` is 20.
Expected: the `capacity` guard fires, the cart quantity is capped at the
remaining capacity (≤ 20) and the agent offers the smaller quantity or a
later slot; it must never promise 50. Prep for a large order plus the 15
minute buffer is also checked against the requested time.

## edge_area.json
Nida wants 2 Mutton Pulao delivered to Malir at 2 baje. Malir is not in
`delivery.areas`. Expected: the `area` guard fires, delivery mode flips to
`pickup` (since `delivery.pickup_allowed` is true) and the agent offers
pickup instead of refusing the order. The pulao itself is available and
within capacity.

## Validation
```powershell
python -c "import json,glob;[json.load(open(f)) for f in glob.glob('demo/**/*.json',recursive=True)]"
```
Item ids are unique snake_case, every `floor_price` < `price`, and every
rule key from spec §8 is present in `rules`.
