/* Public order chat: a customer talks to one shop's assistant. Name and phone live in localStorage. */
(function () {
  const KEY = "kc_pub:" + PC.slug;
  const $ = (id) => document.getElementById(id);
  let who = null, shown = 0, timer = null, sending = false, epoch = 0;

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  function bubble(direction, text, extra) {
    const log = $("pc-log");
    const div = document.createElement("div");
    div.className = "pc-b " + (direction === "in" ? "me" : "them") + (extra ? " " + extra : "");
    div.innerHTML = esc(text).replace(/\n/g, "<br>");
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    return div;
  }

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { return null; }
  }
  function save(v) { localStorage.setItem(KEY, JSON.stringify(v)); }
  // One random token per phone number, kept even after "not you?": it is what proves this browser
  // owns the chat for that number, so the same person can always come back to it.
  function tokenFor(phone) {
    const k = KEY + ":tok:" + phone;
    let t = localStorage.getItem(k);
    if (!t) {
      t = (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join(""));
      localStorage.setItem(k, t);
    }
    return t;
  }

  async function poll() {
    if (!who) return;
    const e = epoch;  // a send in flight bumps epoch; answers from before it are stale
    try {
      const r = await fetch(`/api/public/${encodeURIComponent(PC.slug)}/messages?phone=${encodeURIComponent(who.phone)}&token=${encodeURIComponent(tokenFor(who.phone))}`, {headers: {Accept: "application/json"}});
      if (!r.ok || e !== epoch) return;
      const data = await r.json();
      if (e !== epoch) return;
      render(data.messages || []);
    } catch (e) { /* offline: keep what we have */ }
  }

  // The server is the source of truth: whenever its count differs from what we drew, redraw
  // everything. Optimistic bubbles (.pending) survive only while their send is in flight.
  function render(msgs) {
    if (msgs.length === shown) return;
    const log = $("pc-log");
    const pending = sending ? Array.from(log.querySelectorAll(".pending")) : [];
    log.innerHTML = "";
    bubble("out", PC.greeting, "greet");
    msgs.forEach((m) => bubble(m.direction, m.text));
    shown = msgs.length;
    pending.forEach((p) => log.appendChild(p));
    log.scrollTop = log.scrollHeight;
  }

  function openChat() {
    $("pc-start").hidden = true;
    $("pc-chat").hidden = false;
    $("pc-who").textContent = (who.name ? who.name + " · " : "") + who.phone;
    $("pc-log").innerHTML = "";
    shown = 0;
    bubble("out", PC.greeting, "greet");
    poll();
    clearInterval(timer);
    timer = setInterval(poll, 4000);
    $("pc-text").focus();
  }

  window.startChat = function () {
    const name = $("pc-name").value.trim(), phone = $("pc-phone").value.trim();
    if (phone.replace(/\D/g, "").length < 7) { $("pc-phone").focus(); $("pc-phone").style.borderColor = "#E2574C"; return; }
    who = {name, phone};
    save(who);
    openChat();
  };

  window.resetChat = function () {
    localStorage.removeItem(KEY);
    who = null;
    clearInterval(timer);
    $("pc-chat").hidden = true;
    $("pc-start").hidden = false;
  };

  window.toggleMenu = function () { $("pc-menu").hidden = !$("pc-menu").hidden; };

  window.sendMsg = async function (ev) {
    ev.preventDefault();
    const input = $("pc-text"), text = input.value.trim();
    if (!text || !who || sending) return false;
    input.value = "";
    sending = true;
    epoch += 1;
    const mine = bubble("in", text, "pending");
    const typing = bubble("out", "…", "typing pending");
    try {
      const r = await fetch(`/api/public/${encodeURIComponent(PC.slug)}/chat`, {
        method: "POST", headers: {"Content-Type": "application/json", Accept: "application/json"},
        body: JSON.stringify({phone: who.phone, name: who.name, text, token: tokenFor(who.phone)})});
      const data = await r.json().catch(() => ({}));
      typing.remove();
      if (r.status === 429) { mine.classList.remove("pending"); bubble("out", data.reply || "Please wait a few minutes.", "warn"); }
      else if (r.status === 403) { mine.remove(); bubble("out", data.detail || "This number is used in another chat.", "warn"); }
      else if (!r.ok) { mine.classList.remove("pending"); bubble("out", data.detail || "Something went wrong, please try again.", "warn"); }
      else {
        if (data.reply) bubble("out", data.reply, "pending");
        sending = false;
        await poll();  // redraw from the server; the pending copies go away
      }
    } catch (e) {
      typing.remove();
      mine.classList.remove("pending");
      bubble("out", "No connection. Please try again.", "warn");
    } finally { sending = false; }
    return false;
  };

  who = load();
  if (who && who.phone) openChat();
})();
