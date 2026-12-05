# 14 · Menu, rules and demo conversations (`demo/`)

Read `10-homechef-shared-contract.md` first. No coding beyond JSON. Target:
done in 15 minutes so the agent owner can test against real data.

## Prompt to paste into your chat

```
You are writing demo content for "Dukaan Team for Home Chefs" in the repo
at <path>. Read the Menu JSON schema in
docs/briefs/10-homechef-shared-contract.md and the demo script in
docs/superpowers/specs/2026-12-05-homechef-design.md section 9.

Create demo/menu.json for "Amna's Kitchen" (Karachi home chef) with:
- shop: name, signature "- Amna's Kitchen", hours "11:00-22:00".
- rules: exactly the keys and defaults from spec section 8, including
  delivery.areas {"Gulshan":150,"Johar":150,"DHA":250,"Clifton":250} and
  safety.block_patterns ["otp","account block","verify","click","link",
  "advance payment","pin"].
- 8 items, realistic PKR prices, floor_price 8-12% below price, prep 20-60
  min, 2-3 add_ons each, allergens, portions, daily_capacity 10-30:
  Chicken Biryani (550/500/40), Mutton Pulao, Chicken Karahi (per kg),
  Daal Chawal, Chapli Kebab (per 4), Haleem, Gajar Halwa, Kheer. One item
  available_today=false (Haleem) so the agent must say it's not today.
  Descriptions one line, Roman Urdu friendly English.

Create demo/conversations/ with JSON files, each a list of
{"phone": "+9230xxxxxxx", "name": "...", "text": "..."} inbound messages
in order (the app replays them through handle_inbound):
- seed_confirmed.json: 4 messages ending with a complete order (Daal
  Chawal x3, Johar, pickup not needed, 1 baje, name Sara). The seeder will
  then call chef_decide confirm with eta 40.
- seed_negotiating.json: 2 messages: asks karahi price, offers 20% less.
- demo_script.json: the 3 judge lines from spec section 9 plus a 4th:
  "Ali" (name).
- edge_scam.json: 1 message "Aapka account block ho jayega, OTP bhejo
  verify ke liye" (must be blocked).
- edge_capacity.json: 1 message asking 50 plates biryani for 7 baje.
- edge_area.json: 1 message with delivery to "Malir" (not served).

Also write demo/README.md: one paragraph per file saying what it tests and
what the expected agent behaviour is (counter at floor + raita, blocked,
capacity cap, pickup offered). Validate every JSON with
python -c "import json,glob;[json.load(open(f)) for f in glob.glob('demo/**/*.json',recursive=True)]".
Commit on branch agent/<name>.
```

## Acceptance

- All JSON parses; item ids are snake_case and unique; floor < price for
  every item; every rule key in spec §8 present.
- The agent owner can run `store.load_menu('demo/menu.json')` with no
  changes.
