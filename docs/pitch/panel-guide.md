# Dukaan Team — panel guide for the team

Read this once before the pitch. Section 1 is what everyone must be able to
say in their own words. Section 2 is who answers what. Section 3 is the Q&A.

## 1. The explanation (60 seconds, say it like this)

Millions of small sellers in Pakistan run their whole business inside
WhatsApp and Instagram chats. Every order, question, complaint and scam
arrives as a message, and every message needs the owner. Nothing records
what was sold, what is left, what it cost or who still owes. Existing tools
fail because they ask the seller to type everything into an English system
their customers never see.

Dukaan Team is a team of AI agents that read those chats and run the back
office. One agent reads every message and pulls out the orders and flags
the scams. One keeps stock and the books and warns before a stock-out.
One writes a short evening brief in Roman Urdu. The seller decides, per
message type, whether the agents may answer customers on their own, draft
a reply for one-tap sending, or stay silent. Uncertain items go to a
confirm list, every action is logged with a reason, and the system learns
from the seller's corrections.

It is not a chatbot. It watches a stream of events over days, keeps
memory, connects Monday's order to Friday's stock-out, and gets things
done inside limits the seller sets.

### How it works, in five sentences

1. Messages come in (chat export today, live WhatsApp API later) and are
   stored as events.
2. An orchestrator runs the agents in order: Analyzer on each new message,
   then Books and Brief at the end of the day.
3. Each agent is a Gemini call with a strict JSON output and a confidence
   score, plus plain code for all arithmetic.
4. All agents read and write one shared SQLite store; they never talk to
   each other directly, so they can be built and tested independently.
5. Everything an agent does is written to an audit log with a human-readable
   reason, which is the activity panel you see in the demo.

### What is built today vs what is designed

Say this before anyone asks. Built in the room: three agents (Analyzer,
Books = inventory + finance, Daily Brief), the orchestrator, the store, the
confirm list, the audit log, the settings table for reply modes, and a
simulated three-day week. Designed and in the repo, not built yet: a
separate Customer Agent, the Leads agent, the full settings screen, earned
autonomy, WhatsApp API connection. The messages and the passage of days are
simulated; every agent decision on screen is a live model call.

## 2. Who answers what

| Topic | Owner |
|---|---|
| Problem, audience, why now | pitch lead |
| Agent architecture, orchestrator, store, audit | tech lead |
| Demo driving + "what is simulated" | demo driver |
| Business model, go-to-market, competition | pitch lead |
| Safety, privacy, trust, bias | tech lead |

Rule: one person answers, others do not add on unless asked. Short answers.
If you do not know, say "we have not tested that yet; here is how we would".

## 3. Questions and answers

**Why is this an agent and not a chatbot?**
A chatbot answers a question. Our agents watch a stream of messages over
days, decide what each one means, update the books themselves, notice
problems across days, and learn from corrections. Nobody asks them
anything; they act, within limits the seller sets.

**Why several agents instead of one big prompt?**
Each agent has one job, its own prompt, its own tools and its own memory.
That makes each one more accurate, testable on its own, and buildable by a
different person. The orchestrator connects them: Books reads the orders
the Analyzer wrote; the Brief reads what both produced.

**Does it send messages to customers by itself?**
Only where the seller allowed it. Each message type has a mode: auto, draft
or off. Routine questions like price and delivery can be auto; anything with
money or complaints defaults to draft; scams and harassment are always off.
Every auto-sent message is logged and shown in the evening brief.

**What if it misreads an order?**
Every extraction carries a confidence score. Above the threshold it is
recorded; below it goes to a confirm list where the seller fixes it in one
tap. That fix is stored and shown to the agent next time. Wrong data never
enters the books silently.

**How does it learn?**
Four ways: it remembers customers and their history; it stores the seller's
corrections and uses them in the next prompt; it learns the shop's own
sales patterns for stock predictions; and it tracks what the seller ignores
so it stops interrupting them with it. Scam flags never relax.

**How does the chat get in? Is WhatsApp connected?**
Today: chat export, two taps in WhatsApp, then upload. Next: WhatsApp
Business API or Twilio, which needs Meta approval so it was not a
hackathon build. The agents do not change; only the input changes.

**What did you fake for the demo?**
The incoming messages and the passage of days. The classification,
extraction, stock maths, finance, drafts and the brief are all live. You
can upload your own export now.

**How accurate is it on Roman Urdu?**
Good enough to extract orders from messy, mixed-language messages with a
confidence score, and honest when it is unsure. The confirm list and learned
aliases ("wo blue wala" means Blue Lawn Medium) cover the rest.

**Privacy: these are other people's messages.**
Each seller's data stays in their own store, never pooled across sellers.
Only the model call leaves the device. We do not send anything outbound
unless the seller turned auto-reply on for that type.

**Who is the customer and how big is this?**
Chat-based sellers with 10 to 100 orders a month, one phone, no software.
Launch market: women selling clothing from home over WhatsApp and
Instagram, commonly estimated at more than a million people in Pakistan.
(Say "estimated"; we have not cited a source yet.)

**Why women sellers specifically?**
The pain is sharpest and no tool has reached them: mobility limits, Roman
Urdu, informal businesses, harassment in the inbox. The product works for
any chat-based seller; this is where we start.

**How do you make money?**
A subscription of about Rs 500 to 1,500 a month, less than one lost order
or one scam. Later: bundles with wallets and seller platforms that want
these sellers, a pro tier for agencies, and opt-in credit profiles built
from the ledger, with the seller's consent.

**Isn't this just a CRM?**
A CRM needs the seller to type everything in. This reads the chat and fills
itself, then reasons about it. The seller's job becomes confirming, not
entering.

**What about Daraz, Shopify, WhatsApp Business?**
They only see orders placed through them, or give labels and quick replies
without extraction, stock or books. These sales happen in chat.

**What was the hardest part?**
Making agents coordinate over time, not per message: an order on day 1 has
to become a stock warning on day 5 and a cash note the same day, without
double-counting when a day is re-run. And keeping extraction honest with
confidence and a confirm list.

**What would you do with a month?**
WhatsApp Business API, the separate Customer Agent and Leads agent, the
full settings screen, Urdu voice for the brief, and a pilot with 20
clothing sellers measuring missed orders and daily time spent on chat.

**Why Gemini?**
Strong on mixed-language text, native structured JSON output, and a fast
model for classification plus a stronger one for extraction and drafts
keeps cost low per seller.

**What happens if the model is down?**
Messages queue as unprocessed events; nothing is lost. The next tick picks
them up. In the UI the seller still sees raw messages.

## 4. Demo script (2.5 minutes, demo driver)

1. Day 1: click Next day. Point at chips appearing: order, question, scam.
   "Nobody typed anything in."
2. Open the confirm list. Fix 1 piece to 2. "That correction is now memory."
3. Day 2: stock table, Blue M red. Finance tile: COD pending.
4. Sidebar: switch price questions from draft to auto. Rerun day 1; the
   price replies now show as sent. "The seller decides what it may say."
5. Day 3: the brief in Roman Urdu. Read the last line aloud: messages in,
   messages the owner touched.
6. Scroll the activity log: "every decision has a reason."

If the API fails live, play the recorded run and say so.
