/* Astrologers page. Shared helpers come from admin.js. */
const ASTRO_API = "/api/v1/admin/astrologers";
let astrologers = [], editing = null, photo = "", status = "";

const face = a => a.photo ? `<img class="av" src="${esc(a.photo)}" alt="">` : avatar({ id: a.id || 0, name: a.name || "?" });

const SHOWN = 4; // skills on a card before "+ more"
const chips = list => list.map(x => `<li>${esc(x)}</li>`).join("");
function skills(a) {
  const rest = a.specialties.slice(SHOWN);
  return `<ul class="tags">${chips(a.specialties.slice(0, SHOWN))}${rest.length ? `<li class="extra"><button type="button" data-more aria-label="Show ${rest.length} more skills">+${rest.length} more</button></li><template>${chips(rest)}</template>` : ""}</ul>`;
}
const card = a => `<article class="card acard${a.active ? "" : " dim"}">
  <div class="top">${face(a)}<div><h2>${esc(a.name)}</h2><span class="state ${a.active ? "on" : ""}">${a.active ? "Active" : "Hidden"}</span>${a.can_login ? "" : ` <span class="state">No app login</span>`}</div>
    <button class="dots" data-astro="${a.id}" aria-label="More actions for ${esc(a.name)}">•••</button></div>
  <dl class="nums"><div><dt>Experience</dt><dd>${a.experience} year${a.experience === 1 ? "" : "s"}</dd></div><div><dt>Price</dt><dd>₹${num(a.price)}<small>/min</small></dd></div></dl>
  <h3>Skills</h3>${skills(a)}
  <h3>Languages</h3><p>${esc(a.languages.join(", "))}</p>
  ${a.about ? `<p class="about muted">${esc(a.about)}</p>` : ""}
  <div class="reach"><a href="tel:${esc(a.phone)}">${icon("call")}${esc(a.phone)}</a>${a.email ? `<a href="mailto:${esc(a.email)}">${icon("mail")}${esc(a.email)}</a>` : ""}</div>
  <button class="edit" data-edit="${a.id}">Edit profile</button></article>`;
function renderAstrologers() {
  const q = $("astroFind").value.trim().toLowerCase(), active = astrologers.filter(a => a.active).length;
  const list = astrologers.filter(a => (!status || a.active === (status === "on")) &&
    [a.name, a.phone, a.email, ...a.specialties, ...a.languages].join(" ").toLowerCase().includes(q));
  const average = astrologers.length ? Math.round(astrologers.reduce((t, a) => t + a.price, 0) / astrologers.length) : null;
  put("astroStats", [["Astrologers", astrologers.length, "", "blue", "group", "group"], ["Active", active, "", "green", "user", "grow"],
    ["Hidden", astrologers.length - active, "", "orange", "user", "wave"], ["Average Price", average == null ? "–" : `₹${num(average)}/min`, "", "purple", "coins", "coins"]].map(statCard).join(""));
  put("astroList", list.map(card).join("") || `<div class="card none">${icon("star")}<h2>${astrologers.length ? "No astrologers match" : "No astrologers yet"}</h2><p class="muted">${astrologers.length ? "Try a different search or filter." : "Select \"Add astrologer\" to add the first one."}</p></div>`);
}
async function loadAstrologers() {
  try { astrologers = await api(ASTRO_API); renderAstrologers(); }
  catch (e) { put("astroList", `<p class="msg error">${esc(e.message)}</p>`); }
}

/* ---------- Add and edit form ---------- */
function showPhoto() {
  put("astroPhoto", face({ id: editing?.id, name: $("astroForm").elements.name.value.trim(), photo }));
  $("astroNoPhoto").hidden = !photo;
}
function openAstrologer(a = null) {
  const form = $("astroForm"), f = form.elements;
  form.reset();
  editing = a; photo = a?.photo || "";
  $("astroTitle").textContent = a ? "Edit astrologer" : "Add astrologer";
  if (a) {
    for (const k of ["name", "phone", "email", "experience", "price", "about"]) f[k].value = a[k];
    f.active.value = a.active ? "1" : "";
    for (const k of ["specialties", "languages"]) f[k].forEach(box => box.checked = a[k].includes(box.value));
  }
  // Saved passwords can't be shown, only replaced.
  f.password.required = !a;
  f.password.placeholder = !a ? "At least 8 characters" : a.can_login ? "Leave blank to keep the current one" : "Set one to allow app login";
  say("astroMsg", ""); say("astroDone", "");
  showPhoto();
  $("astroBox").showModal();
  form.scrollTop = 0;
}
// Crop to a square and shrink, so phone photos stay small.
async function shrink(file) {
  const img = await createImageBitmap(file).catch(() => { throw new Error("That file isn't an image this browser can open."); });
  const side = Math.min(img.width, img.height), c = document.createElement("canvas"), g = c.getContext("2d");
  c.width = c.height = 320;
  g.fillStyle = "#fff"; g.fillRect(0, 0, 320, 320);
  g.drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, 320, 320);
  return c.toDataURL("image/jpeg", .85);
}
on("astroFile", "change", async e => {
  const file = e.target.files[0], person = editing;
  if (!file) return;
  say("astroMsg", "");
  try {
    const small = await shrink(file);
    if ($("astroBox").open && editing === person) { photo = small; showPhoto(); }
  } catch (err) { say("astroMsg", err.message, "error"); }
  e.target.value = "";
});
on("astroNoPhoto", "click", () => { photo = ""; showPhoto(); });
$("astroForm").elements.name.addEventListener("input", showPhoto);
on("astroAdd", "click", () => openAstrologer());
on("astroCancel", "click", () => $("astroBox").close());
on("astroFind", "input", renderAstrologers);
on("astroStatus", "click", e => {
  const b = e.target.closest("[data-status]");
  if (!b) return;
  status = b.dataset.status;
  document.querySelectorAll("[data-status]").forEach(x => x.setAttribute("aria-pressed", x === b));
  renderAstrologers();
});

onSubmit("astroForm", "astroMsg", async (f, form) => {
  const all = new FormData(form), was = editing;
  await api(ASTRO_API + (was ? "/" + was.id : ""), { ...f, active: !!f.active, photo, specialties: all.getAll("specialties"), languages: all.getAll("languages") }, was ? "PUT" : "POST");
  $("astroBox").close();
  say("astroDone", `${f.name.trim()} was ${was ? "updated" : "added"}.`, "ok");
  await loadAstrologers();
});

/* ---------- Card actions ---------- */
async function change(action, done) {
  try { await action(); say("astroDone", done, "ok"); await loadAstrologers(); }
  catch (e) { say("astroDone", e.message, "error"); }
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-astro]"), edit = e.target.closest("[data-edit]"), more = e.target.closest("[data-more]");
  const find = id => astrologers.find(x => x.id === +id);
  if (more) more.closest(".tags").append(more.closest(".tags").querySelector("template").content), more.parentElement.remove();
  if (edit) openAstrologer(find(edit.dataset.edit));
  if (!b) return;
  const a = find(b.dataset.astro);
  openMenu(b, [[a.active ? "Hide" : "Make active", () => change(() => api(`${ASTRO_API}/${a.id}`, { ...a, active: !a.active }, "PUT"), `${a.name} is now ${a.active ? "hidden" : "active"}.`)],
    ["Delete", () => { if (confirm(`Delete ${a.name}? This can't be undone.`)) change(() => api(`${ASTRO_API}/${a.id}`, undefined, "DELETE"), `${a.name} was deleted.`); }]]);
});
loadAstrologers();
