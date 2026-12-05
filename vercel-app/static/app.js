/* KaamCrew app pages: orders board + drawer, live chat, menu & rules, customers, activity.
   One script; each page sets KC.page and only the widgets present on the page are rendered. */
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const UI = KC.ui || {}, STATE = UI.states || {}, CHIPC = UI.chips || {}, AGENT = UI.agents || {}, ACTIONS = UI.actions || {};
const DEMO = UI.demo_lines || [], NEG = UI.negotiating || ["browsing", "asking", "building_cart", "negotiating", "collecting_details", "new"];
const AVC = ["#1f4f8a", "#2b8a3e", "#8a5a00", "#5b3fa0", "#9b2a1f", "#1C4042"];
let S = null, sel = null, lastMsg = null, busy = false, subtab = "confirm", lastTurn = new Set();
const get = p => api(p, undefined, "GET");

const av = (n, size = 36) => { const c = AVC[(n || "?").charCodeAt(0) % AVC.length]; return `<div class="dk-av" style="background:${c};width:${size}px;height:${size}px">${esc((n || "?")[0].toUpperCase())}</div>`; };
const chip = (t, c = "grey") => `<span class="dk-chip ${c}">${esc(t)}</span>`;
const stateChip = s => chip(STATE[s] || s, CHIPC[s] || "grey");
const pretty = s => STATE[s] || String(s || "").replace(/_/g, " ");
const ago = ts => { if (!ts) return "—"; const m = Math.max(0, Math.floor((Date.now() - new Date(String(ts).replace(" ", "T"))) / 60000)); return m < 1 ? "just now" : m < 60 ? m + " min ago" : m < 1440 ? Math.floor(m / 60) + " h ago" : Math.floor(m / 1440) + " d ago"; };
const hhmm = v => { if (!v) return ""; const r = String(v).replace("T", " "); return r.length >= 16 && r[4] === "-" ? r.slice(11, 16) : r; };
const fmtTime = v => { if (!v) return ""; const m = String(v).match(/(\d{1,2}):(\d{2})/); if (!m) return v; let h = +m[1]; return `${h % 12 || 12}:${m[2]} ${h >= 12 ? "PM" : "AM"}`; };
const itemsLine = cart => cart && cart.length ? cart.map(c => `${c.name || c.item_id} × ${c.qty || 1}` + ((c.add_ons || []).length ? ` (+${c.add_ons.map(a => a.name).join(", ")})` : "")).join(" · ") : "no items yet";
const marginChip = (t, f) => t > f ? chip(`+Rs ${t - f} over floor`, "green") : t === f ? chip("at floor", "amber") : chip(`Rs ${f - t} under floor`, "red");
function cartTotals(cart, fee) { let t = fee, f = fee; for (const c of cart) { const q = +c.qty || 1, u = +c.unit_price || 0, ad = (c.add_ons || []).reduce((a, x) => a + (+x.price || 0), 0); t += q * u + ad; const it = S.menu.find(m => m.id === c.item_id); f += q * (it ? it.floor_price : u) + ad; } return [t, f]; }
const pill = (on, t, warn) => `<span class="kc-pill"><span class="d ${on ? "on" : warn ? "warn" : ""}"></span>${esc(t)}</span>`;
const kpis = rows => rows.map(([l, n, h, c]) => `<div class="kc-kpi" style="--c:${c}"><div class="n">${n}</div><div class="l">${esc(l)}</div><div class="h">${esc(h)}</div></div>`).join("");

async function refresh() {
  try { S = await get("/api/state"); } catch (e) { return; }
  const r = S.report || {}, waiting = r.awaiting || 0;
  const pills = document.querySelector(".kc-pills"); if (pills) pills.innerHTML = pill(S.llm, S.llm ? "Assistant online" : "Assistant: fallback replies", !S.llm) + pill(false, "WhatsApp: not connected", true) + pill(waiting > 0, waiting + " awaiting you", false);
  const k = document.querySelector(".kc-kpis"); if (k && KC.page !== "activity") k.innerHTML = kpis([["Awaiting you", waiting, "orders ready for a decision", "#F0A634"], ["Confirmed", r.confirmed || 0, `${r.delivered || 0} delivered`, "#25D366"], ["Revenue today", `Rs ${(r.revenue || 0).toLocaleString()}`, `Rs ${(r.above_floor || 0).toLocaleString()} above floor`, "#1C4042"], ["Chats", S.counts.conversations || 0, `${S.counts.auto_replies || 0} replies sent for you`, "#1f4f8a"]]);
  const cnt = document.querySelector(".kc-nav a.item[href='/app'] .cnt"); if (cnt) cnt.textContent = waiting;
  if ($("board")) { renderBoard(); renderDrawer(); }
  if ($("pick")) { renderPicker(); loadChat(); }
  if ($("menucards")) renderMenu();
  if ($("log")) renderActivity();
  if ($("custtable")) renderCustomers();
}

/* ---------- board ---------- */
function convOf(id) { return S.conversations.find(c => c.id === id) || {}; }
function renderBoard() {
  const ordersByConv = {}; S.orders.forEach(o => { (ordersByConv[o.conversation_id] = ordersByConv[o.conversation_id] || []).push(o); });
  const neg = S.conversations.filter(c => NEG.includes(c.state) && !(ordersByConv[c.id] || []).some(o => o.status === "awaiting_chef"));
  const awaiting = S.orders.filter(o => o.status === "awaiting_chef");
  const confirmed = S.orders.filter(o => ["confirmed", "delivered"].includes(o.status));
  const lost = S.orders.filter(o => o.status === "rejected").map(o => ({...o, kind: "order"})).concat(S.conversations.filter(c => ["rejected", "blocked"].includes(c.state) && !(ordersByConv[c.id] || []).length));
  const col = (title, color, items, render, empty, cls = "") => `<div><div class="dk-colhead ${cls}" style="--c:${color}"><span>${title}</span><span class="dk-badge">${items.length}</span></div>${items.length ? items.map(render).join("") : `<div class="dk-empty">${empty}</div>`}</div>`;
  $("board").innerHTML = `<div class="cols c4">` +
    col("Negotiating", "#1f4f8a", neg, convCard, "No live chats. Try Live chat or share your link.") +
    col("Awaiting you", "#F0A634", awaiting, o => orderCard(o, true), "Nothing waiting. Enjoy the chai.", "await") +
    col("Confirmed", "#2b8a3e", confirmed, o => orderCard(o), "No confirmed orders yet.") +
    col("Rejected / lost", "#9b2a1f", lost, x => x.kind === "order" ? orderCard(x) : convCard(x), "Nothing lost today.") + `</div>`;
  $("orders-cols").classList.toggle("board", !!sel);
}
function convCard(c) {
  const cart = c.cart || [], d = c.delivery || {}, [t, f] = cartTotals(cart, +d.fee || 0);
  const isSel = sel && sel.kind === "conv" && sel.id === c.id;
  return `<div class="dk-card ${isSel ? "sel" : ""}" onclick="select('conv','${c.id}')"><div class="head">${av(c.name)}<div><div class="name">${esc(c.name || c.phone)}</div><div class="phone">${esc(c.phone)}${c.channel === "web" ? " · web" : ""}</div></div><div class="price"><div class="v">Rs ${t}</div><div class="f">floor Rs ${f}</div></div></div>
    <div class="items">${esc(itemsLine(cart))}</div><div class="chips">${cart.length ? marginChip(t, f) : ""}${stateChip(c.state)}${c.agent_paused ? chip("you are replying", "amber") : ""}</div>
    <div class="meta"><span>${esc((d.mode || "").replace(/^\w/, s => s.toUpperCase()))}${d.area ? " · " + esc(d.area) : ""}${c.requested_time ? " · " + esc(fmtTime(c.requested_time)) : ""}</span><span>${ago(c.updated_at)}</span></div>
    <div class="last">${esc(c.last || "")}</div></div>`;
}
function orderCard(o, await_) {
  const c = convOf(o.conversation_id), d = c.delivery || {};
  const isSel = sel && sel.kind === "order" && sel.id === o.id;
  return `<div class="dk-card ${await_ ? "await" : ""} ${isSel ? "sel" : ""}" onclick="select('order','${o.id}')"><div class="head">${av(o.name)}<div><div class="name">${await_ ? '<span class="dk-pulse"></span>' : ""}${esc(o.name || o.phone)}</div><div class="phone">${esc(o.phone || "")}</div></div><div class="price"><div class="v">Rs ${o.total}</div><div class="f">floor Rs ${o.floor_total || 0}</div></div></div>
    <div class="items">${esc(itemsLine(o.items))}</div><div class="chips">${marginChip(o.total, o.floor_total || 0)}${stateChip(o.status)}${o.status === "confirmed" ? chip("ready " + hhmm(o.ready_at), "green") : ""}</div>
    <div class="meta"><span>${esc((d.mode || "").replace(/^\w/, s => s.toUpperCase()))}${d.area ? " · " + esc(d.area) : ""}${c.requested_time ? " · " + esc(fmtTime(c.requested_time)) : ""}</span><span>${ago(o.created_at)}</span></div>
    <div class="last">${esc(c.last || "")}</div></div>`;
}
function select(kind, id) { sel = {kind, id}; lastMsg = null; subtab = "confirm"; renderBoard(); renderDrawer(); }
function closeDrawer() { sel = null; lastMsg = null; renderBoard(); renderDrawer(); }

/* ---------- drawer ---------- */
async function renderDrawer() {
  const box = $("drawer"); if (!box) return;
  if (!sel) { box.hidden = true; box.innerHTML = ""; return; }
  const row = sel.kind === "order" ? S.orders.find(o => o.id === sel.id) : convOf(sel.id);
  if (!row || !row.id) { sel = null; box.hidden = true; return; }
  const conv = sel.kind === "order" ? convOf(row.conversation_id) : row;
  const name = row.name || conv.name || conv.phone, phone = row.phone || conv.phone, status = sel.kind === "order" ? row.status : row.state;
  const cart = sel.kind === "order" ? row.items : (conv.cart || []), d = conv.delivery || {}, fee = +d.fee || 0;
  const [total, floor] = sel.kind === "order" ? [row.total, row.floor_total || 0] : cartTotals(cart, fee);
  let h = `<div class="dk-drawer"><div class="hd">${av(name, 44)}<div><div class="n">${esc(name)}</div><div class="p">${esc(phone)} · ${stateChip(status)}</div></div><button class="x" onclick="closeDrawer()">✕</button></div>`;
  if (lastMsg) h += `<div class="dk-msgbox">📲 Customer gets: “${esc(lastMsg)}”</div>`;
  if (cart.length) {
    h += `<table class="dk-cart"><tr><th>Item</th><th class="r">Qty</th><th class="r">Unit</th><th class="r">Rs</th></tr>` + cart.map(c => `<tr><td>${esc(c.name || c.item_id)}${(c.add_ons || []).length ? `<div style="font-size:11px;color:#8a9a9b">+ ${esc(c.add_ons.map(a => a.name).join(", "))}</div>` : ""}</td><td class="r">${c.qty || 1}</td><td class="r">${c.unit_price || 0}</td><td class="r">${(+c.qty || 1) * (+c.unit_price || 0)}</td></tr>`).join("") +
      (fee ? `<tr><td>Delivery · ${esc(d.area || "")}</td><td></td><td></td><td class="r">${fee}</td></tr>` : "") + `</table>
      <div class="dk-total"><div>${marginChip(total, floor)} <span style="font-size:12px;color:#6b7c7d">${esc((d.mode || "").replace(/^\w/, s => s.toUpperCase()))}${conv.requested_time ? " · " + esc(fmtTime(conv.requested_time)) : ""}</span></div><div class="v">Rs ${total}</div></div>`;
  }
  if (sel.kind === "order") {
    const o = row, done = s => ["confirmed", "delivered"].includes(s);
    const steps = [["Received", o.created_at, true], [["rejected", "countered"].includes(o.status) ? pretty(o.status) : "Confirmed", o.decided_at, done(o.status) || ["rejected", "countered"].includes(o.status)], ["Cooking", o.ready_at, done(o.status)], ["Delivered", o.status === "delivered" ? o.decided_at : null, o.status === "delivered"]];
    h += `<div class="dk-timeline">${steps.map(([l, ts, ok]) => `<div class="dk-step ${ok ? "done" : ""}">${esc(l)}<span class="t">${ok && ts ? hhmm(ts) : "&nbsp;"}</span></div>`).join("")}</div>`;
  }
  if (sel.kind === "order" && row.status === "awaiting_chef") {
    h += `<div class="dk-h">Your call</div><div class="subtabs">${["confirm", "counter", "reject"].map(t => `<button class="${subtab === t ? "on" : ""}" onclick="subtab='${t}';renderDrawer()">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}</div>`;
    if (subtab === "confirm") h += `<label class="kc-label">ETA minutes</label><input class="kc-input" type="number" id="eta" value="45" min="5" max="240" step="5"><div style="height:8px"></div><button class="btn p" onclick="decide('confirm')">Confirm order</button>`;
    else if (subtab === "counter") h += `<label class="kc-label">New price or time</label><input class="kc-input" id="note" placeholder="e.g. Rs 1200 total, or 9 baje"><div style="height:8px"></div><button class="btn" onclick="decide('counter')">Send counter</button>`;
    else h += `<label class="kc-label">Reason (relayed politely)</label><input class="kc-input" id="note" placeholder="e.g. chicken khatam"><div style="height:8px"></div><button class="btn" onclick="decide('reject')">Reject</button>`;
  } else if (sel.kind === "order" && row.status === "confirmed") {
    h += `<div class="info">Confirmed · ETA ${row.eta_minutes} min, ready at ${hhmm(row.ready_at)}</div><button class="btn" onclick="delivered('${row.id}')">✅ Mark delivered</button>`;
  } else if (sel.kind === "order") h += `<div class="info">Status: ${esc(pretty(row.status))}</div>`;
  if (conv.id && !["closed", "blocked"].includes(conv.state)) {
    const paused = !!conv.agent_paused;
    h += `<div class="dk-h">Chat control</div>`;
    h += paused ? `${chip("agent paused · you are replying", "amber")}<div style="height:8px"></div><button class="btn" onclick="pause('${conv.id}', false)">🤖 Hand back to agent</button>` : `<button class="btn" onclick="pause('${conv.id}', true)">✋ Take over this chat</button>`;
    const tpls = S.rules["chat.templates"] || [];
    if (tpls.length) h += `<div style="font-size:11px;color:#6b7c7d;margin:10px 0 6px">Quick replies · one tap sends</div>` + tpls.map(t => `<button class="btn sm" style="margin-bottom:6px;text-align:left;font-weight:500" onclick="chefSend('${conv.id}', ${JSON.stringify(t).replace(/"/g, "&quot;")})">${esc(t)}</button>`).join("");
    h += `<form class="chatform" onsubmit="event.preventDefault(); chefSend('${conv.id}', this.t.value); this.t.value='';"><input class="kc-input" name="t" placeholder="Type to the customer yourself…"><button class="btn" type="submit">Send</button></form>`;
  }
  h += `<div class="dk-h">Transcript</div><div id="transcript"></div></div>`;
  box.hidden = false; box.innerHTML = h;
  if (conv.id) $("transcript").innerHTML = bubbles(await get("/api/messages/" + conv.id), name, phone);
}
function bubbles(msgs, name, phone) {
  let h = `<div class="dk-chatwrap"><div class="dk-chathead">${av(name, 32)}<div><div class="n">${esc(name)}</div><div class="s">${esc(phone)} · online</div></div><div class="r">Customer Agent · live</div></div><div class="dk-panel"><div class="dk-day"><span>Today</span></div>`;
  if (!msgs.length) h += `<div class="dk-empty" style="background:rgba(255,255,255,.7)">No messages yet.</div>`;
  for (const m of msgs) {
    const cust = m.direction === "in", chef = m.source === "chef";
    h += `<div class="dk-row ${cust ? "cust" : "agent"}"><div class="dk-bubble ${cust ? "cust" : chef ? "chef" : "agent"}">${esc(m.text)}<span class="ts">${hhmm(m.ts)}${cust ? "" : '<span class="tick">✓✓</span>'}</span></div>`;
    if (!cust && !chef) { const why = (m.reason || "").split(" | guards:")[0]; const fb = String(m.source || "").startsWith("fallback"); h += `<div class="dk-sub">${m.state_after ? `<span class="why">${esc(pretty(m.state_after))}</span>` : ""}${why && !/^(heuristic|llm)$/.test(why) ? `<span class="why">${esc(why.slice(0, 120))}</span>` : ""}${fb ? '<span class="src fb">offline mode</span>' : ""}</div>`; }
    h += `</div>`;
  }
  return h + `</div></div>`;
}
async function decide(decision) {
  const eta = decision === "confirm" ? +($("eta").value || 45) : null, note = decision !== "confirm" ? ($("note").value || "") : "";
  try { const r = await api("/api/decide", {order_id: sel.id, decision, eta_minutes: eta, note}); lastMsg = r.customer_message; lastTurn = new Set(["Chef"]); } catch (e) {}
  await refresh();
}
async function delivered(id) { await api("/api/delivered/" + id, {}); lastTurn = new Set(["Chef"]); refresh(); }
async function pause(id, p) { await api("/api/pause", {conversation_id: id, paused: p}); refresh(); }
async function chefSend(id, text) { if (!text || !text.trim()) return; await api("/api/send", {conversation_id: id, text: text.trim()}); lastTurn = new Set(["Chef"]); refresh(); }

/* ---------- live chat ---------- */
function renderPicker() {
  const p = $("pick"), cur = p.value; const seen = new Set();
  let opts = `<option value="">New customer</option>`;
  for (const c of S.conversations) { if (!c.phone || seen.has(c.phone)) continue; seen.add(c.phone); opts += `<option value="${esc(c.phone)}" data-name="${esc(c.name === c.phone ? "" : c.name || "")}">${esc(c.name || "Customer")} · ${esc(c.phone)} · ${esc(pretty(c.state))}</option>`; }
  p.innerHTML = opts; p.value = [...p.options].some(o => o.value === cur) ? cur : "";
  $("quick").innerHTML = DEMO.map((l, i) => `<button class="btn sm" style="margin-bottom:6px;text-align:left;font-weight:500" onclick="quick(${i})">${i + 1}. ${esc(l)}</button>`).join("");
}
function pickChange() { const p = $("pick"); const o = p.options[p.selectedIndex]; if (p.value) { $("phone").value = p.value; $("cname").value = o.dataset.name || ""; } $("newcust").style.display = p.value ? "none" : "block"; loadChat(); }
async function loadChat() {
  const phone = $("phone").value.trim(), name = $("cname").value.trim();
  const c = S && S.conversations.find(x => x.phone === phone);
  const msgs = c ? await get("/api/messages/" + c.id) : [];
  $("chatbox").innerHTML = bubbles(msgs, name || (c && c.name) || "Customer", phone);
  const pnl = $("chatbox").querySelector(".dk-panel"); if (pnl) pnl.scrollTop = pnl.scrollHeight;
}
function quick(i) { $("text").value = DEMO[i]; sendChat(); }
async function sendChat() {
  const text = $("text").value.trim(), phone = $("phone").value.trim(); if (!text || busy) return;
  if (!phone) { toast("Enter a phone number first."); return; }
  busy = true; $("sendbtn").disabled = true; $("sendbtn").textContent = "typing…";
  try {
    const out = await api("/api/chat", {phone, name: $("cname").value.trim() || null, text}); $("text").value = "";
    lastTurn = new Set(["Customer Agent"]); if (out.guards && out.guards.length) lastTurn.add("Guard");
    if (out.source === "paused") toast("You have taken over this chat: the agent stayed quiet. Reply from the Orders drawer.");
    else if (String(out.source || "").startsWith("fallback")) toast("Assistant is in offline mode for this reply; your rules still applied.");
  } catch (e) {}
  busy = false; $("sendbtn").disabled = false; $("sendbtn").textContent = "Send";
  await refresh();
}

/* ---------- menu & rules ---------- */
let menuFilled = false;
function renderMenu() {
  const editing = document.activeElement && $("menu-forms") && $("menu-forms").contains(document.activeElement);
  if (!menuFilled || !editing) {
    if ($("edtable")) $("edtable").innerHTML = `<tr><th>Item</th><th>Price</th><th>Floor</th><th>Prep min</th><th>Capacity</th><th>Available</th><th></th></tr>` + S.menu.map(m => `<tr data-id="${esc(m.id)}"><td><b>${esc(m.name)}</b></td><td><input type="number" name="price" value="${m.price}"></td><td><input type="number" name="floor" value="${m.floor_price}"></td><td><input type="number" name="prep" value="${m.prep_minutes}"></td><td><input type="number" name="cap" value="${m.daily_capacity}"></td><td><input type="checkbox" name="av" ${m.available_today ? "checked" : ""}></td><td><button type="button" class="x" title="Delete item" onclick="delItem('${esc(m.id)}', ${JSON.stringify(m.name).replace(/"/g, "&quot;")})">🗑</button></td></tr>`).join("");
    const r = S.rules, set = (id, v) => { if ($(id)) $(id).value = v ?? ""; };
    set("r-shop", r["shop.name"]); set("r-sig", r["chat.signature"]); set("r-greet", r["chat.greeting"]); set("r-tone", r["chat.tone"] || "warm"); set("r-lang", r["chat.language"] || "roman_urdu"); set("r-tpl", (r["chat.templates"] || []).join("\n"));
    set("r-style", r["negotiation.style"] || "bundle_first"); set("r-disc", r["negotiation.max_discount_pct"]); set("r-rounds", r["negotiation.max_rounds"]); set("r-hours", r["kitchen.hours"]); set("r-buf", r["kitchen.buffer_minutes"]); set("r-par", r["kitchen.max_parallel_orders"]);
    if ($("r-areas")) $("r-areas").value = Object.entries(r["delivery.areas"] || {}).map(([a, f]) => `${a}: ${f}`).join("\n");
    if ($("r-pickup")) $("r-pickup").checked = r["delivery.pickup_allowed"] !== false;
    if ($("r-sweet")) $("r-sweet").checked = r["negotiation.allow_free_addon_as_sweetener"] !== false;
    menuFilled = true;
  }
  $("menucards").innerHTML = S.menu.map(m => { const cap = m.daily_capacity || 0, sold = m.sold_today || 0, pct = cap ? Math.min(100, Math.round(sold * 100 / cap)) : 0;
    return `<div class="dk-item ${m.available_today ? "" : "off"}"><div class="n"><span>${esc(m.name)}</span><span class="p">Rs ${m.price}</span></div><div class="d">${esc(m.description || "")}</div>
      <div class="row">${chip("floor " + m.floor_price, "amber")}${chip(m.prep_minutes + " min", "blue")}${m.available_today ? "" : chip("not today", "red")}</div>
      <div class="row" style="margin-top:6px">${(m.add_ons || []).map(a => chip(`+${a.name} ${a.price || 0}`, "grey")).join("")}${(m.allergens || []).map(a => chip(a, "red")).join("")}</div>
      <div class="dk-bar"><i style="width:${pct}%"></i></div><div class="cap"><span>sold ${sold} / ${cap}</span><span>${Math.max(0, cap - sold)} left</span></div>
      <div style="margin-top:8px;display:flex;gap:6px"><button class="btn sm" onclick="avail('${m.id}', ${m.available_today ? "false" : "true"})">${m.available_today ? "🚫 Mark sold out" : "✅ Back on"}</button><button class="btn sm" onclick="editDetails('${m.id}')">Details</button></div></div>`; }).join("") || `<div class="kc-empty">No items yet. Add one above.</div>`;
  const r = S.rules, areas = r["delivery.areas"] || {};
  if ($("rulesum")) $("rulesum").innerHTML = [`Haggling: ${String(r["negotiation.style"] || "").replace(/_/g, " ")}, never below floor, max ${r["negotiation.max_discount_pct"] || 0}% off`, `Up to ${r["negotiation.max_rounds"] || 3} counter-offers, then it asks you`,
    `Kitchen ${r["kitchen.hours"] || ""} · ${r["kitchen.buffer_minutes"] || 0} min buffer · ${r["kitchen.max_parallel_orders"] || 0} orders at once`, "Delivers to " + (Object.entries(areas).map(([a, f]) => `${a} (Rs ${f})`).join(", ") || "nowhere (pickup only)") + (r["delivery.pickup_allowed"] !== false ? " · pickup allowed" : ""),
    `Tone: ${r["chat.tone"] || "warm"} · ${String(r["chat.language"] || "").replace(/_/g, " ")}`].map(t => `<div class="dk-rule">${esc(t)}</div>`).join("");
}
async function saveMenu() {
  const rows = [...$("edtable").querySelectorAll("tr[data-id]")]; let n = 0;
  for (const tr of rows) { const g = k => tr.querySelector(`[name=${k}]`); try { await api("/api/menu/item", {item_id: tr.dataset.id, price: +g("price").value, floor_price: +g("floor").value, prep_minutes: +g("prep").value, daily_capacity: +g("cap").value, available_today: g("av").checked}); n++; } catch (e) {} }
  toast(`Saved ${n} items; the assistant uses the new prices from the next reply.`); menuFilled = false; refresh();
}
async function addItem() {
  const name = $("new-name").value.trim(), price = +$("new-price").value, floor = +($("new-floor").value || price);
  if (!name || !price) return toast("Name and price are required");
  try { await api("/api/menu/item", {name, price, floor_price: floor, prep_minutes: +($("new-prep").value || 30), daily_capacity: +($("new-cap").value || 20), description: $("new-desc").value.trim()}); } catch (e) { return; }
  ["new-name", "new-price", "new-floor", "new-desc"].forEach(id => $(id).value = ""); toast("Item added"); menuFilled = false; refresh();
}
async function delItem(id, name) { if (!confirm(`Delete ${name} from the menu?`)) return; await api("/api/menu/delete", {item_id: id}); toast("Item deleted"); menuFilled = false; refresh(); }
function editDetails(id) {
  const m = S.menu.find(x => x.id === id); if (!m) return;
  const box = $("details-box"); box.hidden = false; box.dataset.id = id;
  $("d-title").textContent = m.name; $("d-ingr").value = (m.ingredients || []).join(", "); $("d-allg").value = (m.allergens || []).join(", "); $("d-port").value = (m.portions || []).join(", ");
  $("d-addons").value = (m.add_ons || []).map(a => `${a.name}: ${a.price || 0}`).join("\n"); $("d-desc").value = m.description || "";
  box.scrollIntoView({behavior: "smooth", block: "center"});
}
async function saveDetails() {
  const id = $("details-box").dataset.id, split = v => v.split(",").map(s => s.trim()).filter(Boolean);
  const add_ons = $("d-addons").value.split("\n").map(s => s.trim()).filter(Boolean).map(l => { const [n, p] = l.split(":"); return {name: n.trim(), price: +(p || 0)}; });
  await api("/api/menu/details", {item_id: id, ingredients: split($("d-ingr").value), allergens: split($("d-allg").value), portions: split($("d-port").value), add_ons, description: $("d-desc").value.trim()});
  toast("Details saved"); $("details-box").hidden = true; menuFilled = false; refresh();
}
async function saveProfile() {
  if (!$("r-shop").value.trim() || !$("r-sig").value.trim() || !$("r-greet").value.trim()) return toast("Shop name, signature and greeting cannot be empty");
  await api("/api/rules", {rules: {"shop.name": $("r-shop").value.trim(), "chat.signature": $("r-sig").value.trim(), "chat.greeting": $("r-greet").value.trim(), "chat.tone": $("r-tone").value, "chat.language": $("r-lang").value, "chat.templates": $("r-tpl").value.split("\n").map(s => s.trim()).filter(Boolean)}});
  toast("Profile saved"); menuFilled = false; refresh();
}
function parseAreas(text) { const out = {}; for (const line of text.split("\n")) { const t = line.trim(); if (!t) continue; const i = t.lastIndexOf(":"); if (i < 1) throw new Error(`"${t}" should look like Gulshan: 150`); const fee = +t.slice(i + 1).trim(); if (isNaN(fee) || fee < 0) throw new Error(`fee for ${t.slice(0, i)} must be 0 or more`); out[t.slice(0, i).trim()] = fee; } return out; }
async function saveRules() {
  let areas; try { areas = parseAreas($("r-areas").value || ""); } catch (e) { return toast(e.message); }
  if (!/^\d{1,2}:\d{2}-\d{1,2}:\d{2}$/.test($("r-hours").value)) return toast("Kitchen hours must look like 11:00-22:00");
  await api("/api/rules", {rules: {"negotiation.style": $("r-style").value, "negotiation.max_discount_pct": +$("r-disc").value, "negotiation.max_rounds": +$("r-rounds").value, "negotiation.allow_free_addon_as_sweetener": $("r-sweet").checked, "kitchen.hours": $("r-hours").value, "kitchen.buffer_minutes": +$("r-buf").value, "kitchen.max_parallel_orders": +$("r-par").value, "delivery.areas": areas, "delivery.pickup_allowed": $("r-pickup").checked}});
  toast("Rules saved; they apply to the next reply."); menuFilled = false; refresh();
}
async function avail(id, on) { await api("/api/menu/available", {item_id: id, available: on}); toast(on ? "Back on the menu" : "Marked sold out; the assistant stops offering it now"); menuFilled = false; refresh(); }

/* ---------- customers ---------- */
function renderCustomers() {
  const rows = S.customers || [];
  const convByCust = {}; S.conversations.forEach(c => { if (!convByCust[c.customer_id]) convByCust[c.customer_id] = c; });
  $("custtable").innerHTML = rows.length ? `<table class="kc-table"><tr><th>Customer</th><th>Phone</th><th>Orders</th><th>Last order</th><th>Total spent</th><th></th></tr>` + rows.map(c => { const conv = convByCust[c.id];
    return `<tr><td><div class="kc-row" style="gap:8px">${av(c.name, 28)}<b>${esc(c.name)}</b></div></td><td>${esc(c.phone)}</td><td>${c.orders_count || 0}</td><td>${c.last_order_at ? ago(c.last_order_at) : "—"}</td><td>Rs ${(c.total_spent || 0).toLocaleString()}</td><td>${conv ? `<a class="kc-btn sm" href="/app?conv=${conv.id}">Open chat</a>` : ""}</td></tr>`; }).join("") + `</table>` : `<div class="kc-empty">No customers yet. They appear after the first chat.</div>`;
}

/* ---------- activity ---------- */
function renderActivity() {
  const nodes = [["Customer", "WhatsApp / web", "asks, haggles, orders", lastTurn.has("Customer")], ["Your assistant", "talks for you", "menu, prices, add-ons, delivery details", lastTurn.has("Customer Agent")], ["Your rules", "always applied", "floor price · capacity · timing · areas · safety", lastTurn.has("Guard")], ["You", "one tap", "confirm · counter · decline", lastTurn.has("Chef")]];
  $("flow").innerHTML = nodes.map(([k, t, s, on], i) => (i ? `<div class="dk-arrow">›</div>` : "") + `<div class="dk-node ${on ? "active" : ""}"><div class="k">${k}</div><div class="t">${t}</div><div class="s">${s}</div></div>`).join("");
  const r = S.report || {};
  $("report").innerHTML = kpis([["Revenue (confirmed)", `Rs ${(r.revenue || 0).toLocaleString()}`, `${r.confirmed || 0} orders · ${r.delivered || 0} delivered`, "#2b8a3e"], ["Margin protected", `Rs ${(r.above_floor || 0).toLocaleString()}`, `${r.lowballs_held || 0} lowball offers held at floor`, "#F0A634"], ["Chats handled", r.chats || 0, `${r.blocked || 0} blocked · ${r.rejected || 0} rejected`, "#1f4f8a"], ["Your effort", `${r.chef_taps || 0} taps`, `vs ${r.auto_replies || 0} replies your assistant wrote`, "#5b3fa0"]]);
  $("topitems").innerHTML = (r.top_items || []).map(([n, q]) => `<div class="dk-rule"><b>${esc(n)}</b> · ${q} sold</div>`).join("");
  const rows = (S.audit || []).filter(a => a.action !== "paused");
  $("log").innerHTML = rows.length ? rows.map(a => { let reason = String(a.reason || ""); if (a.action === "reply" && reason.includes("->")) { const t = reason.split(";"); reason = (t.slice(2).join(";").trim()).split(" | guards:")[0] || pretty(t[0].split("->").pop().trim()); }
    for (const [x, y] of [["payload", "chat"], ["bundle_first", "bundle-first"], ["hand off to chef", "sent to you"], ["handoff to chef", "sent to you"], ["the chef", "you"], ["chef", "you"], ["sweetener", "extra"], ["cart state", "order"], ["cart", "order"], ["_", " "]]) reason = reason.split(x).join(y);
    const who = AGENT[a.agent] || String(a.agent || "").replace(/_/g, " ");
    return `<div class="dk-logrow"><span class="t">${hhmm(a.ts) || "#" + a.id}</span><span class="a ${esc(a.agent)}">${esc(who)}</span><span>${esc(ACTIONS[a.action] || String(a.action || "").replace(/_/g, " "))}</span><span class="r" title="${esc(reason)}">${esc(reason)}</span></div>`; }).join("") : `<div class="dk-empty">Nothing happened yet. Start a chat.</div>`;
}

/* ---------- boot ---------- */
(async () => {
  const ph = new URLSearchParams(location.search).get("phone");
  if (ph && $("phone")) { $("phone").value = ph; $("cname").value = ""; }
  await refresh();
  if (ph && $("pick")) { $("pick").value = ph; pickChange(); }
  const q = new URLSearchParams(location.search).get("conv");
  if (q && $("board") && S) { const c = S.conversations.find(x => x.id === q); if (c) { const o = S.orders.find(x => x.conversation_id === q && x.status === "awaiting_chef"); select(o ? "order" : "conv", o ? o.id : c.id); } }
  setInterval(() => { if (!busy && !document.hidden) refresh(); }, 5000);
})();
