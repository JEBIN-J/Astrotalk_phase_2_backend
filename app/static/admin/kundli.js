/* Kundli Reports page: the full birth chart report, one tab per section of the mobile app.
   Uses the helpers in admin.js (api, esc, num, facts, say, places, lastBirth...). */

/* ---------- Form ---------- */
let placeTimer;
async function findPlaces(q) { places = (await api("/api/v1/places/search?query=" + encodeURIComponent(q))).results || []; }
$("kForm").elements.place.addEventListener("input", e => {
  const q = e.target.value.trim();
  clearTimeout(placeTimer);
  if (q.length < 3 || places.some(p => p.formatted_name === q)) return;
  placeTimer = setTimeout(async () => {
    try { await findPlaces(q); put("places", places.map(p => `<option value="${esc(p.formatted_name)}">`).join("")); } catch { /* submitting reports the error */ }
  }, 300);
});
onSubmit("kForm", "kMsg", async f => {
  let p = places.find(p => p.formatted_name === f.place);
  if (!p) { await findPlaces(f.place); p = places[0]; }
  if (!p) throw new Error("Place not found. Try a nearby city.");
  $("kForm").elements.place.value = p.formatted_name;
  const birth = { name: f.name, date_of_birth: f.date_of_birth, time_of_birth: f.time_of_birth, place_of_birth: p.formatted_name, latitude: p.latitude, longitude: p.longitude, timezone: p.timezone };
  await showKundli(birth);
  lastBirth = birth;
  sessionStorage.setItem("lastBirth", JSON.stringify(birth));
});
// Coming back to this page, or picking a chart from the list, shows that chart.
function restoreKundli() {
  const f = $("kForm").elements;
  for (const n of ["name", "date_of_birth", "time_of_birth"]) f[n].value = lastBirth[n];
  f.place.value = lastBirth.place_of_birth;
  places = [{ ...lastBirth, formatted_name: lastBirth.place_of_birth }];
  say("kMsg", "");
  showKundli(lastBirth).catch(e => say("kMsg", e.message, "error"));
}

/* ---------- Building blocks ---------- */
const SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"];
const PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"];
const show = v => v == null || v === "" || (Array.isArray(v) && !v.length) ? "–" : v === true ? "Yes" : v === false ? "No" : Array.isArray(v) ? v.join(", ") : v;
const html = h => ({ h });
const pill = (text, cls = "off") => html(`<span class="plan ${cls}">${esc(text)}</span>`);
// Table from rows and [heading, key or function] columns.
function table(rows, cols, cls = "") {
  if (!rows?.length) return '<p class="muted">Nothing to show for this chart.</p>';
  return `<div class="scroll"><table class="data ${cls}"><thead><tr>${cols.map(([t]) => `<th>${esc(t)}</th>`).join("")}</tr></thead><tbody>` +
    rows.map(r => `<tr>${cols.map(([, k]) => { const v = typeof k === "function" ? k(r) : r[k]; return `<td>${v?.h ?? esc(show(v))}</td>`; }).join("")}</tr>`).join("") + "</tbody></table></div>";
}
const block = (title, body, note = "") => `<section class="block"><h3>${esc(title)}</h3>${note ? `<p class="muted">${esc(note)}</p>` : ""}${body}</section>`;
const cols2 = (...items) => `<div class="half">${items.join("")}</div>`;
const list = rows => `<dl class="facts">${facts(rows.map(([k, v]) => [k, show(v)]))}</dl>`;
const picker = (key, label, options, value) => `<label class="pick">${esc(label)}<select data-set="${key}">${options.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(value) ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`;
const plain = p => p.planet_name_simple || p.planet || p.name || p.display_name;
const flags = p => [(p.is_retrograde || p.retrograde) && "Retrograde", p.is_combust && "Combust", p.navamsha?.is_vargottama && "Vargottama"].filter(Boolean).join(", ");
const deg = p => String(p.degree_formatted || p.degree || "").replace(/\.\d+/, "");

/* ---------- Charts ---------- */
// Centres of the 12 houses in a North Indian chart, starting from the Lagna.
const HOUSES = [[50, 25], [25, 9.5], [9.5, 25], [25, 50], [9.5, 75], [25, 90.5], [50, 75], [75, 90.5], [90.5, 75], [75, 50], [90.5, 25], [75, 9.5]];
// Cell of each sign in a South Indian chart, from Aries.
const CELLS = [[1, 0], [2, 0], [3, 0], [3, 1], [3, 2], [3, 3], [2, 3], [1, 3], [0, 3], [0, 2], [0, 1], [0, 0]];
// items: [{ text, house, retro }]
function drawChart(lagna, items, title) {
  const south = R.style === "south";
  const cells = Array.from({ length: 12 }, (_, i) => {
    const sign = (lagna + i - 1) % 12, mine = items.filter(p => p.house === i + 1), per = mine.length > (south ? 4 : [0, 3, 6, 9].includes(i) ? 5 : 3) ? 2 : 1, rows = [];
    for (let j = 0; j < mine.length; j += per) rows.push(mine.slice(j, j + per));
    const [x, y] = south ? [CELLS[sign][0] * 25 + 12.5, CELLS[sign][1] * 25 + 12.5] : HOUSES[i], top = y - rows.length * 1.75 + .4;
    return `<text class="sg" x="${x}" y="${top}">${south ? SIGNS[sign].slice(0, 3) + (i ? "" : " · Lagna") : sign + 1}</text>` + rows.map((r, j) =>
      `<text x="${x}" y="${top + 3.6 * (j + 1)}"${per === 2 ? ' class="tight"' : ""}>${r.map(p => `<tspan${p.retro ? ' class="retro"' : ""}>${esc(p.text)}</tspan>`).join("  ")}</text>`).join("");
  });
  const lines = south ? "M0 0H100V100H0ZM25 0V100M75 0V100M0 25H100M0 75H100M50 0V25M50 75V100M0 50H25M75 50H100" : "M0 0H100V100H0ZM0 0 100 100M100 0 0 100M50 0 100 50 50 100 0 50Z";
  return `<figure class="kchart"><figcaption>${esc(title)}</figcaption><svg viewBox="-1 -1 102 102" role="img" aria-label="${esc(title)} chart"><path d="${lines}" fill="#fffaf0" stroke="#c98a12" stroke-width=".5"/>${cells.join("")}</svg></figure>`;
}
const isLagna = p => ["Ascendant", "Lagna"].includes(plain(p));
const chartItem = (p, house) => ({ text: `${isLagna(p) ? "As" : plain(p).slice(0, 2)}${p.is_retrograde || p.retrograde ? "(R)" : ""} ${deg(p).slice(0, 2).replace(/\D/g, "")}°`, house, retro: p.is_retrograde || p.retrograde });
const signChart = (planets, lagna, title) => drawChart(lagna, planets.map(p => chartItem(p, (p.sign_index - lagna + 12) % 12 + 1)), title);

/* ---------- Dasha trees ---------- */
// level: [name(d), start(d), end(d), children(d)]
function dashaTree(rows, get, depth = 0) {
  return rows.map(d => {
    const [name, start, end, kids] = get(d), now = d.is_active || d.is_current;
    const line = `<b>${esc(name)}</b><span class="muted">${esc(start)} to ${esc(end)}</span>${now ? '<span class="plan on">Now</span>' : ""}`;
    return kids?.length ? `<details class="dasha"${now && !depth ? " open" : ""}><summary>${line}</summary>${dashaTree(kids, get, depth + 1)}</details>` : `<div class="dasha leaf">${line}</div>`;
  }).join("");
}

/* ---------- Tabs ---------- */
const POINT_COLS = [["Sign", "sign"], ["Degree", deg], ["House", p => p.house ?? p.house_number], ["Nakshatra", "nakshatra"], ["Pada", "pada"], ["Star lord", "nakshatra_lord"]];
const TABS = {
  chart: ["Charts", k => {
    const vargas = Object.values(k.divisional_charts).sort((a, b) => a.code.slice(2) - b.code.slice(2)), v = k.divisional_charts[R.varga] || vargas[0];
    const nav = k.divisional_charts["D-9"], bhava = k.bhava_chalit;
    return `<div class="picks">${picker("varga", "Divisional chart", vargas.map(d => [d.code, `${d.name} (${d.code})`]), v.code)}${picker("style", "Chart style", [["north", "North Indian"], ["south", "South Indian"]], R.style)}</div>
      <div class="charts">${signChart(v.planets, v.ascendant_sign_index, `${v.name} (${v.code})`)}
        ${v.code === "D-9" ? "" : signChart(nav.planets, nav.ascendant_sign_index, "Navamsa (D-9)")}
        ${drawChart(k.ascendant_sign_index, bhava.planets.map(p => chartItem(p, p.bhava_house)), "Bhava Chalit")}</div>` +
      block(`${v.name} (${v.code}) planets`, table(v.planets, [["Planet", plain], ...POINT_COLS, ["Sub lord", "sl"], ["Sub-sub lord", "ssl"], ["State", flags]]), v.description) +
      block(`${v.name} (${v.code}) upagrahas`, table(v.upagrahas, [["Upagraha", plain], ...POINT_COLS])) +
      block(`${v.name} (${v.code}) arudha padas`, table(v.arudha_padas, [["Pada", "code"], ["Name", "name"], ...POINT_COLS])) +
      block(`${v.name} (${v.code}) special lagnas`, table(v.special_lagnas, [["Lagna", plain], ...POINT_COLS]));
  }],
  planets: ["Planets", k =>
    block("Planet positions", table(k.planets, [["Planet", "display_name"], ["Sign", "sign"], ["Degree", "degree_formatted"], ["House", "house"], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["Sign lord", "sign_lord"], ["Star lord", "nakshatra_lord"], ["Sub lord", p => p.kp_lords?.sub_lord], ["Navamsa", p => p.navamsha?.navamsha_sign], ["Dignity", p => p.display_name === "Lagna" ? "" : p.dignity], ["State", flags], ["Speed/day", p => p.speed_deg_per_day ? p.speed_deg_per_day.toFixed(3) + "°" : ""]])) +
    block("Chara karakas", table(k.chara_karakas, [["Karaka", p => `${p.karaka_name} (${p.karaka_code})`], ["Planet", "planet"], ["Sign", "sign"], ["Degree", "degree_in_sign"], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["Shows", "significance"]])) +
    block("Upagrahas", table(k.upagrahas, [["Upagraha", "name"], ...POINT_COLS])) +
    block("Arudha padas", table(k.arudha_padas, [["Pada", "code"], ["Name", "name"], ...POINT_COLS, ["Shows", "significance"]], "wrap")) +
    block("Special lagnas", table(k.special_lagnas, [["Lagna", "name"], ["Sign", "sign"], ["Degree", "degree_formatted"], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["Shows", "significance"], ["Reading", "prediction"]], "wrap"))],
  houses: ["Houses", k =>
    block("Houses", table(k.houses, [["House", "house_number"], ["Sign", "sign"], ["Lord", "sign_lord"], ["Planets", "planets_present"]])) +
    block("Bhava Chalit cusps", table(k.bhava_chalit.cusps, [["House", "house_number"], ["Starts", c => `${c.start_sign} ${c.start_formatted}`], ["Cusp", c => `${c.sign} ${c.cusp_midpoint_formatted}`], ["Ends", c => `${c.end_sign} ${c.end_formatted}`], ["Cusp nakshatra", c => `${c.nakshatra}, pada ${c.pada}`], ["Sign lord", "sign_lord"], ["Star lord", "star_lord"], ["Sub lord", "sub_lord"], ["Sub-sub lord", "sub_sub_lord"]]), k.bhava_chalit.house_system) +
    block("Planets by bhava", table(k.bhava_chalit.planets, [["Planet", "planet"], ["Bhava", "bhava_house"], ["Sign", "sign"], ["Degree", "degree_formatted"], ["State", flags]]))],
  dasha: ["Dasha", k => {
    const c = k.current_running_dasha || {}, b = k.vimshottari_full_payload?.balance || {};
    return cols2(block("Running now", list([["Mahadasha", c.mahadasha], ["Antardasha", c.antardasha], ["Pratyantardasha", c.pratyantardasha], ["Sookshma", c.sookshma], ["Prana", c.prana]])),
      block("Balance at birth", list([["Starting lord", b.starting_lord], ["Balance", b.balance_years == null ? null : `${b.balance_years.toFixed(2)} of ${b.full_years} years`], ["Moon nakshatra", `${k.nakshatra}, pada ${k.nakshatra_pada}`], ["Nakshatra lord", k.nakshatra_lord]]))) +
      block("Vimshottari dasha", dashaTree(k.vimshottari_dasha_timeline, d => [d.lord, d.start_date, d.end_date, d.antardashas || d.pratyantardashas]), "Open a period to see its antardashas and pratyantardashas.");
  }],
  ashtak: ["Ashtakavarga", k => {
    const a = k.ashtakvarga[R.avVarga] || k.ashtakvarga["D-1"], codes = Object.keys(k.ashtakvarga).sort((x, y) => x.slice(2) - y.slice(2));
    const [bav, sav] = { raw: [a.bav_matrix, a.sav_points], trikona: [a.bav_trikona, a.sav_trikona], ekadhipatya: [a.bav_ekadhipatya, a.sav_ekadhipatya] }[R.avStage];
    const sum = r => r.reduce((x, y) => x + y, 0), rows = [...PLANETS, "Lagna"].filter(p => bav[p]).map(p => ({ p, v: bav[p] }));
    const signs = SIGNS.map((s, i) => [s.slice(0, 3), r => r.v[i]]);
    return `<div class="picks">${picker("avVarga", "Chart", codes.map(c => [c, `${k.divisional_charts[c]?.name || ""} (${c})`]), R.avVarga)}${picker("avStage", "Points", [["raw", "Original"], ["trikona", "After Trikona Shodhana"], ["ekadhipatya", "After Ekadhipatya Shodhana"]], R.avStage)}</div>` +
      block("Points by sign", table([...rows, { p: "Sarvashtakavarga", v: sav }], [["Planet", "p"], ...signs, ["Total", r => sum(r.v)]], "grid")) +
      cols2(block("Strength by house", table(a.houses, [["House", "house_number"], ["Sign", "sign_name"], ["Points", "points"], ["Result", h => pill(h.is_benefic ? "Favourable" : "Below ideal", h.is_benefic ? "on" : "off")]]), `${a.ideal_threshold} points or more is favourable. Average ${a.average_points}, total ${a.total_sav_points}.`),
        block("Shodhya Pinda", table(Object.entries(a.shodhya_pinda || {}), [["Planet", r => r[0]], ["Pinda", r => r[1]]])));
  }],
  strength: ["Strength", k => {
    const parts = [["Uchcha", "uchcha"], ["Saptavargaja", "saptavargaja"], ["Oja-Yugma", "oja_yugma"], ["Kendradi", "kendradi"], ["Drekkana", "drekkana"], ["Natonnata", "natonnata"], ["Paksha", "paksha"], ["Tribhaga", "tribhaga"], ["Abda", "abda"], ["Maasa", "maasa"], ["Vaara", "vaara"], ["Hora", "hora"], ["Ayana", "ayana"], ["Yuddha", "yuddha"]];
    const varga = [["Planet", "planet"], ["Shadvarga", "shad_varga"], ["Saptavarga", "sapta_varga"], ["Dasavarga", "dasa_varga"], ["Shodasavarga", "shodasa_varga"]];
    return block("Shadbala", table(k.shadbala, [["Rank", "rank"], ["Planet", "planet"], ["Sthana", "sthana_bala"], ["Dig", "dig_bala"], ["Kala", "kala_bala"], ["Chesta", "chesta_bala"], ["Naisargika", "naisargika_bala"], ["Drik", "drik_bala"], ["Virupas", "total_virupas"], ["Rupas", "total_rupas"], ["Needed", "required_rupas"], ["Strength", p => pill(p.strength_percent + "%", p.is_strong ? "on" : "off")], ["Ishta", "ishta_phala"], ["Kashta", "kashta_phala"]])) +
      block("How Sthana and Kala Bala are made up", table(k.shadbala, [["Planet", "planet"], ...parts], "tight")) +
      block("Bhava Bala", table(k.bhava_bala, [["House", "house"], ["Sign", "sign"], ["Lord", "adhipati"], ["Lord's strength", "adhipati_bala"], ["Dig", "dig_bala"], ["Drik", "drig_bala"], ["Rupas", "rupas"], ["Rank", "rank"]])) +
      cols2(block("Vimsopaka Bala (Rashi)", table(k.vimsopaka?.rashi, varga)), block("Vimsopaka Bala (respective)", table(k.vimsopaka?.respective, varga)));
  }],
  yogas: ["Yogas", k => block("Yogas in this chart", k.vedic_yogas?.length ? k.vedic_yogas.map(y => `<div class="note"><b>${esc(y.name)}</b> <span class="muted">${esc(y.category)}, house ${esc(y.house)}, ${esc(show(y.planets))}</span><p>${esc(y.description)}</p></div>`).join("") : '<p class="muted">No yogas found.</p>') +
    block("Summary", (k.summary_insights || []).map(i => `<div class="note"><b>${esc(i.title)}</b><p>${esc(i.desc)}</p></div>`).join(""))],
  panchang: ["Panchang", k => {
    const p = k.panchanga, limb = (t, x) => ({ t, name: x.name, pada: x.pada, timing: x.timing, nature: x.deity_or_nature });
    const times = [p.abhijit_muhurta, p.amrita_kala, p.rahu_kaal, p.yamaganda, p.gulika_kaal, p.dur_muhurta, p.varjyam].filter(x => x?.start_time);
    return block("Five limbs", table([limb("Tithi", p.tithi), limb("Nakshatra", p.nakshatra), limb("Yoga", p.yoga), limb("Karana", p.karana), { t: "Vaara", name: p.vaara }], [["Limb", "t"], ["Name", r => r.pada ? `${r.name}, pada ${r.pada}` : r.name], ["Until", r => (r.timing || "").replace(/^Up to /, "")], ["Nature", "nature"]]), p.formatted_date) +
      cols2(block("Sun and Moon", list([["Sunrise", p.sunrise], ["Sunset", p.sunset], ["Vedic sunrise", p.vedic_sunrise], ["Vedic sunset", p.vedic_sunset], ["Moonrise", p.moonrise], ["Moonset", p.moonset], ["Day length", p.day_duration], ["Night length", p.night_duration], ["Sun sign", p.sun_sign], ["Moon sign", p.moon_sign]])),
        block("Calendar", list([["Paksha", p.paksha], ["Month (Amanta)", p.chandra_maasa_amanta], ["Month (Purnimanta)", p.chandra_maasa_purnimanta], ["Shaka year", p.samvatsara_shaka], ["Vikram year", p.samvatsara_vikram], ["Ritu", p.vedic_ritu], ["Drik ritu", p.drika_ritu], ["Ayana", p.vedic_ayana], ["Drik ayana", p.drika_ayana], ["Sidereal time", p.sidereal_time]]))) +
      block("Muhurtas", table(times, [["Muhurta", "name"], ["Time", m => m.all_slots?.length ? m.all_slots : `${m.start_time} - ${m.end_time}`], ["Type", m => pill(m.is_auspicious ? "Auspicious" : "Avoid", m.is_auspicious ? "on" : "off")], ["About", "description"]], "wrap"));
  }],
  kp: ["KP System", k => {
    const step = n => [["Planet", "Star lord", "Sub lord", "Star lord of sub"][n - 1], r => r[`step_${n}`] && `${r[`step_${n}`].entity} (in ${show(r[`step_${n}`].occupied)}, rules ${show(r[`step_${n}`].owned)})`];
    const rulers = r => table(r, [["Role", "role"], ["Planet", "planet"]]);
    return `<div class="picks">${picker("style", "Chart style", [["north", "North Indian"], ["south", "South Indian"]], R.style)}</div>
      <div class="charts">${signChart(k.planets, k.ascendant.sign_index, "KP Rashi")}${drawChart(k.ascendant.sign_index, k.planets.map(p => chartItem(p, p.house)), "KP Bhava (cuspal)")}</div>` +
      block("Planets", table(k.planets, [["Planet", "display_name"], ["Sign", "sign"], ["Degree", deg], ["House", "house"], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["Sign lord", "rashi_lord"], ["Star lord", "nakshatra_lord"], ["Sub lord", "sub_lord"], ["Sub-sub lord", "sub_sub_lord"], ["State", flags]]), k.ayanamsa_formatted || k.ayanamsa_name) +
      block("Cusps", table(k.bhava_cusps, [["Cusp", "house"], ["Sign", "sign"], ["Degree", deg], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["Sign lord", "rashi_lord"], ["Star lord", "nakshatra_lord"], ["Sub lord", "sub_lord"], ["Sub-sub lord", "sub_sub_lord"], ["Planets inside", "occupants"]])) +
      cols2(block("Ruling planets at birth", rulers(k.chart_ruling_planets)), block("Ruling planets now", rulers(k.current_ruling_planets))) +
      block("House significators", table(k.significators.house_significators, [["House", "house"], ["Level 1", "level_1"], ["Level 2", "level_2"], ["Level 3", "level_3"], ["Level 4", "level_4"]], "wrap")) +
      block("Planet significators", table(k.significators.planet_significators, [["Planet", "planet"], ["Level A", "level_a"], ["Level B", "level_b"], ["Level C", "level_c"], ["Level D", "level_d"], ["All houses", "all_significators"]])) +
      block("4-Step: planets", table(k.four_step.planets, [["Subject", "subject"], step(1), step(2), step(3), step(4), ["Flow", "flow"]], "wrap")) +
      block("4-Step: cusps", table(k.four_step.cusps, [["Subject", "subject"], ["Sign lord", step(1)[1]], step(2), step(3), step(4), ["Flow", "flow"]], "wrap")) +
      block("Nakshatra Nadi", table(k.nakshatra_nadi, [["Planet", "planet"], ["House", "house"], ["Star lord", r => `${r.nl} (${show(r.nl_houses)})`], ["Sub lord", r => `${r.sl} (${show(r.sl_houses)})`], ["Sub-sub lord", r => `${r.ssl} (${show(r.ssl_houses)})`], ["Links", r => (r.nadi_links || []).map(l => `${l.type}: ${l.nature}`).join("; ")], ["Script", "nadi_script"]], "wrap")) +
      more("Planet to planet aspects", table(k.aspects.planet_aspects, [["From", "planet_1"], ["To", "planet_2"], ["Aspect", "aspect_name"], ["Angle", "actual_angle"], ["Orb", "orb"], ["Motion", a => a.is_applying ? "Applying" : "Separating"], ["Strength", "strength"]])) +
      more("Planet to cusp aspects", table(k.aspects.cusp_aspects, [["Planet", "planet"], ["Cusp", "cusp_house"], ["Aspect", "aspect_name"], ["Angle", "actual_angle"], ["Orb", "orb"]])) +
      block("KP Vimshottari dasha", dashaTree(k.dashas.mahadashas, d => [d.planet, d.start, d.end, d.antardashas || d.pratyantardashas]), `Balance at birth: ${show(k.dashas.balance_formatted)}`);
  }, "horoscope/kp"],
  lalkitab: ["Lal Kitab", k => {
    const y = k.varshphals?.[R.lkYear] || k.varshphal, d = k.dasha_35_years, now = d.current_dasha || {};
    const teva = (planets, title) => drawChart(1, planets.map(p => chartItem({ ...p, degree: p.longitude_formatted || p.degree }, p.house)), title);
    const reading = ps => ps.map(p => { const i = p.interpretation || {}, ul = (t, x) => x?.length ? `<h4>${t}</h4><ul>${x.map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : "";
      return `<details class="dasha"><summary><b>${esc(p.planet)}</b><span class="muted">House ${esc(p.house)}, ${esc(show(p.dignity))}</span></summary><div class="reading">${ul("Good effects", i.pos)}${ul("Difficult effects", i.neg)}${ul("Remedies", i.rem)}${list([["Career", i.career], ["Finance", i.finance], ["Family", i.family]])}</div></details>`; }).join("");
    const planets = ps => table(ps, [["Planet", "planet"], ["House", "house"], ["Natal house", p => p.natal_house ?? p.house], ["Dignity", "dignity"], ["Pakka Ghar", "is_pakka_ghar"], ["State", flags]]);
    return `<div class="picks">${picker("lkYear", "Varshphal year", (k.available_varshphal_years || []).map(a => [a.year, `${a.year} (age ${a.age})`]), y.target_year)}${picker("style", "Chart style", [["north", "North Indian"], ["south", "South Indian"]], R.style)}</div>
      <div class="charts">${teva(k.planets, "Teva (birth)")}${teva(y.planets, `Varshphal ${y.target_year}`)}</div>` +
      cols2(block("Birth planets", planets(k.planets)), block(`Varshphal ${y.target_year} planets`, planets(y.planets), `${y.start_date} to ${y.end_date}. Year lord: ${y.year_lord}.`)) +
      block("Houses", table(k.houses, [["House", "house_number"], ["Meaning", "meaning"], ["At birth", "planets_present"], [`In ${y.target_year}`, h => y.houses.find(x => x.house_number === h.house_number)?.planets_present]], "wrap")) +
      block("Birth chart readings and remedies", reading(k.planets)) + block(`Varshphal ${y.target_year} readings and remedies`, reading(y.planets)) +
      block(`Month by month, ${y.target_year}`, table(y.monthly_timeline, [["Month", m => `${m.start_date} to ${m.end_date}`], ["House", "house"], ["Planets", "planets_active"], ["Area", "significance"], ["", m => m.is_current ? pill("Now", "on") : " "]], "wrap")) +
      block("35-year dasha", d.cycles.map(c => `<h4>${esc(c.cycle_name)}</h4>${dashaTree(c.mahadashas, m => [m.planet, m.start_date, m.end_date, m.antardashas])}`).join(""), now.mahadasha_planet ? `Running: ${now.mahadasha_planet} / ${now.antardasha_planet}` : "");
  }, "horoscope/lal-kitab"],
  bnn: ["BNN", k => {
    const h = k.progression_hierarchy, who = ["jupiter", "saturn", "rahu", "ketu"].filter(p => h[p]), cap = s => s[0].toUpperCase() + s.slice(1);
    const lagna = k.overview.ascendant_sign_index;
    const active = who.flatMap(p => ["major", "minor", "micro"].map(l => ({ p: cap(p), l: cap(l), ...h[p]["active_" + l] })));
    return `<div class="picks">${picker("style", "Chart style", [["north", "North Indian"], ["south", "South Indian"]], R.style)}</div><div class="charts">${signChart(k.natal_planets, lagna, "BNN birth chart")}</div>` +
      block("Birth planets", table(k.natal_planets, [["Planet", "planet"], ["Karaka", "karaka"], ["Sign", "sign"], ["Degree", "degree"], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["State", flags]])) +
      block("Life events", table(k.events, [["Event", "event"], ["Karakas", "karakas"], ["Strength", e => e.strength + "%"], ["Status", e => pill(e.status, /active/i.test(e.status) && !/inactive/i.test(e.status) ? "on" : "off")], ["Birth link", "natal_connection"], ["Progression", "progression_detail"], ["Transit", "transit_detail"]], "wrap")) +
      block("Trine groups", table(k.trine_groups, [["Group", "group"], ["Signs", "signs"], ["Planets", "planets"], ["Strength", g => g.strength + "%"]])) +
      block("Planet relationships", table(k.relationships, [["Planets", r => `${r.planet_a} and ${r.planet_b}`], ["Type", "relationship_type"], ["Signs", r => `${r.sign_a}, ${r.sign_b}`], ["Strength", r => r.strength_percentage + "%"], ["Meaning", "meaning"]], "wrap")) +
      block("Chains", table(k.chains, [["From", "base_planet"], ["Chain", c => c.chain.slice(1).map(x => `${x.planet} (${x.reason})`).join(" → ")]], "wrap")) +
      block("Progressions running now", table(active, [["Planet", "p"], ["Level", "l"], ["Sign", "sign"], ["From", "start_date"], ["To", "end_date"]])) +
      who.map(p => more(`${cap(p)} progression timeline`, table(h[p].timeline, [["No.", "progression_number"], ["Sign", "sign_name"], ["Age", t => `${t.age_start} to ${t.age_end}`], ["From", "start_date"], ["To", "end_date"], ["Rule", "rule_detail"], ["", t => t.is_current ? pill("Now", "on") : " "]], "wrap"))).join("") +
      more("Transit activations now", table(k.transit_activations, [["Transit planet", "transit_planet"], ["Sign", "transit_sign"], ["Birth planet", "natal_planet"], ["Relationship", "relationship"], ["Strength", t => t.strength + "%"], ["Status", "activation_status"]])) +
      more("Karakatwas", table(k.karakatwas, [["Planet", "planet"], ["Signifies", "significations"]], "wrap"));
  }, "horoscope/bnn"],
  jaimini: ["Jaimini", k => {
    const o = k.overview, c = k.current_period || {}, levels = [["Mahadasha", c.mahadasha], ["Antardasha", c.antardasha], ["Pratyantardasha", c.pratyantardasha], ["Sukshma", c.sukshma_dasha], ["Prana", c.prana_dasha]].filter(([, x]) => x).map(([l, x]) => ({ l, ...x }));
    return cols2(block("Overview", list([["Atmakaraka", o.atmakaraka], ["Amatyakaraka", o.amatyakaraka], ["Darakaraka", o.darakaraka], ["Karakamsha", o.karakamsha], ["Arudha Lagna", o.arudha_lagna], ["Upapada", o.upapada], ["Navamsa Lagna", o.navamsa_lagna], ["Dasha sign", o.current_dasha_sign]])),
        block("Chara dasha now", table(levels, [["Level", "l"], ["Sign", "sign"], ["From", x => x.start_date.slice(0, 16)], ["To", x => x.end_date.slice(0, 16)]]))) +
      block("Chara karakas", table(k.chara_karakas, [["Karaka", x => `${x.karaka_name} (${x.karaka_code})`], ["Planet", "planet"], ["Sign", "sign"], ["Degree", "actual_degree"], ["Navamsa", "navamsa_sign"], ["Meaning", "meaning"]], "wrap")) +
      block("Yogas", table(k.jaimini_yogas, [["Yoga", "yoga"], ["Planets", "planets"], ["Rule", "rule"], ["Seen in", "evidence"], ["Status", y => pill(y.status, y.status === "Formed" ? "on" : "off")]], "wrap")) +
      block("Karakamsha", table(k.karakamsha_analysis, [["House", "house"], ["Sign", "sign"], ["Lord", "lord"], ["Planets", "planets"], ["Aspected by", "rashi_drishti_received_from"]])) +
      block("Rashi Drishti", table(k.rashi_drishti, [["Sign", "sign"], ["Planets", "planets_in_sign"], ["Aspects", "aspects"]])) +
      block("Argala on Arudha Lagna", table(k.argala_on_al, [["Argala", "type"], ["From", a => `${a.argala_sign} (house ${a.argala_house})`], ["Planets", "argala_planets"], ["Blocked from", a => `${a.virodh_sign} (house ${a.virodh_house})`], ["Blocking planets", "virodh_planets"], ["Status", "status"]])) +
      block("Arudha padas", table(k.arudha_padas, [["Pada", "name"], ["Sign", "final_pada"], ["Planets", "planets"], ["From sign", "source_sign"], ["Sign lord", "sign_lord"], ["Lord is in", "lord_sign"], ["Exception used", "exception"]])) +
      block("Transits now", table(k.current_transits, [["Planet", "transit_planet"], ["Sign", "transit_sign"], ["Connections", "connections"]])) +
      block("Chara dasha", dashaTree(k.chara_dasha, d => [d.sign, d.start_formatted, d.end_formatted, d.antardashas || d.pratyantardashas]));
  }, "horoscope/jaimini"],
  kota: ["Kot Chakra", k => {
    const n = k.natal_reference, name = { STAMBHA: "Stambha (centre)", MADHYA: "Madhya", PRAKAARA: "Prakaara", BAHYA: "Bahya (outer)" }, title = s => name[s] || s;
    return cols2(block("Birth reference", list([["Janma nakshatra", `${n.janma_nakshatra}, pada ${n.pada}`], ["Moon", `${n.moon_sign} ${n.moon_longitude}`], ["Kota Swami", n.kota_swami], ["Kota Paala", n.kota_paala], ["Transits at", `${k.overview.transit_date} ${k.overview.transit_time}`]])),
        block("Alerts", table(k.alerts, [["Rule", "rule"], ["Level", a => pill(a.severity)], ["Details", "details"]], "wrap"))) +
      block("Planets by zone", table(Object.keys(name).map(z => ({ z, p: (k.zones[z] || []).map(p => p.planet) })), [["Zone", r => title(r.z)], ["Planets", "p"]])) +
      block("Transits", table(k.transits, [["Planet", "planet"], ["Nature", "nature"], ["Sign", "sign"], ["Longitude", "longitude"], ["Nakshatra", p => `${p.nakshatra}, pada ${p.pada}`], ["Zone", p => title(p.zone)], ["Movement", p => ({ PRAVESHA: "Entering", NIRGAMANA: "Leaving" })[p.movement] || p.movement], ["State", flags]])) +
      more("Nakshatra positions", table(k.nakshatra_mapping, [["Nakshatra", "nakshatra"], ["Position", "relative_position"], ["Zone", p => title(p.zone)]]));
  }, "horoscope/kota-chakra"]
};
const more = (title, body) => `<details class="block"><summary><h3>${esc(title)}</h3></summary>${body}</details>`;

/* ---------- Report ---------- */
const R = { birth: null, data: {}, tab: "chart", varga: "D-1", style: "north", avVarga: "D-1", avStage: "raw", lkYear: "" };
async function showKundli(birth) {
  const k = await api("/api/v1/horoscope/kundli", birth), run = k.current_running_dasha || {};
  Object.assign(R, { birth, data: { "": k }, varga: "D-1", avVarga: "D-1", lkYear: "" });
  const tile = ([t, v]) => `<div><span>${t}</span><b>${esc(show(v))}</b></div>`;
  $("kOut").hidden = false;
  put("kOut", `<div class="khead"><h2>${esc(k.person_name)}</h2><p>${esc(day(k.date_of_birth))}, ${esc(k.time_of_birth)} (UTC${birth.timezone >= 0 ? "+" : ""}${esc(birth.timezone)})<br>${esc(k.place_of_birth)} (${esc(k.latitude)}, ${esc(k.longitude)})</p>
      <div class="tiles">${[["Lagna", k.ascendant_lagna], ["Moon sign", k.moon_sign_rashi], ["Sun sign", k.sun_sign], ["Nakshatra", `${k.nakshatra}, pada ${k.nakshatra_pada}`], ["Running dasha", `${run.mahadasha} / ${run.antardasha}`], ["Ayanamsa", k.ayanamsa_value]].map(tile).join("")}</div></div>
    <div class="tabs" role="tablist" aria-label="Report sections">${Object.entries(TABS).map(([id, [t]]) => `<button role="tab" id="tab-${id}" data-tab="${id}" aria-controls="kTab">${t}</button>`).join("")}</div>
    <div id="kTab" role="tabpanel"></div>`);
  await openTab(R.tab);
}
async function openTab(id) {
  const [, render, path = ""] = TABS[id], data = R.data, same = () => R.tab === id && R.data === data;
  R.tab = id;
  document.querySelectorAll("[data-tab]").forEach(b => { b.setAttribute("aria-selected", b.dataset.tab === id); b.tabIndex = b.dataset.tab === id ? 0 : -1; });
  $("kTab").setAttribute("aria-labelledby", "tab-" + id);
  try {
    if (!data[path]) {
      put("kTab", '<p class="muted" style="padding:20px">Calculating…</p>');
      // KP has its own ayanamsa, so the chart's setting is not passed on.
      const { ayanamsa, custom_ayanamsa, ...birth } = R.birth;
      data[path] = await api("/api/v1/" + path, path === "horoscope/kp" ? birth : R.birth);
    }
    if (same()) put("kTab", render(data[path]));
  } catch (e) { if (same()) put("kTab", `<p class="msg error" style="padding:20px">Couldn't show this section: ${esc(e.message)}</p>`); }
}
$("kOut").addEventListener("click", e => { const b = e.target.closest("[data-tab]"); if (b) openTab(b.dataset.tab); });
$("kOut").addEventListener("keydown", e => {
  const move = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (!move || !e.target.dataset.tab) return;
  const ids = Object.keys(TABS), id = ids[(ids.indexOf(R.tab) + move + ids.length) % ids.length];
  openTab(id);
  $("tab-" + id).focus();
});
$("kOut").addEventListener("change", e => {
  const key = e.target.dataset.set;
  if (!key) return;
  R[key] = e.target.value;
  openTab(R.tab);
  $("kTab").querySelector(`[data-set="${key}"]`)?.focus();
});
if (lastBirth) restoreKundli();
