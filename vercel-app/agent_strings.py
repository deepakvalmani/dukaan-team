"""Fixed customer-facing strings of the agent, per shop language.

`S(rules)` returns the set for rules["chat.language"]: "english" gets the English set,
"roman_urdu" and "mixed" (and anything unknown) get the Roman Urdu set.
Placeholders are filled with str.format by customer_agent.py.
"""
from __future__ import annotations

LANGS = ("roman_urdu", "english", "mixed")

STRINGS: dict[str, dict[str, str]] = {
    "roman_urdu": {
        "hold": "Chef order dekh rahi hain, 2 min mein confirm karti hoon.",
        "handoff": "Perfect! Chef se confirm karwa deti hoon, 2 minute dein.",
        "empty_prompt": "Ji? Kya order karna chahenge?",
        "fallback_prompt": "Ji, batayein?",
        "unavailable": "{item} aaj available nahi hai.",
        "floor": "{item} Rs {floor} se kam nahi ho sakti{sweet}.",
        "sweet": ", lekin {addon} free kar deti hoon",
        "full_today": "{item} aaj ke liye full ho gayi, kal ke liye note kar sakti hoon.",
        "capacity": "Aaj sirf {remaining} {item} ban sakti hain, {remaining} kar deti hoon.",
        "area_pickup": "{bad} mein delivery nahi hoti, pickup ho sakta hai. Areas: {areas}.",
        "area_none": "{bad} mein delivery nahi hoti. Areas: {areas}.",
        "pickup_only": "Sirf pickup hai, delivery nahi hoti.",
        "time_too_soon": "{req} mushkil hai, {earliest} tak ready ho sakta hai.",
        "earliest": "Earliest {t}.",
        "ask_chef_offer": "Chef se pooch leti hoon aapki offer ke baare mein.",
        "ask_items": "Kya order karna chahenge?",
        "ask_delivery": "Delivery kis area mein chahiye ya pickup?",
        "ask_time": "Kitne baje chahiye?",
        "ask_name": "Aapka naam?",
        "price_check": "{q} x {item} ki price dekh leti hoon.",
        "noted": "Theek hai, note kar liya.",
        "noted_qty": "{q} x {item} note kar liya (Rs {price} each). Delivery kahan chahiye aur kitne baje?",
        "thanks": "Shukriya {name}!",
        "great": "Great!",
        "welcome_back": "Welcome back{name}! 😊 Pichli baar {usual} liya tha, wohi dobara? Aaj ka menu: {menu}.",
        "menu_opener": "{opener} Aaj ka menu: {menu}.",
        "default_opener": "Ji!",
        "default_greeting": "Assalam o alaikum!",
        "item_price": "{item} Rs {price} hai, {prep} min mein ready. Kitne chahiye?",
        "item_ingredients": "{item}: {ingredients}.",
        "confirm": "Order confirmed ✅ {items}, total Rs {total}. {eta} min mein ready, {time} tak pohanch jayega. {note}",
        "counter": "Chef ne dekha: {note}. Theek hai?",
        "counter_default_note": "thori si tabdeeli hai",
        "reject": "Maazrat, aaj yeh order nahi le sakte. {note} Agli baar zaroor!",
    },
    "english": {
        "hold": "The chef is looking at your order, I will confirm in 2 minutes.",
        "handoff": "Perfect! Let me get the chef to confirm, give me 2 minutes.",
        "empty_prompt": "Hi! What would you like to order?",
        "fallback_prompt": "Yes, go ahead?",
        "unavailable": "{item} is not available today.",
        "floor": "{item} cannot go below Rs {floor}{sweet}.",
        "sweet": ", but I can add {addon} for free",
        "full_today": "{item} is sold out for today, I can note it for tomorrow.",
        "capacity": "Only {remaining} {item} left today, I will make it {remaining}.",
        "area_pickup": "We do not deliver to {bad}, but pickup works. Areas: {areas}.",
        "area_none": "We do not deliver to {bad}. Areas: {areas}.",
        "pickup_only": "We only do pickup, no delivery.",
        "time_too_soon": "{req} is too soon, it can be ready by {earliest}.",
        "earliest": "Earliest {t}.",
        "ask_chef_offer": "Let me check your offer with the chef.",
        "ask_items": "What would you like to order?",
        "ask_delivery": "Which area for delivery, or pickup?",
        "ask_time": "What time do you need it?",
        "ask_name": "Your name, please?",
        "price_check": "Let me check the price for {q} x {item}.",
        "noted": "Noted, thank you.",
        "noted_qty": "{q} x {item} noted (Rs {price} each). Where should we deliver, and at what time?",
        "thanks": "Thank you {name}!",
        "great": "Great!",
        "welcome_back": "Welcome back{name}! 😊 Last time you had {usual}, same again? Today's menu: {menu}.",
        "menu_opener": "{opener} Today's menu: {menu}.",
        "default_opener": "Sure!",
        "default_greeting": "Hello!",
        "item_price": "{item} is Rs {price}, ready in {prep} min. How many would you like?",
        "item_ingredients": "{item}: {ingredients}.",
        "confirm": "Order confirmed ✅ {items}, total Rs {total}. Ready in {eta} min, with you by {time}. {note}",
        "counter": "The chef says: {note}. Is that okay?",
        "counter_default_note": "a small change is needed",
        "reject": "Sorry, we cannot take this order today. {note} Next time for sure!",
    },
}


def S(rules: dict) -> dict[str, str]:
    lang = str((rules or {}).get("chat.language") or "roman_urdu")
    return STRINGS["english"] if lang == "english" else STRINGS["roman_urdu"]
