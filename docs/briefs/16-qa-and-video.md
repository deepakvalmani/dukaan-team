# 16 · QA, scenarios and fallback video

Read `10-homechef-shared-contract.md` first. You make sure the demo cannot
die on stage. Light coding (pytest scenarios), mostly running things.

## Prompt to paste into your chat

```
You are the QA owner for "Dukaan Team for Home Chefs" in the repo at
<path>. Read docs/briefs/10-homechef-shared-contract.md, spec sections 3
and 9, and demo/README.md.

1. tests/test_scenarios.py: parametrised over
   demo/conversations/*.json. For each file, create a fresh Store in
   tmp_path, load_menu, replay messages through
   customer_agent.handle_inbound with llm_json monkeypatched to raise
   RuntimeError (forces the heuristic fallback, so tests are deterministic
   and offline). Assert per file:
   - demo_script: final state in {collecting_details, awaiting_chef};
     no cart unit_price < floor.
   - edge_scam: state blocked, one open flag kind "scam", reply == "" or None.
   - edge_capacity: cart qty <= daily_capacity and "capacity" in guards.
   - edge_area: delivery mode pickup and "area" in guards.
   - seed_confirmed: order created awaiting_chef; chef_decide confirm
     eta 40 -> order confirmed with ready_at set.
   Also test that handle_inbound never raises for an empty string, an
   emoji-only message, and a 2000-char message.

2. scripts/live_run.py: replays demo_script.json live (real LLM) and prints
   each reply, state, guards and source, then runs chef_decide confirm 45.
   Exit code 1 if any source is a fallback, so we know before going on
   stage whether the key has quota.

3. scripts/preflight.ps1: checks python, .env keys present (prints only
   names), pytest green, streamlit importable, GET http://localhost:8000/health
   if webhook running. Prints a one-screen OK/FAIL table.

Run everything; file issues to owners in the group chat as
"<file>: expected X, got Y". Commit on branch agent/<name>.
```

## Rehearsal checklist (after T0 and again after T2)

- [ ] `scripts/preflight.ps1` all OK
- [ ] `python scripts/live_run.py` all `source == llm`
- [ ] Reset demo → board shows 1 confirmed + 1 negotiating
- [ ] Walk spec §9 with a stopwatch; under 3:00 including talking
- [ ] Confirm from drawer updates Confirmed column and Live chat shows the
      chef's message
- [ ] Twilio: "hi" from a phone shows up in Live chat within 5 s
- [ ] Record a screen video of the full run (OBS or Xbox Game Bar, Win+G),
      save to `docs/pitch/demo-fallback.mp4` (not committed if > 50 MB; keep
      on a laptop + phone)
- [ ] Second laptop has the repo cloned and `.env` copied

## If something dies on stage

| Symptom | Do |
|---|---|
| Reply says "fallback (RESOURCE_EXHAUSTED)" | Keep going; say "rate limit, the rules still run in code"; the guards and handoff still work |
| Twilio silent | Switch to Live chat tab, same code path |
| Streamlit error | Sidebar → Reset demo; if it persists, play the video |
