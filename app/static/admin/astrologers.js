/* Astrologers page. Shared helpers come from admin.js. */
const ASTRO_API = "/api/v1/admin/astrologers";
let astrologers = [], editing = null, photo = "";

const face = a => a.photo ? `<img class="av" src="${esc(a.photo)}" alt="">` : avatar({ id: a.id || 0, name: a.name || "?" });

function renderAstrologers() {
  const q = $("astroFind").value.trim().toLowerCase(), status = $("astroStatus").value;
  const list = astrologers.filter(a => (!status || a.active === (status === "on")) &&
    [a.name, a.phone, a.email, ...a.specialties, ...a.languages].join(" ").toLowerCase().includes(q));
  put("astroList", !astrologers.length ? '<p class="muted">No astrologers yet. Select "Add astrologer" to add the first one.</p>'
    : !list.length ? '<p class="muted">No astrologers match.</p>'
    : `<table class="people astro"><thead><tr><th>#</th><th>Name</th><th>Skills and languages</th><th>Experience</th><th>Price</th><th>Status</th><th>Actions</th></tr></thead><tbody>` + list.map((a, i) =>
      `<tr><td>${i + 1}</td><td><div class="cell">${face(a)}<div><b class="name">${esc(a.name)}</b><div class="muted">${esc(a.phone)}</div>${a.email ? `<div class="muted">${esc(a.email)}</div>` : ""}</div></div></td>
        <td>${esc(a.specialties.join(", "))}<div class="muted">${esc(a.languages.join(", "))}</div></td><td>${a.experience} year${a.experience === 1 ? "" : "s"}</td>
        <td>₹${num(a.price)}/min</td><td><span class="plan ${a.active ? "on" : "off"}">${a.active ? "Active" : "Hidden"}</span></td>
        <td><button class="dots" data-astro="${a.id}" aria-label="Actions for ${esc(a.name)}">•••</button></td></tr>`).join("") + "</tbody></table>");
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
on("astroStatus", "change", renderAstrologers);

onSubmit("astroForm", "astroMsg", async (f, form) => {
  const all = new FormData(form), was = editing;
  await api(ASTRO_API + (was ? "/" + was.id : ""), { ...f, active: !!f.active, photo, specialties: all.getAll("specialties"), languages: all.getAll("languages") }, was ? "PUT" : "POST");
  $("astroBox").close();
  say("astroDone", `${f.name.trim()} was ${was ? "updated" : "added"}.`, "ok");
  await loadAstrologers();
});

/* ---------- Row menu ---------- */
async function change(action, done) {
  try { await action(); say("astroDone", done, "ok"); await loadAstrologers(); }
  catch (e) { say("astroDone", e.message, "error"); }
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-astro]");
  if (!b) return;
  const a = astrologers.find(x => x.id === +b.dataset.astro);
  openMenu(b, [["Edit", () => openAstrologer(a)],
    [a.active ? "Hide" : "Make active", () => change(() => api(`${ASTRO_API}/${a.id}`, { ...a, active: !a.active }, "PUT"), `${a.name} is now ${a.active ? "hidden" : "active"}.`)],
    ["Delete", () => { if (confirm(`Delete ${a.name}? This can't be undone.`)) change(() => api(`${ASTRO_API}/${a.id}`, undefined, "DELETE"), `${a.name} was deleted.`); }]]);
});
loadAstrologers();
