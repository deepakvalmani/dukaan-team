# Dukaan Team for Home Chefs: 3-minute pitch script

Spoken script with timestamps. One speaker, one laptop, one phone. The judge
drives the conversation; nobody on the team types a customer message.

## 0:00 The problem: one chef, two jobs

A home chef does two full jobs at once. The first is cooking. The second is
the phone: menu questions, ingredient questions, "kab tak milega", haggling,
address collection, confirmations. All of it arrives on WhatsApp while the
stove is on.

Every message needs a live reply or the customer goes elsewhere. Half the
chats never become orders and still cost time. Orders get noted wrong:
wrong portion, wrong address, wrong time. Capacity gets promised twice.

## 0:30 Who this is for

Home chefs and home-based food sellers taking 5 to 50 orders a day over
WhatsApp and Instagram. One person, one phone, no staff. They write in Roman
Urdu mixed with English. They are good at cooking and tired of typing.

Later, the same product fits small cloud kitchens and bakers. Today we are
building for the one-person kitchen.

## 0:50 Live demo

This is Amna's Kitchen. [Open the dashboard.] The board already shows one
confirmed order cooking and one conversation still negotiating. The chef has
not typed a word to any customer today.

Judge, please message the kitchen from your phone, or type into the
simulator. Try asking the price of biryani and bargaining.

[Judge types: "biryani kitne ki hai? 2 plate chahiye, 900 mein do do"]

Watch the reply. The agent quotes the menu price. The customer asked for
900 for two, which is below the chef's floor. The agent does not accept. It
counters at the floor price and adds a free raita as a sweetener, and it
tells the customer the prep time. Under the bubble you can see the state,
"negotiating", and the reason the agent gave for its move.

[Judge types: "theek hai, Gulshan block 6, 8 baje"]

Now the agent checks three things in code, not in the model: is Gulshan a
delivery area, is there kitchen capacity, and is 8 pm reachable given prep
time plus buffer. All yes. It asks for a name, builds the cart, and says
"chef se confirm karwa deti hoon". The state is now "ready for chef".

[Switch to the board.] The card lands in "Awaiting you" with the items, the
agreed total next to the floor total, the delivery slot and the last
message. The chef taps Confirm and picks an ETA of 45 minutes.

[Judge's phone buzzes.] "Confirmed, 8:00 pe pohanch jayegi." One tap from
the chef. Everything else was the agent.

[Open Activity.] Here is the handoff chain: Customer Agent, Guard, Chef,
with a reason on every line. Today: 6 chats, 4 orders, the chef touched 4
buttons.

## 2:15 Why this is agentic, and why the human stays in

This is one agent running a defined flow: browsing, asking, building a cart,
negotiating, collecting details, handing off. Every turn is a live model
call, but the model only proposes. Code validates every state change and
every price before anything is saved or sent. If the model ever proposes a
price below the floor, the guard rewrites it before the customer sees it.

The chef keeps the final call because the chef knows the kitchen: what is
running out, what is already on the stove, what is realistic. The agent
never confirms an order on its own.

And every reply explains itself. The reason is stored with the message, so
the chef can trust it or correct the rule.

## 2:40 What is next

Three things after today. First, the WhatsApp Business API through a
provider, replacing the sandbox. Second, Instagram DMs, which is where many
of these chefs get discovered. Third, payments and multi-chef accounts, so
a cloud kitchen with three cooks can run the same board.

## 2:55 Close

Dukaan Team lets a home chef cook while the agent talks. The agent
negotiates inside the chef's rules, the chef taps once, and the customer
gets a straight answer. Thank you.
