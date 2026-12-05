# 12 · Chef dashboard (`app.py`, `ui/`)

Read `10-homechef-shared-contract.md` first. You build what the judges look
at. Start at minute 0 against the frozen interface with a stub agent; swap
in the real one when brief 11 merges.

## Prompt to paste into your chat

```
You are building the chef dashboard for "Dukaan Team for Home Chefs" in the
repo at <path>. Read docs/briefs/10-homechef-shared-contract.md and
docs/superpowers/specs/2026-12-05-homechef-design.md section 4 and 9.
Streamlit 1.68 is installed; theme is in .streamlit/config.toml
(primary #F0A634, background #EEF3F1). The existing app.py is the old
3-agent demo: replace it entirely.

Until customer_agent.py exists on main, create ui/stub_agent.py exposing
the same handle_inbound / chef_decide signatures returning canned replies
and advancing states (new -> negotiating -> collecting_details ->
awaiting_chef on the 3rd message). Import with:
    try: import customer_agent as agent
    except ImportError: from ui import stub_agent as agent
Use store.Store from store.py and the helper names in the contract. If the
new helpers are not merged yet, write a thin ui/fake_store.py with the same
names over an in-memory dict so you can run; delete it at integration.

Layout (st.set_page_config wide, title "Amna's Kitchen · Dukaan Team"):

Sidebar: shop name, today's counters from store.today_counts(), LLM status
(agents.llm_available() -> green/grey dot), Twilio status (env vars
present -> dot), buttons "Reset demo" (store.reset_demo()) and "Seed demo
conversations". Keep it short.

Tabs:
1. Orders — four columns Negotiating | Awaiting you | Confirmed |
   Rejected/Lost, header with count badges. Negotiating = conversations in
   states browsing..collecting_details; Awaiting = orders awaiting_chef;
   Confirmed = orders confirmed (show ETA + ready_at); Rejected = rejected +
   blocked conversations. Card (ui/board.py render_card): customer name +
   phone, items x qty, agreed total vs floor total as a chip
   ("+Rs 100 over floor" green, "at floor" amber), delivery/pickup + time,
   last message truncated, elapsed minutes. Clicking "Open" sets
   st.session_state.selected and renders a drawer (right column or
   st.dialog): full transcript as bubbles, cart table, and for awaiting
   orders three actions: Confirm (number_input ETA minutes default 45) ->
   agent.chef_decide(..., "confirm", eta); Counter (text note, new price
   or time) -> "counter"; Reject (note) -> "reject". Show the resulting
   customer message in a success box. st.rerun after each action.

2. Live chat — WhatsApp-style simulator (ui/chat.py). Left: pick an
   existing customer or "New customer" (phone + name). Centre: bubbles
   (customer right, agent left) from store.messages(conv_id, limit=50);
   under each agent bubble a small grey line: state chip + reason + source.
   Bottom: text_input + Send -> agent.handle_inbound(store, phone, name,
   text, channel="sim"); show a spinner "agent is typing"; st.rerun. Add
   quick-reply buttons with the 3 demo lines from spec section 9 so a judge
   can click instead of type.

3. Menu & rules — T0: dataframe of menu items (name, price, floor,
   prep, capacity, sold today, available) and a table of rules. T1: editor
   with st.data_editor and validation (floor <= price, prep > 0,
   capacity >= 0, areas JSON parses) saving via store.upsert_menu_item /
   store.set_rule, with inline error messages.

4. Activity — three agent cards in a row (Customer Agent, Guard, Chef)
   that highlight if they acted in the last turn (ui/styles.py CSS); below,
   store.audit_rows(100) as a compact table with time, agent, action,
   reason. Top line: "Today: N chats · M orders · chef touched K buttons ·
   auto replies R".

Styling (ui/styles.py, injected via st.markdown unsafe_allow_html): card
with white background, 12px radius, subtle shadow; Awaiting column with a
soft amber border; chat bubbles #DCF8C6 (customer) and white (agent) on a
#ECE5DD panel; chips as rounded pills. Empty states with one friendly line
each. When handle_inbound returns source starting with "fallback", show
st.toast("LLM fallback: <reason>").

Keep all state in st.session_state; never call the agent twice for one
click. Commit after each tab on branch agent/<name>. Do not edit store.py
or customer_agent.py; if you need a helper, ask the Customer Agent owner.
```

## Acceptance (T0)

- App runs with the stub and with the real agent, no traceback.
- Demo script from spec §9 can be driven with the quick-reply buttons; the
  Awaiting card appears; Confirm shows the customer message; Confirmed
  column updates.

## T1

- Styled board and chat, editor with validation, agent cards, cart editor
  in drawer, fallback toast.
