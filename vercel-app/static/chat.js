/* Public order chat: a customer talks to one shop's assistant. Name and phone live in localStorage. */
(function () {
  const KEY = "kc_pub:" + PC.slug;
  const $ = (id) => document.getElementById(id);
  let who = null, shown = 0, timer = null, sending = false;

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

  async function poll() {
    if (!who || sending) return;
    try {
      const r = await fetch(`/api/public/${encodeURIComponent(PC.slug)}/messages?phone=${encodeURIComponent(who.phone)}`, {headers: {Accept: "application/json"}});
      if (!r.ok) return;
      const data = await r.json();
      render(data.messages || []);
    } catch (e) { /* offline: keep what we have */ }
  }

  function render(msgs) {
    if (msgs.length < shown) { $("pc-log").innerHTML = ""; shown = 0; bubble("out", PC.greeting, "greet"); }
    for (let i = shown; i < msgs.length; i++) bubble(msgs[i].direction, msgs[i].text);
    shown = msgs.length;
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
    bubble("in", text);
    shown += 1;
    const typing = bubble("out", "…", "typing");
    try {
      const r = await fetch(`/api/public/${encodeURIComponent(PC.slug)}/chat`, {
        method: "POST", headers: {"Content-Type": "application/json", Accept: "application/json"},
        body: JSON.stringify({phone: who.phone, name: who.name, text})});
      const data = await r.json().catch(() => ({}));
      typing.remove();
      if (r.status === 429) { bubble("out", data.reply || "Please wait a few minutes.", "warn"); }
      else if (!r.ok) { bubble("out", data.detail || "Something went wrong, please try again.", "warn"); }
      else if (data.reply) { bubble("out", data.reply); shown += 1; }
    } catch (e) {
      typing.remove();
      bubble("out", "No connection. Please try again.", "warn");
    } finally { sending = false; }
    return false;
  };

  who = load();
  if (who && who.phone) openChat();
})();
