# Dukaan Team for Home Chefs: slides

Seven slides. Title plus at most four bullets each.

---

## 1. Problem: one chef, two jobs

- A home chef cooks, and also answers every customer message by hand.
- Menu, price, ingredients, timing, haggling, address: all on WhatsApp.
- Half the chats never become orders and still cost time.
- Orders get noted wrong and capacity gets promised twice.

---

## 2. Who

- Home chefs and home-based food sellers, 5 to 50 orders a day.
- One person, one phone, no staff.
- WhatsApp and Instagram, Roman Urdu mixed with English.
- Later: small cloud kitchens and bakers.

---

## 3. How it works

- One Customer Agent runs a defined flow: new, browsing, asking, building cart, negotiating, collecting details, ready for chef.
- Each message is one agent turn: the model sees the state, menu, rules and last messages, and proposes the next step.
- Code validates every state change and every price before anything is saved or sent.
- A complete order lands on the chef's board; the chef confirms, counters or rejects with one tap.

---

## 4. Live demo

- The judge messages the kitchen from their own phone or the simulator.
- Asks for biryani, bargains below the floor; the agent counters inside the rules.
- Gives area and time; the agent checks capacity and timing, then hands off.
- The chef taps Confirm with an ETA; the customer is told. Activity shows the reasons.

---

## 5. Guardrails, enforced in code

- Floor price per item: never agreed below it; max discount percent.
- Daily capacity and parallel orders: never promised twice.
- Kitchen hours, prep time and buffer: never an impossible time.
- Delivery areas or pickup; max negotiation rounds; scam patterns block the chat.

---

## 6. Why now, and the business

- Home food selling on WhatsApp and Instagram is already large and growing; the tooling is a notebook.
- Per-chef monthly subscription, Rs 1,500 to 3,000; no commission on orders.
- Saves 2 to 3 hours a day of typing; margin protected by the floor price.
- The chef keeps the customer relationship and the data.

---

## 7. Next steps

- WhatsApp Business API through a provider, replacing the Twilio sandbox.
- Instagram Messaging API for DMs.
- Payments: JazzCash, Easypaisa, bank transfer confirmation.
- Multi-chef accounts for small cloud kitchens.
