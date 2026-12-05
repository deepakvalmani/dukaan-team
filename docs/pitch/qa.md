# Judge Q&A: 15 likely questions

Short, honest answers. Two or three sentences each.

## 1. Isn't this just a chatbot?

No. A chatbot answers one message at a time with no memory of a deal. This
agent keeps a conversation state and a cart, negotiates inside the chef's
rules, hands a complete order to the chef, and writes an audit line with a
reason for every move. The model never decides a price; code checks every
price against the floor before it is sent.

## 2. What if the model hallucinates a price?

The model only proposes. Before any reply is saved or sent, the guard
compares every unit price against the item's floor price and the maximum
discount rule, and rewrites the reply with the floor or a bundle if the
proposal is too low. We have a test for exactly this case in
`tests/test_guards.py`, and we can show it.

## 3. How do you get WhatsApp access?

Today we use the Twilio WhatsApp sandbox, which works from any phone that
has joined it, including a judge's phone. After the event we move to the
WhatsApp Business API through a business solution provider, and the same
inbound function and outbound sender handle it. Instagram comes through the
Instagram Messaging API with the same interface.

## 4. Why not let the agent confirm orders?

Because the chef knows the kitchen. Capacity on the board is a number; what
is actually on the stove, what ran out, and what is realistic in the next
hour is in the chef's head. Trust matters too: a chef who sees one tap per
order keeps control, and a customer who gets a chef-confirmed time trusts
it more.

## 5. What about data privacy?

Everything runs on the chef's own machine in a local SQLite file. Phone
numbers are masked to the last four digits in logs, and the chef owns the
data outright. Nothing is pooled across chefs.

## 6. How is this different from a food delivery app?

A delivery app owns the customer and takes a commission on every order. Here
the chef keeps the customer relationship, the chat thread, and the full
margin. We charge a flat monthly subscription, not a cut.

## 7. What did you build in the hackathon, and what existed before?

Before today we had a design document and a small SQLite store from an
earlier idea. Today we built the Customer Agent with its state machine and
guards, the chef dashboard with the board and live chat, the menu and rules
editor, the activity log, and the Twilio sandbox channel. Every reply in the
demo is a live model call.

## 8. Pricing and market size?

A per-chef subscription of Rs 1,500 to 3,000 a month, priced against the
two to three hours a day it saves and the margin it protects. The first
market is Karachi home-chef groups and Instagram food pages, which number
in the thousands of active sellers; the same product then fits bakers and
cloud kitchens. We will replace estimates with cited figures before any
investor conversation.

## 9. What breaks?

Three things, honestly. API quota: we have one Gemini key with limited
quota, so a burst of judges could hit a fallback reply. Language mix: Roman
Urdu with English and typos sometimes confuses item matching, so we keep a
confirm step. Ambiguous timing: "8 baje" could be morning or evening, and
the agent asks when kitchen hours do not settle it.

## 10. Why Roman Urdu? Can it do other languages?

Because that is how these customers write. Language and tone are rules in
the menu file, so a chef can switch to English, Urdu script, or another
language without a code change. The guards are language-independent since
they work on prices and states.

## 11. How does the chef set the rules?

In the Menu and rules screen: per item, the price, floor price, prep time,
daily capacity, add-ons and allergens; globally, negotiation style, max
discount, max rounds, delivery areas and fees, hours and buffer. All of it
is validated and saved to the store, and the agent reads it on every turn.

## 12. What happens when the chef is busy and does not tap?

The customer is told the chef will confirm shortly, and the card stays
highlighted in "Awaiting you" with an elapsed timer. Nothing is promised
until the chef acts. A reminder to the chef is an obvious next step.

## 13. How do you handle scams and abusive messages?

Patterns such as OTP requests, "account blocked", links and advance-payment
demands move the conversation to a blocked state. The agent sends no reply
and raises a flag for the chef with the evidence. The chef decides what to
do; the agent never argues with a scammer.

## 14. What if two customers want the last portions at the same time?

Capacity is checked in code against confirmed and pending orders each turn.
The second customer is offered a smaller quantity or a later slot. Only a
chef confirmation reserves the portions, so the chef sees both cards and
decides.

## 15. Why Gemini, and what if the API is down?

Gemini Flash Lite is fast and cheap enough for a reply within a few seconds
on a hackathon key. If the call fails three times, the agent uses a
rule-based fallback that still respects every guard, and the reply is
labelled as a fallback in the activity log so nothing is hidden.
