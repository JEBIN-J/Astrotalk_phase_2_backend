const $ = id => document.getElementById(id);
const esc = s => String(s ?? "–").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const num = v => typeof v === "number" ? v.toLocaleString("en-US") : esc(v);
const icon = (id, cls = "") => `<svg class="i ${cls}" aria-hidden="true"><use href="#${id}"/></svg>`;
const facts = rows => rows.map(([k, v]) => `<dt class="muted">${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
// Pages the search box can open, read from the sidebar.
const PAGES = [...document.querySelectorAll('#nav a:not([target])')].map(a => [a.title, a.getAttribute("href")]);
const PATH = location.pathname;
// Fill an element only if the current page has it.
const put = (id, html) => { if ($(id)) $(id).innerHTML = html; };
const on = (id, type, fn) => $(id)?.addEventListener(type, fn);
const COLORS = ["--blue", "--orange", "--green", "--purple"].map(c => `var(${c})`);
const AVATARS = ["#9a4fe0", "#0b6ff5", "#d9489f", "#0f7f3a", "#b85a00"];
let stats = {}, users = [], places = [];
// The last generated chart is shared between the Kundli and AI pages.
let lastBirth = JSON.parse(sessionStorage.getItem("lastBirth") || "null");

/* ---------- API ---------- */
async function api(path, body, method = body ? "POST" : "GET") {
  let r;
  try {
    r = await fetch(path, { method, ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) });
  } catch { throw new Error("Can't reach the server. Check that the backend is running."); }
  if (r.status === 401 && $("panel")) { location.href = "/login"; return new Promise(() => {}); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.message || data.detail || data.error || "Server returned " + r.status);
  return data;
}
function say(id, text, kind = "") { $(id).textContent = text; $(id).className = "msg " + kind; }
// Run a form's action with its button disabled, showing any error under the form.
function onSubmit(formId, msgId, action) {
  on(formId, "submit", async e => {
    e.preventDefault();
    const btn = e.target.querySelector(".primary");
    btn.disabled = true;
    say(msgId, "");
    try { await action(Object.fromEntries(new FormData(e.target)), e.target); }
    catch (err) { say(msgId, err.message, "error"); }
    finally { btn.disabled = false; }
  });
}

/* ---------- Rendering ---------- */
function statCard([label, value, key, color, ic, bg, note]) {
  const ch = stats.change_vs_last_month?.[key];
  const foot = note || (ch == null ? "" : ch === 0 ? "Same as last month" : `<b>${ch < 0 ? "↓" : "↑"} ${ch > 0 ? "+" : ""}${ch}%</b>vs last month`);
  return `<div class="stat ${color}"><span class="ico">${icon(ic, ic === "cal" ? "" : "f")}</span><div class="t">${label}<strong>${num(value)}</strong></div>` +
    (foot ? `<div class="d">${foot}</div>` : "") + icon(bg, "f bg") + `</div>`;
}
const share = v => stats.total_users ? Math.round(v / stats.total_users * 100) + "%" : "–";

// Line chart of [{label, value}]. Labels thin out when there are many points.
function lineChart(id, d, W, H) {
  const L = 34, R = 24, T = 8, B = 24, raw = Math.max(...d.map(p => p.value), 6) / 6, mag = 10 ** Math.floor(Math.log10(raw));
  const step = Math.ceil([1, 2, 3, 5, 10].find(m => m * mag >= raw) * mag), max = step * 6;
  const gap = (W - L - R - 12) / Math.max(d.length - 1, 1), x = i => L + 12 + i * gap, y = v => T + (H - T - B) * (1 - v / max);
  const pts = d.map((p, i) => `${x(i)},${y(p.value)}`).join(" "), every = Math.ceil(52 / gap), dots = gap > 14;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Users: ${esc(d.map(p => p.label + " " + p.value).join(", "))}">
    <defs><linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b6ff5" stop-opacity=".42"/><stop offset="1" stop-color="#0b6ff5" stop-opacity=".12"/></linearGradient></defs>`;
  for (let v = 0; v <= max; v += step)
    s += `<path d="M${L} ${y(v)}H${W - 4}" stroke="${v ? "#dfe5f1" : "#8d99b3"}"/><text x="${L - 7}" y="${y(v) + 4}" text-anchor="end">${v >= 1000 ? v / 1000 + "K" : v}</text>`;
  s += `<polygon points="${x(0)},${y(0)} ${pts} ${x(d.length - 1)},${y(0)}" fill="url(#fade)"/><polyline points="${pts}" fill="none" stroke="var(--blue)" stroke-width="2" stroke-linejoin="round"/>`;
  d.forEach((p, i) => s += (dots ? `<circle cx="${x(i)}" cy="${y(p.value)}" r="4" fill="#fff" stroke="var(--blue)" stroke-width="2"/>` : "") +
    ((d.length - 1 - i) % every ? "" : `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${esc(p.label)}</text>`));
  d.forEach((p, i) => s += `<rect x="${x(i) - gap / 2}" y="0" width="${gap}" height="${H}" fill="transparent" data-tip="${esc(p.label)}: ${num(p.value)} user${p.value === 1 ? "" : "s"}" data-x="${x(i) / W * 100}" data-y="${y(p.value) / H * 100}"/>`);
  put(id, s + "</svg>");
}
function renderDonut() {
  const d = stats.kundli_distribution || [], total = d.reduce((a, p) => a + p.count, 0);
  if (!total) { $("dist").innerHTML = '<p class="muted">Appears when someone makes a chart in the app.</p>'; return; }
  const r = 53, C = 2 * Math.PI * r;
  let at = 0, arcs = "", legend = "";
  d.forEach((p, i) => {
    const f = p.count / total, pct = Math.round(f * 100), mid = (at + f / 2) * 2 * Math.PI;
    arcs += `<circle cx="65" cy="65" r="${r}" fill="none" stroke="${COLORS[i]}" stroke-width="22" stroke-dasharray="${Math.max(f * C - 1.5, .5)} ${C}" stroke-dashoffset="${-at * C}" transform="rotate(-90 65 65)" pointer-events="stroke" data-tip="${esc(p.type)}: ${num(p.count)}" data-x="${50 + 41 * Math.sin(mid)}" data-y="${50 - 41 * Math.cos(mid)}"/>`;
    legend += `<li><i style="background:${COLORS[i]}"></i>${esc(p.type)}<b>${pct}%</b></li>`;
    at += f;
  });
  $("dist").innerHTML = `<div class="donut"><svg viewBox="0 0 130 130" aria-hidden="true">${arcs}</svg><div><strong>${num(total)}</strong>Total</div></div><ul class="legend">${legend}</ul>`;
}
// Hover labels for both charts.
document.addEventListener("pointerover", e => {
  document.querySelectorAll(".tip").forEach(t => t.remove());
  const m = e.target.closest?.("[data-tip]");
  if (!m) return;
  const t = document.createElement("div");
  t.className = "tip"; t.textContent = m.dataset.tip; t.style.left = m.dataset.x + "%"; t.style.top = m.dataset.y + "%";
  m.closest(".plot,.donut").append(t);
  const r = t.getBoundingClientRect(), W = document.documentElement.clientWidth;
  t.style.marginLeft = Math.min(0, W - 6 - r.right) + Math.max(0, 6 - r.left) + "px";
});

const avatar = u => `<span class="av" style="background:${AVATARS[(u.user_id ?? u.id) % 5]}" aria-hidden="true">${esc(initials(u.user ?? u.name))}</span>`;
function userTable(list) {
  if (!users.length) return '<p class="muted">No one has used the app since tracking was added. People appear here as soon as they open the updated app.</p>';
  if (!list.length) return '<p class="muted">No users match.</p>';
  return `<table class="people"><thead><tr><th>#</th><th>Name</th><th>Most used</th><th>Activity</th><th>Joined</th><th>Status</th><th>Actions</th></tr></thead><tbody>` + list.map(u =>
    `<tr><td>${users.indexOf(u) + 1}</td><td><div class="cell">${avatar(u)}<div><a class="name" href="/users/${u.id}">${esc(u.name)}</a>${u.phone ? `<div class="muted">${esc(u.phone)}</div>` : ""}</div></div></td>
      <td><div class="cell">${icon("bars")}${esc(u.top_section || "Only opened the app")}</div></td><td><span class="plan">${num(u.uses)} use${u.uses === 1 ? "" : "s"}</span></td>
      <td><div class="cell">${icon("cal")}${esc(day(u.joined))}</div></td><td><span class="plan ${u.active ? "on" : "off"}">${u.active ? "Active" : "Inactive"}</span></td>
      <td><button class="dots" data-user="${u.id}" aria-label="Actions for ${esc(u.name)}">•••</button></td></tr>`).join("") + "</tbody></table>";
}
const initials = n => n.trim().split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
const day = s => new Date(s.length === 10 ? s + "T00:00" : s).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
const match = (u, q) => `${u.name} ${u.phone || ""} ${u.profile.place_of_birth || ""} ${u.top_section || ""}`.toLowerCase().includes(q.trim().toLowerCase());
const renderUsers = () => { if ($("allUsers")) put("allUsers", userTable(users.filter(u => match(u, $("filter").value)))); };

function renderAll() {
  const s = stats, U = ["Total Users", s.total_users, "total_users", "blue", "group", "group"], R = ["Total Revenue", s.total_revenue, "total_revenue", "green", "coins", "grow", "No payments in the app yet"],
    A = ["AI Calls Made", s.ai_calls_made, "ai_calls_made", "orange", "call", "wave"], K = ["Kundlis Generated", s.kundli_generated, "kundli_generated", "purple", "kundli", "kundli"];
  put("stats", [U, R, A, K].map(statCard).join(""));
  put("aiStats", statCard(A));
  put("revStats", statCard(R) + statCard(["Active Subscribers", s.active_subscribers, "", "blue", "group", "group", "No subscriptions in the app yet"]));
  put("side", [["Active This Week", s.weekly_active_users, "user", "blue", 1], ["Active Today", s.daily_active_users, "cal", "green", 1], ["New This Week", s.recent_signups, "users", "purple"]]
    .map(([l, v, ic, c, p]) => `<div><span class="round ${c}">${icon(ic, ic === "cal" ? "" : "f")}</span><span>${l}<strong>${num(v)} ${p ? `<span>(${share(v)})</span>` : ""}</strong></span></div>`).join(""));
  if ($("growth")) { lineChart("growth", s.user_growth.map(p => ({ label: p.month, value: p.users })), 340, 172); renderDonut(); }
  renderUsers();
  renderWhatsApp();
  put("recent", userTable(users.slice(0, 5)));
  put("alerts", (s.alerts || []).map(a => `<li><b>${esc(a.title)}</b><span class="muted">${esc(a.detail)}</span></li>`).join("") || '<li class="muted">No alerts.</li>');
  if (PATH === "/notifications") sessionStorage.setItem("alertsRead", "1");
  const unread = sessionStorage.getItem("alertsRead") ? 0 : (s.alerts || []).length;
  $("dot").hidden = $("badge").hidden = !unread;
  $("badge").textContent = unread;
}
async function load() {
  $("loadMsg").textContent = "";
  loadFeeds();
  loadAnalytics();
  loadPerson();
  loadFeedback();
  try { [stats, users] = await Promise.all([api("/api/v1/admin/stats"), api("/api/v1/admin/users")]); renderAll(); }
  catch (e) { $("loadMsg").textContent = "Couldn't load the dashboard: " + e.message; }
}

/* ---------- App usage ---------- */
function usageTable(rows, label, cols) {
  if (!rows.length) return '<p class="muted">Nothing used in this period.</p>';
  const size = r => (r.opens || 0) + r.uses, top = Math.max(...rows.map(size), 1);
  return `<table class="usage"><thead><tr><th>${label}</th>${cols.map(([t]) => `<th class="n">${t}</th>`).join("")}</tr></thead><tbody>` + rows.map(r =>
    `<tr><td>${esc(r.feature || r.section)}${r.feature ? ` <small>${esc(r.section)}</small>` : ""}<div class="use"><i style="width:${size(r) / top * 100}%"></i></div></td>${cols.map(([, k]) => `<td class="n">${num(r[k])}</td>`).join("")}</tr>`).join("") + "</tbody></table>";
}
async function loadAnalytics() {
  if (!$("aStats")) return;
  try {
    const a = await api("/api/v1/admin/analytics?days=" + $("aDays").value);
    put("aStats", [["Active Users", a.users, "", "blue", "group", "group", `${num(a.new_users)} new in this period`],
      ["App Opens", a.app_opens, "", "green", "home", "grow", a.users ? `${(a.app_opens / a.users).toFixed(1)} per active user` : ""],
      ["Calculations", a.uses, "", "purple", "kundli", "kundli", a.users ? `${(a.uses / a.users).toFixed(1)} per active user` : ""],
      ["Failed Requests", a.failed, "", "orange", "bolt", "wave", "Errors people ran into"]].map(statCard).join(""));
    const narrow = $("aDaily").clientWidth < 600;
    lineChart("aDaily", a.daily.map(d => ({ label: new Date(d.date + "T00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }), value: d.users })), narrow ? 340 : 1000, narrow ? 180 : 240);
    put("aSections", usageTable(a.sections, "Section", [["Users", "users"], ["Opened", "opens"], ["Used", "uses"]]));
    put("aFeatures", usageTable(a.features, "Feature", [["Users", "users"], ["Used", "uses"]]));
    const f = $("aFilter"), now = f.value;
    f.innerHTML = '<option value="">All sections</option>' + a.sections.map(r => `<option>${esc(r.section)}</option>`).join("");
    f.value = a.sections.some(r => r.section === now) ? now : "";
  } catch (e) { $("loadMsg").textContent = "Couldn't load analytics: " + e.message; }
}
async function loadPerson() {
  if (!$("person")) return;
  try {
    const u = await api("/api/v1/admin/users/" + $("person").dataset.user), p = u.profile;
    put("person", `<div class="who">${avatar(u)}<div><h2>${esc(u.name)}</h2><span class="muted">Last active ${esc(when(u.last_active))}</span></div>${u.phone ? `<button class="primary" id="waOpen" style="margin-left:auto">Send WhatsApp message</button>` : ""}</div>
      <div class="stats">${[["Calculations", u.uses, "", "purple", "kundli", "kundli"], ["App Opens", u.app_opens, "", "green", "home", "grow"], ["Days Active", u.days, "", "blue", "cal", "group"]].map(statCard).join("")}</div>`);
    on("waOpen", "click", () => openWhatsApp(u));
    loadWhatsApp("waHistory", u.id);
    put("uProfile", facts([["WhatsApp", u.phone ? `${u.phone} (${checked(u)})` : "Number not shared"], ["Born", p.date_of_birth ? [day(p.date_of_birth), p.time_of_birth?.slice(0, 5)].filter(Boolean).join(", ") : "Not entered"], ["Birth place", p.place_of_birth || "Not entered"],
      ["Device", u.platform || "Unknown"], ["First seen", when(u.joined)], ["Status", u.active ? "Active" : "Inactive"]]));
    put("uSections", usageTable(u.sections, "Section", [["Opened", "opens"], ["Used", "uses"]]));
  } catch (e) { put("person", `<p class="msg error">${esc(e.message)}</p>`); }
}
/* ---------- WhatsApp ---------- */
let waUser;
const checked = u => u.phone_verified ? "verified" : "not verified";
function openWhatsApp(u) {
  waUser = u;
  $("waForm").reset(); say("waMsg", "");
  $("waTitle").textContent = u.name;
  put("waFace", avatar(u));
  $("waTo").textContent = u.phone ? `${u.phone} (${checked(u)})` : "This person has not shared a WhatsApp number yet. They can do it in the mobile app: Profile, then WhatsApp messages.";
  $("waWrite").hidden = $("waSend").hidden = $("waText").disabled = !u.phone;
  $("waText").value = `Hello${/^Guest \d+$/.test(u.name) ? "" : " " + u.name}, `;
  put("waPast", "");
  loadWhatsApp("waPast", u.id);
  $("waBox").showModal();
}
async function loadWhatsApp(box, userId) {
  try {
    const list = await api(`/api/v1/admin/users/${userId}/whatsapp`), label = { sent: "Sent", opened: "Opened in WhatsApp", failed: "Failed" };
    if (box === "waPast" && waUser.id !== userId) return;
    put(box, list.map(m => `<article><div><b>${esc(m.sender)}</b> <span class="${m.status === "failed" ? "bad" : "muted"}">${label[m.status]}</span><div>${esc(m.message)}</div></div><time datetime="${m.at}">${esc(when(m.at))}</time></article>`).join("") || '<p class="muted">No messages yet.</p>');
  } catch (e) { put(box, `<p class="msg error">${esc(e.message)}</p>`); }
}
// The WhatsApp page: everyone, with those who shared a number first.
let waShow = "", waAway = "";
// Groups by whole days since the person last used the app: [id, label, from, up to].
const AWAY = [["", "Any time", 0, Infinity], ["today", "Today", 0, 0], ["days", "1 to 6 days ago", 1, 6], ["weeks", "1 to 4 weeks ago", 7, 29],
  ["months", "1 to 3 months ago", 30, 89], ["long", "Over 3 months ago", 90, Infinity]];
const daysAway = u => Math.max(0, Math.round((new Date().setHours(0, 0, 0, 0) - new Date(u.last_active).setHours(0, 0, 0, 0)) / 864e5));
function awayText(u) {
  const d = daysAway(u), ago = (n, word) => `${n} ${word}${n === 1 ? "" : "s"} ago`;
  return d === 0 ? "today" : d === 1 ? "yesterday" : d < 7 ? ago(d, "day") : d < 30 ? ago(Math.floor(d / 7), "week") : d < 365 ? ago(Math.floor(d / 30), "month") : ago(Math.floor(d / 365), "year");
}
const waCard = u => `<article class="card acard wcard">
  <div class="top">${avatar(u)}<div><h2>${esc(u.name)}</h2><span class="state ${u.phone ? "on" : ""}">${u.phone ? "Ready to message" : "No number yet"}</span></div></div>
  <div class="reach"><span>${icon("call")}<span>${esc(u.phone || "Number not shared")}${u.phone ? ` <b class="wa-check ${u.phone_verified ? "yes" : ""}">${u.phone_verified ? "✓ Verified" : "Not verified"}</b>` : ""}</span></span><span>${icon("cal")}<span title="${esc(when(u.last_active))}">Last used ${awayText(u)}</span></span><span>${icon("bars")}${u.top_section ? "Mostly uses " + esc(u.top_section) : "Only opened the app"}</span></div>
  <button class="${u.phone ? "wa-send" : "edit"}" data-wa="${u.id}" aria-label="${u.phone ? "Send message to" : "Details for"} ${esc(u.name)}">${u.phone ? icon("chat") + "Send message" : "View details"}</button></article>`;
function renderWhatsApp() {
  if (!$("waPeople")) return;
  const ready = users.filter(u => u.phone).length;
  put("waStats", [["App Users", users.length, "", "blue", "group", "group"], ["Ready to Message", ready, "", "green", "user", "grow"],
    ["No Number Yet", users.length - ready, "", "orange", "user", "wave"], ["Active This Week", users.filter(u => u.active).length, "", "purple", "cal", "group"]].map(statCard).join(""));
  $("waHow").hidden = ready > 0;
  const found = users.filter(u => match(u, $("waSearch").value) && (!waShow || !!u.phone === (waShow === "yes")));
  const inGroup = ([, , from, to]) => found.filter(u => daysAway(u) >= from && daysAway(u) <= to);
  const focused = document.activeElement?.dataset.away;
  put("waAwayList", AWAY.map(g => `<button type="button" data-away="${g[0]}" aria-pressed="${g[0] === waAway}">${g[1]} <i>${inGroup(g).length}</i></button>`).join(""));
  if (focused != null) $("waAwayList").querySelector(`[data-away="${focused}"]`).focus();
  const list = inGroup(AWAY.find(g => g[0] === waAway)).sort((a, b) => !a.phone - !b.phone);
  put("waPeople", list.map(waCard).join("") || `<div class="card none">${icon("chat")}<h2>${users.length ? "No one matches" : "No app users yet"}</h2><p class="muted">${users.length ? "Try a different search or filter." : "People appear here when they open the mobile app."}</p></div>`);
}
on("waSearch", "input", renderWhatsApp);
on("waAway", "click", e => {
  const b = e.target.closest("button");
  if (b) { waAway = b.dataset.away; renderWhatsApp(); }
});
on("waFilter", "click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  waShow = b.dataset.show;
  for (const x of $("waFilter").children) x.setAttribute("aria-pressed", x === b);
  renderWhatsApp();
});
on("waPeople", "click", e => { const b = e.target.closest("[data-wa]"); if (b) openWhatsApp(users.find(u => u.id === +b.dataset.wa)); });
on("waClose", "click", () => $("waBox").close());
onSubmit("waForm", "waMsg", async f => {
  const r = await api(`/api/v1/admin/users/${waUser.id}/whatsapp`, { message: f.message });
  if (r.url) {
    say("waMsg", "WhatsApp opened in a new tab. Press send there. ", "ok");
    // Also a link, in case the browser blocked the new tab.
    $("waMsg").insertAdjacentHTML("beforeend", `<a href="${esc(r.url)}" target="_blank" rel="noopener">Open WhatsApp</a>`);
    open(r.url, "_blank", "noopener");
  } else { $("waText").value = ""; say("waMsg", "Message sent to WhatsApp.", "ok"); }
  loadWhatsApp("waPast", waUser.id);
  if ($("waHistory")) loadWhatsApp("waHistory", waUser.id);
});
const when = s => new Date(s).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const born = d => [d.name, [d.date_of_birth || d.dob, d.time_of_birth?.slice(0, 5)].filter(Boolean).join(" "), d.place_of_birth || d.place].filter(Boolean).join(", ");
function describe(d) {
  const lines = [];
  if (d.question) lines.push(`“${d.question}”`);
  if (d.boy || d.girl) lines.push([d.boy, d.girl].filter(Boolean).map(born).join("  and  "));
  if (born(d)) lines.push(born(d));
  if (d.birth_details) lines.push("For " + born(d.birth_details));
  const rest = Object.entries(d).filter(([k, v]) => typeof v !== "object" && !["question", "name", "date_of_birth", "dob", "time_of_birth", "place_of_birth", "place", "latitude", "longitude", "timezone", "ayanamsa", "custom_ayanamsa", "bhava_system", "days_in_year"].includes(k));
  if (rest.length) lines.push(rest.map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`).join(", "));
  return lines;
}
async function loadFeedback() {
  if (!$("feedback")) return;
  try {
    const list = await api("/api/v1/admin/feedback");
    put("feedback", list.map(f => `<article>${avatar(f)}<div><a href="/users/${f.user_id}">${esc(f.user)}</a><div>${esc(f.message)}</div></div><time datetime="${f.at}">${esc(when(f.at))}</time></article>`).join("") || '<p class="muted">No feedback yet.</p>');
  } catch (e) { put("feedback", `<p class="msg error">${esc(e.message)}</p>`); }
}
const canChart = d => ["date_of_birth", "time_of_birth", "latitude", "longitude", "timezone"].every(k => d[k] != null);
const feedEvents = {};
async function loadFeeds() { for (const box of document.querySelectorAll("[data-feed]")) await loadFeed(box); }
async function loadFeed(box, before) {
  const query = new URLSearchParams(box.dataset.feed);
  if ($("aFilter")?.value) query.set("section", $("aFilter").value);
  if (before) query.set("before", before);
  try {
    const { events, more } = await api("/api/v1/admin/activity?" + query);
    events.forEach(e => feedEvents[e.id] = e);
    const html = events.map(e => `<article>${avatar(e)}<div><a href="/users/${e.user_id}">${esc(e.user)}</a> ${e.kind === "app_open" ? "opened the app" : e.kind === "open" ? "opened " + esc(e.section) : `used ${esc(e.feature)} <span class="muted">in ${esc(e.section)}</span>`}${e.ok ? "" : ' <span class="bad">Failed</span>'}
      ${describe(e.details).map(l => `<div class="muted">${esc(l)}</div>`).join("")}${canChart(e.details) ? `<a href="/kundli-reports" data-chart="${e.id}">View kundli</a>` : ""}</div><time datetime="${e.at}">${esc(when(e.at))}</time></article>`).join("");
    box.querySelector(".more")?.remove();
    if (before) box.insertAdjacentHTML("beforeend", html); else box.innerHTML = html || '<p class="muted">Nothing yet.</p>';
    if (more) box.insertAdjacentHTML("beforeend", `<button class="more" data-before="${events.at(-1).id}">Show more</button>`);
  } catch (e) { box.innerHTML = `<p class="msg error">${esc(e.message)}</p>`; }
}
on("aDays", "change", loadAnalytics);
on("aFilter", "change", () => loadFeeds());
document.addEventListener("click", e => {
  const more = e.target.closest("[data-before]"), link = e.target.closest("[data-chart]");
  if (more) { more.disabled = true; loadFeed(more.closest("[data-feed]"), more.dataset.before); }
  if (link) {
    const { details: d, feature } = feedEvents[link.dataset.chart], date = String(d.date_of_birth).slice(0, 10);
    sessionStorage.setItem("lastBirth", JSON.stringify({ name: d.name || "Unnamed", date_of_birth: date, time_of_birth: d.time_of_birth, place_of_birth: d.place_of_birth || "Unknown place", latitude: d.latitude, longitude: d.longitude, timezone: d.timezone,
      // Keep the settings the person chose in the app, so both show the same chart.
      ...(feature === "Kundli" ? { ayanamsa: d.ayanamsa, custom_ayanamsa: d.custom_ayanamsa, bhava_system: d.bhava_system, days_in_year: d.days_in_year } : {}) }));
    if (PATH === "/kundli-reports") { e.preventDefault(); lastBirth = JSON.parse(sessionStorage.getItem("lastBirth")); restoreKundli(); scrollTo(0, 0); }
  }
});

/* ---------- Navigation ---------- */
on("burger", "click", () => {
  if (matchMedia("(max-width:820px)").matches) return $("panel").classList.toggle("open");
  localStorage.setItem("mini", $("panel").classList.toggle("mini") ? "1" : "");
});
if (localStorage.getItem("mini")) $("panel")?.classList.add("mini");

/* ---------- Menus ---------- */
function openMenu(btn, items) {
  const m = $("menu"), r = btn.getBoundingClientRect();
  m.replaceChildren(...items.map(([label, fn]) => { const b = document.createElement("button"); b.textContent = label; b.onclick = fn; return b; }));
  m.hidden = false;
  m.style.left = Math.max(8, Math.min(r.right, document.documentElement.clientWidth - 8) - m.offsetWidth) + scrollX + "px";
  m.style.top = (r.bottom + m.offsetHeight + 8 > innerHeight ? r.top - m.offsetHeight - 4 : r.bottom + 4) + scrollY + "px";
  m.firstChild.focus();
}
async function logout() {
  try { await api("/api/v1/admin/logout", {}); sessionStorage.clear(); location.href = "/login"; }
  catch (e) { $("loadMsg").textContent = "Couldn't log out: " + e.message; }
}
if ($("panel")) document.addEventListener("click", e => {
  $("menu").hidden = true;
  if (!e.target.closest(".search")) $("found").hidden = true;
  if (e.target.closest("[data-logout]")) return logout();
  if (e.target.closest("#me")) return openMenu($("me"), [["Refresh data", load], ["Settings", () => location.href = "/settings"], ["Log out", logout]]);
  const b = e.target.closest("[data-user].dots");
  if (b) {
    const u = users.find(u => u.id === +b.dataset.user);
    openMenu(b, [["View activity", () => location.href = "/users/" + u.id], ...(u.phone ? [["Send WhatsApp message", () => openWhatsApp(u)]] : [])]);
  }
});
if ($("panel")) document.addEventListener("keydown", e => { if (e.key === "Escape") { $("menu").hidden = $("found").hidden = true; $("panel").classList.remove("open"); } });
on("q", "input", () => {
  const q = $("q").value.trim().toLowerCase(), box = $("found");
  box.hidden = !q;
  const hits = [...users.filter(u => match(u, q)).slice(0, 5).map(u => [u.name, () => location.href = "/users/" + u.id]),
    ...PAGES.filter(([t]) => t.toLowerCase().includes(q)).map(([t, url]) => [t + " page", () => location.href = url])];
  box.replaceChildren(...hits.map(([label, fn]) => { const b = document.createElement("button"); b.textContent = label; b.onclick = () => { box.hidden = true; $("q").value = ""; fn(); }; return b; }));
  if (!hits.length) box.innerHTML = '<p class="muted">Nothing found.</p>';
});
on("q", "keydown", e => { if (e.key === "Enter") $("found").querySelector("button")?.click(); });
on("filter", "input", renderUsers);

onSubmit("aiForm", "aiMsg", async f => {
  const a = await api("/api/v1/ai-astro/chat", { question: f.question, birth_details: lastBirth });
  const list = (t, items) => items?.length ? `<h3>${t}</h3><ul>${items.map(i => `<li>${esc(i)}</li>`).join("")}</ul>` : "";
  $("aiOut").innerHTML = `<h2>${esc(a.question)}</h2><p>${esc(a.analysis)}</p>` + list("Astrological factors", a.astrological_factors) + list("Predictions", a.predictions) + list("Remedies", a.remedies);
});

/* ---------- Session ---------- */
onSubmit("notifyForm", "notifyMsg", async (f, form) => { const r = await api("/api/v1/admin/notifications/send", f); form.reset(); say("notifyMsg", r.message, "ok"); });
onSubmit("loginForm", "loginMsg", async f => { await api("/api/v1/admin/login", f); location.href = "/"; });

/* ---------- Page start ---------- */
if ($("aiChart")) $("aiChart").textContent = lastBirth ? `Uses the chart you generated for ${lastBirth.name}.` : "Uses the current planetary positions. Generate a Kundli first to ask about a person.";
if ($("system")) api("/health").then(h => put("system", facts([["Server", h.status], ["Version", h.version], ["Signed in as", "admin"]])), e => put("system", facts([["Server", e.message]])));
if ($("panel")) {
  $("today").textContent = new Date().toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  load();
  // Keep the live pages up to date while they are being looked at.
  if ($("aStats")) setInterval(() => { if (!document.hidden && scrollY < 200) load(); }, 30000);
}
