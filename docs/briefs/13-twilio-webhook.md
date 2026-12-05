# 13 · Twilio WhatsApp sandbox (`webhook.py`, `outbound.py`)

Read `10-homechef-shared-contract.md` first. This is checkpoint T2 code but
the account setup can start at minute 0.

## Non-code setup (do first, 10 min)

1. Create a free Twilio account (needs a phone number for verification).
2. Console → Messaging → Try it out → **Send a WhatsApp message**. Note the
   sandbox number (+1 415 523 8886) and the join code (`join <two-words>`).
3. From your own phone, WhatsApp the sandbox number with the join code.
   Ask one teammate to join too (the judge's phone joins during the demo).
4. Console → Account Info: copy **Account SID** and **Auth Token**. Add to
   `.env` (never commit):
   ```
   TWILIO_ACCOUNT_SID=AC...
   TWILIO_AUTH_TOKEN=...
   TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
   ```
5. Install ngrok (`winget install ngrok.ngrok` or download) and sign in
   (`ngrok config add-authtoken <token>`).
6. `pip install fastapi uvicorn twilio python-multipart` and add them to
   `requirements.txt`.

## Prompt to paste into your chat

```
You are adding a Twilio WhatsApp sandbox channel to "Dukaan Team for Home
Chefs" in the repo at <path>. Read docs/briefs/10-homechef-shared-contract.md
and docs/superpowers/specs/2026-12-05-homechef-design.md section 5.

Build:

1. outbound.py
   def configured() -> bool   # all three TWILIO_* env vars present
   def send(phone: str, text: str) -> dict
   Uses twilio.rest.Client; from_=TWILIO_WHATSAPP_FROM, to="whatsapp:"+phone
   (add the prefix only if missing). If not configured, log one line and
   return {"sent": False, "reason": "twilio not configured"}. Never raise
   into the caller; return {"sent": False, "reason": str(exc)} on error.
   Load .env via agents._load_dotenv() at import.

2. webhook.py (FastAPI)
   GET /health -> {"ok": true, "llm": agents.llm_available(), "twilio": outbound.configured()}
   POST /twilio  (form fields From, Body, ProfileName) ->
     phone = From without "whatsapp:" prefix
     result = customer_agent.handle_inbound(store, phone, ProfileName, Body, channel="whatsapp")
     return Response(content=f"<Response><Message>{escape(result['reply'])}</Message></Response>",
                     media_type="application/xml")
   Store is one Store("dukaan.sqlite") shared with the Streamlit app (same
   file, same folder). Log each inbound with phone (last 4 digits only),
   state and source. Catch all exceptions and reply with a TwiML message
   "Thora issue aa gaya, 1 min mein reply karti hoon" so the customer never
   sees an error.
   Optional: validate the Twilio signature with
   twilio.request_validator.RequestValidator when TWILIO_AUTH_TOKEN is set
   and the header X-Twilio-Signature is present; skip validation otherwise.

3. scripts/send_test.py: sends "Hello from Dukaan Team" to a phone given
   on argv via outbound.send, prints the result.

4. README section "WhatsApp sandbox": the 6 setup steps above plus
   run commands:
     uvicorn webhook:app --port 8000 --reload
     ngrok http 8000
   and "paste https://<ngrok>/twilio into Sandbox settings -> When a
   message comes in (POST)".

Test with tests/test_webhook.py using fastapi.testclient and
customer_agent.handle_inbound monkeypatched to return a canned dict;
assert 200, application/xml, and that the reply text is in the body with
XML escaping of "&". Commit on branch agent/<name>. Do not edit app.py,
store.py or customer_agent.py.
```

## Demo-day runbook

1. Terminal 1: `streamlit run app.py`
2. Terminal 2: `uvicorn webhook:app --port 8000`
3. Terminal 3: `ngrok http 8000` → copy the https URL
4. Twilio sandbox settings → "When a message comes in" → `https://<ngrok>/twilio`, POST → Save
5. Send "hi" from your phone; watch Live chat tab update after a refresh.
6. Keep all three terminals and the ngrok tab open all day. If ngrok
   restarts, repeat step 4.

Fallback if Twilio misbehaves on stage: the Live chat tab uses the exact
same `handle_inbound` call. Say so to the judges.
