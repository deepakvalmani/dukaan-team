# 15 · Pitch, proposal page and judge Q&A (`docs/pitch/`)

Read `10-homechef-shared-contract.md` first. No code. The current proposal
page and Claude Doc describe the old "women sellers back office"; they must
be rewritten for the home-chef story.

## Prompt to paste into your chat

```
You are writing the pitch for "Dukaan Team for Home Chefs", a hackathon MVP
at GDG on Campus @ KSBL (2026-12-05). Read
docs/superpowers/specs/2026-12-05-homechef-design.md sections 1, 2, 9 in
the repo at <path>. Write generic, gender-neutral copy ("the chef", "they").
Keep it plain; no buzzwords, no em-dashes.

Produce in docs/pitch/:

1. script.md: a 3-minute spoken script with timestamps.
   0:00 problem (one chef, two jobs); 0:30 who (home chefs, 5-50
   orders/day on WhatsApp/Instagram, one phone); 0:50 live demo narration
   matching spec section 9 step by step (what the judge types, what the
   agent does, what the chef clicks); 2:15 why agentic (one agent runs a
   defined flow with code-enforced rules; the human keeps the final call;
   every reply explains itself); 2:40 what's next (WhatsApp Business API,
   Instagram, payments, multi-chef); 2:55 close.

2. slides.md: 7 slides, title + max 4 bullets each: Problem, Who,
   How it works (state machine in words), Live demo, Guardrails (floor
   price, capacity, time, areas, max rounds, scam block), Why now /
   business (per-chef monthly subscription Rs 1,500-3,000; saves 2-3
   hours/day; margin protected), Next steps.

3. qa.md: 15 likely judge questions with 2-3 sentence answers. Must
   include: "Isn't this just a chatbot?" (no: stateful flow, cart,
   negotiation inside rules, handoff, audit; the model never decides
   price), "What if the model hallucinates a price?" (code guards
   rewrite before send; show the test), "How do you get WhatsApp access?"
   (Twilio sandbox now, Business API via a BSP later; Instagram Messaging
   API), "Why not let it confirm orders?" (capacity, cooking reality,
   trust; chef taps once), "Data privacy?" (local SQLite, phone numbers
   masked in logs, chef owns data), "How is this different from a food
   delivery app?" (chef keeps the customer relationship and margin; no
   commission), "What did you build in the hackathon vs before?",
   "Pricing and market size?" (Karachi home-chef groups, Instagram
   food pages), "What breaks?" (be honest: quota, language mix,
   ambiguous timing).

4. four-answers.md: the four answers from spec section 1 in under 120
   words each, for the submission form.

Then update docs/proposal/index.html: keep the design system (colours,
type) but replace all copy with the home-chef story: hero, four answers,
how the agent works (flow diagram as a horizontal list of states),
guardrails grid, demo screenshot placeholder, team. Remove every mention
of inventory/finance/leads agents.

Commit on branch agent/<name>.
```

## Also

- After T0 integration, take 3 screenshots (board with Awaiting card, Live
  chat mid-negotiation, Activity) into `docs/pitch/img/` and reference them
  in the proposal page.
- Rehearse the script against the real app with the QA owner (brief 16).
