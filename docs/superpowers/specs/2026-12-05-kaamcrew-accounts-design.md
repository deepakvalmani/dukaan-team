# KaamCrew: real accounts, setup, profile and the restyled dashboard

Date: 2026-12-05. Status: approved by the owner (approach A, Google sign-in, MongoDB,
English and Roman Urdu both supported).

## 1. Intent and why

KaamCrew is an AI customer agent for home chefs: it answers WhatsApp-style customer
chats (menu, prices, haggling inside the chef's rules, delivery details) and hands the
chef a complete order to confirm with one tap. It was built as a hackathon demo for one
hard-coded shop, "Amna's Kitchen".

The owner now wants it to be a real product: real home chefs sign up, set up their own
shop, and use it daily. The look must match the KaamCrew landing page (light background,
white rounded cards, WhatsApp green primary buttons, amber accents, Plus Jakarta Sans).

Real WhatsApp is **not** connected in this phase. The agent runs on the built-in chat
and on a public per-shop web chat link. A "Connect WhatsApp" page presents the three
real routes as coming soon.

## 2. Goals, non-goals, anti-goals

Goals
- A chef can sign up with Google, finish a short setup, and have a working shop in
  under ten minutes.
- Every screen shares the landing-page design system.
- Each chef sees only their own shop. Data persists across deploys (MongoDB Atlas).
- Customers can actually chat with a chef's agent today via a public link.
- The demo shop (Amna's Kitchen) stays one click away for judges, without Google.

Non-goals (this phase)
- Real WhatsApp delivery (Cloud API coexistence, phone auto-responder, QR bridge).
  Only the page describing them, and a webhook endpoint stub.
- Payments, multi-shop per account, staff accounts, customer accounts.
- Mobile apps.

Anti-goals (would make it a failure even if it works)
- Any chef seeing another chef's orders, chats or menu.
- The agent selling below a chef's floor price or outside their rules because
  per-shop rules were not loaded.
- Losing a chef's setup when Vercel recycles a function.
- A sign-up flow that needs a developer to finish.

## 3. Constraints

- Hosting: Vercel Python functions (FastAPI). No long-running process, read-only disk,
  10 to 60 second request limit. Gemini calls take 2 to 6 seconds.
- Database: MongoDB Atlas free tier (M0). Connection string in the `MONGODB_URI`
  environment variable. Use `pymongo` (sync) in the FastAPI app.
- Auth: Google sign-in only (OAuth 2.0 authorization code flow, `openid email profile`).
  Plus a "Try the demo" button that signs the visitor into the demo shop.
- LLM: Gemini via existing `agents.llm_json`. One `GEMINI_API_KEY` for the platform.
- Secrets never in the repo. Gemini key, Google client secret, session secret and
  Mongo URI live in Vercel environment variables and a local `.env`.
- Keep `customer_agent.py` guard and state logic unchanged in behaviour; the only
  agent changes are the language string table (8b.7) and the empty-areas wording
  (8b.1). The existing tests must keep passing.
- Repo: `deepakvalmani/dukaan-team`, folder `vercel-app/` is the deployable app.

## 4. Approaches considered

A. **Grow the current FastAPI app** (chosen). Keep the Python agent and guards, replace
   the SQLite store with a MongoDB store that scopes everything by `shop_id`, add
   Google sign-in, wizard, settings, public chat link, and restyled server-rendered
   pages with one stylesheet. One codebase, one deployment.
B. Next.js front end + FastAPI API. Cleaner front-end tooling, but two deployments,
   cross-origin auth, and every screen built twice. Roughly double the effort.
C. Full TypeScript rewrite. Discards the tested agent for no product gain.

Chosen: A, because the agent is the hard part and A ships real sign-up fastest.

## 5. What gets built

### 5.1 Data model (MongoDB, database `kaamcrew`)

Every document except `users` and `sessions` carries `shop_id` (ObjectId as string).
All store methods take a `shop_id` and filter by it; there is no "all shops" query
outside the admin seed script.

- `users`: `_id`, `google_sub`, `email`, `name`, `picture`, `created_at`, `shop_id`.
- `shops`: `_id`, `owner_user_id`, `slug` (unique, url-safe, from shop name),
  `name`, `city`, `whatsapp_number`, `logo_url` (optional), `rules` (the current rules
  dict: negotiation.*, kitchen.*, delivery.*, chat.*), `setup_done` (bool),
  `created_at`.
- `menu_items`: `_id`, `shop_id`, `item_id` (slug within shop), name, description,
  price, floor_price, prep_minutes, daily_capacity, sold_today, available_today,
  ingredients, allergens, add_ons, portions, `sold_reset_day`.
- `customers`: `_id`, `shop_id`, `phone`, `name`, `orders_count`, `created_at`.
- `conversations`: `_id`, `shop_id`, `customer_id`, `phone`, `name`, `channel`
  (`web`, `sim`, `whatsapp`), `state`, `cart`, `delivery`, `requested_time`,
  `agreed_total`, `floor_total`, `rounds`, `last_offer`, `agent_paused`, `chef_note`,
  `created_at`, `updated_at`.
- `messages`: `_id`, `shop_id`, `conversation_id`, `ts`, `direction`, `text`,
  `state_after`, `reason`, `source`.
- `chef_orders`: `_id`, `shop_id`, `conversation_id`, `customer_id`, `items`, `total`,
  `floor_total`, `status`, `eta_minutes`, `ready_at`, `created_at`, `decided_at`,
  `decision_note`.
- `audit`: `_id`, `shop_id`, `ts`, `agent`, `action`, `target_type`, `target_id`,
  `reason`.
- `conv_flags`: as today, plus `shop_id`.
- `sessions`: `_id` (random token), `user_id`, `created_at`, `expires_at`.

Indexes: `users.google_sub` unique; `shops.slug` unique; `menu_items (shop_id,item_id)`
unique; `conversations (shop_id, phone)`; `messages (conversation_id, ts)`;
`chef_orders (shop_id, status)`; `sessions` TTL on `expires_at`.

`sold_today` resets lazily: when a shop is loaded and `sold_reset_day` is not today,
set `sold_today = 0` for its items.

### 5.2 Store API

`MongoStore(uri, db="kaamcrew")` exposes the same method names the agent uses today
(`menu_items`, `menu_item`, `adjust_sold`, `rule`, `set_rule`, `all_rules`,
`get_or_create_conversation`, `conversation`, `conversations`, `update_conversation`,
`set_customer_name`, `add_message`, `messages`, `create_order`, `orders`, `order`,
`update_order`, `set_paused`, `mark_delivered`, `day_report`, `today_counts`,
`audit`, `audit_rows`, `add_flag`, `flags`, `customer_history`, `set_available`,
`upsert_menu_item`, `load_menu`), but every instance is bound to one shop:
`store = MongoStore(...).for_shop(shop_id)`. `customer_agent.py` is untouched; it
receives a shop-bound store. Ids are strings everywhere above the store.

The old `Store` (SQLite) stays for the legacy Streamlit app and for tests that run
without Mongo. New tests for the Mongo store run against `mongomock` so CI needs no
database.

### 5.3 Auth and sessions

- `GET /login`: page with "Continue with Google" and "Try the demo".
- `GET /auth/google` redirects to Google; `GET /auth/google/callback` exchanges the
  code, upserts `users` by `google_sub`, creates a session, sets an `HttpOnly`,
  `Secure`, `SameSite=Lax` cookie `kc_session` (30 days). New users with no shop go to
  `/setup`; others to `/app`.
- `POST /auth/demo` signs in as the demo owner of the seeded shop `amnas-kitchen`
  (a user with `google_sub = "demo"`); the demo shop is reset to the seed when the
  demo session starts.
- `POST /logout` deletes the session.
- Every `/app/*`, `/setup/*`, `/settings/*` and `/api/*` route (except the public chat
  ones) requires a session; it resolves `user` and `shop` and binds the store.
  The public chat uses the shop slug, not a session.
- State parameter and nonce on the OAuth flow; the session secret signs nothing
  (sessions are server-side), so `SESSION_SECRET` is only used for CSRF tokens on
  POST forms.

### 5.4 Setup wizard (`/setup`, five steps, each skippable, progress bar)

1. Shop: name, city, WhatsApp number, signature line, greeting. Slug previewed live.
2. Menu: table to add items (name, price, floor, prep minutes, daily capacity,
   description). Button "Load sample menu" fills the demo menu. At least one item
   before finishing unless skipped.
3. Delivery: areas with fees (add row), pickup allowed, kitchen hours.
4. Selling style: haggling style (firm / flexible / bundle first), max discount %,
   max rounds, free add-on as sweetener, tone, language.
5. Done: shows the public chat link, a "Test your assistant" button that opens Live
   chat, and the Connect WhatsApp page link. Sets `setup_done`.

Validation rules are the ones in `ui/menu_editor.py` today (floor <= price, prep > 0,
hours HH:MM-HH:MM, areas non-empty fee >= 0).

### 5.5 The app (signed in)

Layout: left navigation (logo, Orders, Live chat, Menu & rules, Customers, Activity,
Connect WhatsApp, Settings; user avatar and Sign out at the bottom), top bar with shop
name, status pills ("Assistant online", "WhatsApp: not connected", "N awaiting you"),
KPI strip. On screens under 900px the nav collapses to a bottom tab bar.

Screens, all in the landing-page style:
- Orders: the four-column board and drawer as in the current `vercel-app/ui.html`.
- Live chat: the simulator as today.
- Menu & rules: menu editor table, item details (add-ons, ingredients, allergens,
  portions), shop profile & greeting, rules form, menu cards, plain-language summary.
- Customers (new): list of customers with orders count, last order, total spent, and
  a link to their chat.
- Activity: flow, day report, humanised log.
- Connect WhatsApp (new): status card "Not connected"; three route cards (Official
  Meta coexistence, Phone auto-responder, QR link) each with a two-line explanation
  and a "Coming soon" badge; the shop's webhook URL shown for the auto-responder route
  (the endpoint exists and returns the agent reply so a chef can try it).
- Settings (new): profile (name, photo from Google, email read-only), shop details,
  change slug, danger zone (reset demo data for this shop, delete shop).

### 5.6 Public chat link (`/c/{slug}`)

A WhatsApp-styled page with the shop name and a chat window. The visitor enters a
name and phone once (stored in `localStorage`), then chats with the agent. Messages go
to `POST /api/public/{slug}/chat`. Rate limit: 20 messages per phone per 10 minutes.
This conversation appears on the chef's board with channel `web`.

### 5.7 Legacy

The Streamlit app at the repo root stays as-is for local demos and keeps using SQLite.
The landing page moves into the FastAPI app at `/` (already done) with "Sign in" and
"Try the demo" buttons replacing the current single button.

## 6. Design system

One stylesheet `static/kc.css`, variables from the landing page:
`--ink #132B2D, --teal #1C4042, --amber #F0A634, --green #25D366, --bg #EEF3F1,
--muted #6b7c7d`. Cards 16 to 20px radius, 1px `rgba(19,43,45,.06)` border, soft
shadow. Primary button green, secondary white with border, danger light red.
Inputs 10px radius. Chips as today. Fonts: Plus Jakarta Sans.

Templates: Jinja2 with a base layout (`base.html`), partials for nav, top bar, KPI
strip, chat bubbles, order card. Pages that need live updates (Orders, Live chat)
poll `/api/state` every 5 seconds as the current page does.

## 7. Seeding and the demo shop

`scripts/seed_demo.py` (and `POST /api/admin/seed` guarded by `ADMIN_TOKEN`) creates
or resets the demo shop `amnas-kitchen` from `demo/menu.json` and the seed
conversations. Pressing "Try the demo" resets it so judges always see a clean board.

## 8. Testing

- Existing `tests/` keep running on SQLite.
- New `vercel-app/tests/`: Mongo store against `mongomock` (scoping: two shops never
  see each other's data), auth helpers (session create/resolve/expiry), wizard
  validation, public chat rate limit, slug generation, lazy `sold_today` reset.
- One end-to-end script that signs in as demo, runs the three demo lines and confirms
  an order through the HTTP API.

## 8b. Decisions from the builder check (my calls unless marked)

1. **Defaults for a new shop.** `DEFAULT_RULES` is no longer Amna's. A new shop's
   `rules` are generated from wizard step 1: signature `- {shop name}`, greeting
   `Assalam o alaikum! {shop name} mein khush aamdeed.`, empty `delivery.areas`,
   `pickup_allowed = true`, hours 11:00-22:00, bundle-first, 10 %, 3 rounds, Roman
   Urdu templates with the shop name. With no delivery areas the agent offers pickup
   only; `apply_guards` gets a one-line change so an empty area list says "sirf pickup
   hai" instead of listing nothing. Amna's values move to `demo/menu.json`.
2. **Timezone.** `shops.timezone` (IANA name, default `Asia/Karachi`, chosen in step 1).
   The request handler sets `customer_agent.now_fn` to a shop-local clock before
   calling the agent; `sold_reset_day` is computed in shop-local time.
3. **Demo.** "Try the demo" creates a fresh throwaway copy of the demo shop
   (`amnas-kitchen-<4 chars>`, `demo = true`, deleted by a TTL index after 24 h) and
   restores it from a precomputed snapshot (`demo/snapshot.json`: menu, two
   conversations with messages, one awaiting order, one confirmed) with no LLM calls,
   so it finishes in under a second and judges never share a board.
4. **Auto-responder webhook.** `shops.webhook_secret` (random, shown on the Connect
   WhatsApp page, regenerable). `POST /hook/{slug}/{secret}` accepts either our JSON
   `{phone, name, text}` or AutoResponder for WA's shape
   `{"query": {"sender", "message"}}` and returns `{"replies": [{"message": reply}]}`
   plus `reply`. Wrong secret: 404. The Twilio `webhook.py` stays untouched for later.
5. **Demo sessions** cannot delete the shop, change the slug, or edit the profile;
   those controls are hidden and the endpoints refuse. For real shops the danger zone
   has "Clear chats and orders" (keeps menu and rules) and "Delete shop".
6. **Tests.** `MongoStore` lives in `vercel-app/mongo_store.py`; `vercel-app/` keeps
   its copies of the root modules (Vercel bundles only that folder) with a
   `scripts/sync_vercel_app.py` that re-copies them. `vercel-app/tests/` runs the new
   Mongo tests on `mongomock` and re-runs the root `test_guards.py` and `test_flow.py`
   with the `store` fixture swapped to a shop-bound `MongoStore`. Root `tests/` stays
   on SQLite.
7. **Language (owner's decision: English too).** `chat.language` is one of
   `roman_urdu`, `english`, `mixed`. Every fixed string the agent emits
   (`HOLD_MESSAGE`, `HANDOFF_MESSAGE`, guard notes in `apply_guards`, the heuristic
   fallback replies, `chef_decide` confirm/counter/reject messages, the default
   greeting and templates) moves into `customer_agent/strings.py` as a table keyed by
   language, with `mixed` using the Roman Urdu set. The agent picks the set from the
   shop's `chat.language`. The prompt already instructs Gemini to follow the chosen
   language. Tests cover both sets for the guard notes and chef messages.

## 9. Left to the builder

- Exact Jinja template split and CSS class names.
- How polling is implemented (fetch loop vs a tiny helper).
- Slug collision suffixes, image handling for the shop logo (if any; Google picture
  URL is enough for the profile).
- Order of implementation, as long as each step leaves the app deployable.

## 10. Environment variables

`MONGODB_URI`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GOOGLE_CLIENT_ID`,
`GOOGLE_CLIENT_SECRET`, `SESSION_SECRET`, `ADMIN_TOKEN`, `BASE_URL`
(for the OAuth redirect, e.g. `https://kaamcrew.vercel.app`).
