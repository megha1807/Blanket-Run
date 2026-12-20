"use strict";

const API = "http://127.0.0.1:3000";
const VIEWS = ["home", "volunteer", "shelter", "donate", "login", "signup"];

const ROLE_INFO = {
  donor: { label: "Donor", view: "donate", verb: "list a bundle",
    text: "Donate blankets and jackets. List a bundle at a collection point so volunteers can collect it." },
  volunteer: { label: "Volunteer", view: "volunteer", verb: "claim pickups",
    text: "Claim a pickup, deliver it to a nearby shelter, and keep its status up to date." },
  shelter: { label: "Shelter", view: "shelter", verb: "post and change requests",
    text: "Post what you need, change it when plans change, and see what is on its way." },
};

let data = null;          // the latest /overview response
let session = null;      // { token, user: { name, role, handle, email } }
let pendingRole = "volunteer";
let busy = false;
let areaFilter = "all";   // "all" or the name of one area
const sel = {};           // remembers dropdown and number values while lists refresh

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const byId = (list) => Object.fromEntries(list.map((r) => [r.requestId, r]));
const inArea = (item) => areaFilter === "all" || item.area === areaFilter;
const handle = () => (session && session.user ? session.user.handle : null);

/* ---------- small illustrations (drawn here as inline SVG) ---------- */
const COLORS = { blankets: "#e4572e", jackets: "#1b3a5c", muffler: "#f4a259", sweater: "#6d4c9f" };
const SHAPES = {
  blankets: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="6" y="14" width="52" height="36" rx="5" fill="${c}"/><rect x="6" y="24" width="52" height="5" fill="#fff" fill-opacity=".55"/><rect x="6" y="35" width="52" height="5" fill="#fff" fill-opacity=".55"/><path d="M10 50v7M18 50v7M26 50v7M34 50v7M42 50v7M50 50v7" stroke="${c}" stroke-width="3" stroke-linecap="round"/></svg>`,
  jackets: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M23 8l9 8 9-8 16 11-4 15-7-2v24H22V32l-7 2-4-15z" fill="${c}"/><path d="M32 16v40" stroke="#fff" stroke-opacity=".7" stroke-width="2"/><rect x="24" y="42" width="6" height="8" rx="2" fill="#fff" fill-opacity=".45"/><rect x="34" y="42" width="6" height="8" rx="2" fill="#fff" fill-opacity=".45"/></svg>`,
  muffler: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><ellipse cx="32" cy="22" rx="20" ry="9" fill="none" stroke="${c}" stroke-width="9"/><rect x="34" y="28" width="13" height="26" rx="3" fill="${c}"/><rect x="34" y="36" width="13" height="4" fill="#fff" fill-opacity=".55"/><rect x="34" y="45" width="13" height="4" fill="#fff" fill-opacity=".55"/><path d="M37 54v6M41 54v6M45 54v6" stroke="${c}" stroke-width="2.5" stroke-linecap="round"/></svg>`,
};
function icon(item) {
  const key = SHAPES[item] ? item : "blankets";
  return `<span class="ico">${SHAPES[key](COLORS[key])}</span>`;
}
$("logo").innerHTML = icon("muffler");

/* ---------- messages ---------- */
const MESSAGES = {
  already_claimed: "Someone else just claimed this bundle. Pick another one.",
  not_yours: "Only the volunteer who claimed this bundle can do that.",
  not_claimed: "This bundle isn't in a claimed state any more.",
  not_found: "That bundle no longer exists.",
  request_not_found: "That shelter request no longer exists.",
  missing_fields: "Something was missing. Check the form and try again.",
  login_required: "Please log in first.",
  wrong_role: "Your account type can't do that. Use the right kind of account.",
  not_your_request: "That request belongs to another shelter.",
  invalid_credentials: "That email or password is not right.",
  email_taken: "An account with that email already exists. Try logging in.",
  invalid_name: "Please enter a name (50 characters or fewer for people, 60 for places).",
  invalid_email: "Please enter a valid email address.",
  invalid_password: "Use a password between 8 and 100 characters.",
  invalid_role: "Please choose Donor, Volunteer or Shelter.",
  invalid_item: "Please choose blankets or jackets.",
  invalid_area: "Please choose one of the listed areas.",
  invalid_quantity: "How many must be a whole number from 1 to 1000.",
};
let toastTimer;
function show(text, kind) {
  const el = $("msg");
  el.textContent = text;
  el.className = "toast " + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = "toast hidden"; }, 6500);
}

/* ---------- session (kept per browser tab, so two tabs can be two people) ---------- */
function loadSession() {
  try { const raw = sessionStorage.getItem("blanket-run-session"); session = raw ? JSON.parse(raw) : null; }
  catch (e) { session = null; }
}
function saveSession() {
  try {
    if (session) sessionStorage.setItem("blanket-run-session", JSON.stringify(session));
    else sessionStorage.removeItem("blanket-run-session");
  } catch (e) { /* storage unavailable: the login simply won't survive a reload */ }
}
const myRole = () => (session && session.user ? session.user.role : null);

/* ---------- talking to the API ---------- */
async function api(method, path, body) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (session && session.token) headers["Authorization"] = "Bearer " + session.token;
  const res = await fetch(API + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let json = {};
  try { json = await res.json(); } catch (e) { /* no JSON body */ }
  return { ok: res.ok, status: res.status, json };
}

function sessionExpired() {
  session = null;
  saveSession();
  renderView();
  show("Your session ended. Please log in again.", "err");
  go("login");
}

// returns true when the server accepted the action
async function act(path, body, okText, onSuccess) {
  if (busy) return false;           // ignore repeat clicks while a request is in flight
  busy = true;
  let ok = false;
  try {
    const r = await api("POST", path, body);
    ok = r.ok;
    if (r.ok) {
      show(okText, "ok");
      if (onSuccess) onSuccess();
    } else if (r.status === 401 && session && r.json.error === "login_required") {
      busy = false;
      sessionExpired();
      return false;
    } else {
      show(MESSAGES[r.json.error] || "Something went wrong. Please try again.", "err");
    }
  } catch (e) {
    show("Can't reach the API. Is sam local start-api running?", "err");
  }
  try { await load(); } finally { busy = false; }
  return ok;
}

async function load() {
  try {
    const r = await api("GET", "/overview");
    if (!r.ok) throw new Error("bad status");
    data = r.json;
    $("conn").textContent = "Live";
    $("conn").className = "conn live";
    paintLive();
  } catch (e) {
    $("conn").textContent = "Can't reach the API";
    $("conn").className = "conn";
  }
}

/* ---------- navigation ---------- */
function currentView() {
  const v = location.hash.replace("#", "");
  return VIEWS.includes(v) ? v : "home";
}
function go(view) {
  if (location.hash === "#" + view) renderView();
  else location.hash = view;
}

/* ---------- numbers ---------- */
function totals() {
  let available = 0, delivered = 0, onTheWay = 0, needed = 0;
  data.collectionPoints.forEach((p) => Object.values(p.stock).forEach((q) => { available += q; }));
  data.claims.forEach((c) => { if (c.status === "delivered") delivered += c.quantity; else onTheWay += c.quantity; });
  data.requests.forEach((r) => { needed += r.remaining; });
  return { available, delivered, onTheWay, needed };
}
function statsHtml() {
  const t = totals();
  const stat = (n, label, cls = "") => `<div class="stat ${cls}"><b>${esc(n)}</b><span>${esc(label)}</span></div>`;
  return stat(t.available, "items waiting at collection points")
    + stat(t.onTheWay, "items on the way to shelters")
    + stat(t.delivered, "items delivered")
    + stat(t.needed, "items shelters still need", "coral");
}

/* ---------- lists that refresh with the data ---------- */
function pointsHtml(canClaim) {
  const reqs = byId(data.requests);
  return data.collectionPoints.filter(inArea).map((p) => {
    const stock = Object.entries(p.stock)
      .map(([item, qty]) => `<span class="chip">${esc(qty)} ${esc(item)}</span>`).join("");
    const rows = p.bundles.map((b) => {
      const key = "claim-" + b.bundleId;
      let action;
      if (!b.suggestedRequestIds.length) {
        action = `<div class="act muted small">No nearby shelter needs this right now</div>`;
      } else if (canClaim) {
        const options = b.suggestedRequestIds.map((id) =>
          `<option value="${esc(id)}" ${sel[key] === id ? "selected" : ""}>${esc(reqs[id].shelterName)} · needs ${esc(reqs[id].remaining)}</option>`).join("");
        action = `<div class="act"><select data-key="${key}" aria-label="Deliver to">${options}</select>
          <button class="btn btn-primary btn-small" data-action="claim" data-id="${esc(b.bundleId)}">Claim</button></div>`;
      } else {
        const names = b.suggestedRequestIds.map((id) => reqs[id].shelterName).join(", ");
        action = `<div class="act muted small">Nearby: ${esc(names)}</div>`;
      }
      return `<div class="bundle">${icon(b.itemType)}
        <div><strong>${esc(b.quantity)} ${esc(b.itemType)}</strong><div class="muted small">Bundle ${esc(b.bundleId)}</div></div>${action}</div>`;
    }).join("") || `<p class="muted small">Nothing available here right now.</p>`;
    return `<div class="card"><div class="between"><strong>${esc(p.name)}</strong><span class="muted small">${esc(p.area)}</span></div>
      <div>${stock}</div>${rows}</div>`;
  }).join("") || `<p class="muted">No collection points yet.</p>`;
}

function claimsHtml(canAct) {
  const me = session && session.user ? session.user.handle : null;
  const flagged = canAct && me
    ? data.claims.filter((c) => c.claimedBy === me && c.status === "claimed" && c.needsReview).length : 0;
  const banner = flagged
    ? `<div class="notice"><span>${esc(flagged)} of your pickups need review because a shelter's need changed.</span></div>` : "";
  return banner + data.claims.filter(inArea).map((c) => {
    const mine = me && c.claimedBy === me;
    const badge = c.status === "delivered" ? `<span class="badge done">Delivered</span>`
      : c.needsReview ? `<span class="badge review">Needs review</span>`
      : `<span class="badge claimed">On the way</span>`;
    let actions = "";
    if (canAct && mine && c.status === "claimed") {
      const key = "redirect-" + c.bundleId;
      const options = data.requests
        .filter((r) => r.itemType === c.itemType && r.requestId !== c.requestId && r.remaining > 0)
        .map((r) => `<option value="${esc(r.requestId)}" ${sel[key] === r.requestId ? "selected" : ""}>${esc(r.shelterName)} · needs ${esc(r.remaining)}</option>`).join("");
      const redirect = options
        ? `<select data-key="${key}" aria-label="Redirect to">${options}</select>
           <button class="btn btn-outline btn-small" data-action="redirect" data-id="${esc(c.bundleId)}">Redirect</button>` : "";
      actions = `<div class="act">${redirect}<button class="btn btn-dark btn-small" data-action="delivered" data-id="${esc(c.bundleId)}">Mark delivered</button></div>`;
    }
    return `<div class="card claim">${icon(c.itemType)}<div>
      <div class="between"><strong>${esc(c.quantity)} ${esc(c.itemType)}</strong>${badge}</div>
      <div class="small">${esc(c.collectionPoint)} → ${esc(c.shelterName || "unknown shelter")}</div>
      <div class="muted small">Volunteer: ${esc(c.claimedBy)}${mine ? " (you)" : ""}</div>
      ${c.needsReview ? `<div class="warn">The shelter's need changed. Check this pickup or redirect it.</div>` : ""}
      ${actions}</div></div>`;
  }).join("") || `<p class="muted">No pickups claimed yet.</p>`;
}

function requestsHtml(canEdit) {
  return data.requests.filter(inArea).map((r) => {
    const closed = r.quantityNeeded === 0;
    const editable = canEdit && (!r.ownerHandle || r.ownerHandle === handle());
    const pct = closed ? 100 : Math.min(100, Math.round((100 * r.covered) / r.quantityNeeded));
    const incoming = data.claims.filter((c) => c.requestId === r.requestId).map((c) => {
      const state = c.status === "delivered" ? "delivered" : c.needsReview ? "needs review" : "on the way";
      return `<div class="small">${esc(c.quantity)} ${esc(c.itemType)} · ${esc(c.claimedBy)} · ${state}</div>`;
    }).join("");
    const key = "need-" + r.requestId;
    const value = sel[key] ?? r.quantityNeeded;
    const controls = editable ? `<div class="controls">
        <label class="small">Change need <input type="number" min="0" data-key="${key}" value="${esc(value)}"></label>
        <button class="btn btn-outline btn-small" data-action="need" data-id="${esc(r.requestId)}">Update</button>
        ${closed ? "" : `<button class="btn btn-danger btn-small" data-action="cancel" data-id="${esc(r.requestId)}">No longer needed</button>`}
      </div>` : "";
    return `<div class="card">
      <div class="rhead">${icon(r.itemType)}<div>
        <div class="between"><strong>${esc(r.shelterName)}</strong><span class="muted small">${esc(r.area)}</span></div>
        <div class="muted small">${closed ? "No longer needed" : `${esc(r.quantityNeeded)} ${esc(r.itemType)} needed`}</div></div></div>
      <div class="progress"><span style="width:${pct}%"></span></div>
      <div class="small">${esc(r.covered)} covered · ${esc(r.remaining)} still needed</div>
      ${r.surplus ? `<div class="warn">${esc(r.surplus)} more than needed is already on its way</div>` : ""}
      ${incoming ? `<div class="incoming"><strong class="small">Coming to you</strong>${incoming}</div>` : ""}
      ${controls}${canEdit && !editable ? `<div class="muted small" style="margin-top:10px">Managed by another shelter.</div>` : ""}</div>`;
  }).join("") || `<p class="muted">No shelter requests yet.</p>`;
}

function filterBar() {
  return `<div class="filterbar"><label for="area-filter">Show area</label><select id="area-filter" data-filter></select></div>`;
}

// the donor's own history: bundles still waiting, plus ones a volunteer has claimed or delivered
function mineHtml() {
  const me = handle();
  if (!me) return "";
  const rows = [];
  data.collectionPoints.forEach((p) => p.bundles.forEach((b) => {
    if (b.donorHandle === me) rows.push({ id: b.bundleId, item: b.itemType, qty: b.quantity, place: p.name, badge: "Available", cls: "claimed", detail: "Waiting for a volunteer" });
  }));
  data.claims.forEach((c) => {
    if (c.donorHandle !== me) return;
    const where = c.shelterName || "a shelter";
    rows.push({ id: c.bundleId, item: c.itemType, qty: c.quantity, place: c.collectionPoint,
      badge: c.status === "delivered" ? "Delivered" : "On the way", cls: c.status === "delivered" ? "done" : "review",
      detail: (c.status === "delivered" ? "Delivered to " : "On its way to ") + where });
  });
  if (!rows.length) return `<p class="muted">You haven't listed anything yet. Your donations will appear here.</p>`;
  rows.sort((a, b) => a.id.localeCompare(b.id));
  const listed = rows.reduce((n, r) => n + r.qty, 0);
  const delivered = rows.filter((r) => r.badge === "Delivered").reduce((n, r) => n + r.qty, 0);
  return `<p class="muted small" style="margin-bottom:12px">${esc(listed)} items listed, ${esc(delivered)} delivered.</p>`
    + rows.map((r) => `<div class="card claim">${icon(r.item)}<div>
      <div class="between"><strong>${esc(r.qty)} ${esc(r.item)}</strong><span class="badge ${r.cls}">${r.badge}</span></div>
      <div class="small">${esc(r.detail)}</div>
      <div class="muted small">${esc(r.place)} · Bundle ${esc(r.id)}</div></div></div>`).join("");
}

function typingInLive() {
  const a = document.activeElement;
  return !!(a && (a.tagName === "SELECT" || a.tagName === "INPUT") && a.closest && a.closest("[data-live]"));
}
function fillOptions() {
  document.querySelectorAll("select[data-filter]").forEach((s) => {
    if (s.options.length || !data.options) return;
    s.innerHTML = `<option value="all">All areas</option>` + data.options.areas.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
    s.value = areaFilter;
  });
  document.querySelectorAll("select[data-options]").forEach((s) => {
    const list = data.options && data.options[s.dataset.options];
    if (!list || s.options.length) return;
    s.innerHTML = list.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
  });
}
function paintLive() {
  if (!data) return;
  fillOptions();
  if (typingInLive()) return;       // don't redraw a list while someone is choosing from it
  const set = (id, html) => { const el = $(id); if (el) el.innerHTML = html; };
  const role = myRole();
  set("live-stats", statsHtml());
  set("live-points", pointsHtml(role === "volunteer"));
  set("live-claims", claimsHtml(role === "volunteer"));
  set("live-requests", requestsHtml(role === "shelter"));
  set("live-mine", mineHtml());
}

/* ---------- pages ---------- */
function notice(role) {
  const info = ROLE_INFO[role];
  if (!session) {
    return `<div class="notice"><span>Log in with a ${info.label.toLowerCase()} account to ${info.verb}.</span>
      <span class="actions"><a class="btn btn-outline btn-small" href="#login">Log in</a>
      <a class="btn btn-primary btn-small" href="#signup" data-role="${role}">Sign up as a ${info.label.toLowerCase()}</a></span></div>`;
  }
  if (myRole() !== role) {
    return `<div class="notice"><span>You are signed in as a ${myRole()}. To ${info.verb}, use a ${info.label.toLowerCase()} account.</span>
      <span class="actions"><button class="btn btn-outline btn-small" data-action="logout">Log out</button></span></div>`;
  }
  return "";
}

function pageHead(title, text) {
  return `<section class="page-head"><div class="wrap"><h1>${title}</h1><p>${text}</p></div></section>`;
}

function homeHtml() {
  const card = (role, img, alt) => {
    const info = ROLE_INFO[role];
    const mine = myRole() === role;
    const button = mine
      ? `<a class="btn btn-dark" href="#${info.view}">Open your page</a>`
      : `<a class="btn btn-primary" href="#signup" data-role="${role}">Sign up as a ${info.label.toLowerCase()}</a>`;
    return `<article class="role-card ${role}"><img src="images/${img}" alt="${alt}" loading="lazy">
      <div class="body"><h3>${info.label}</h3><p>${info.text}</p>${button}</div></article>`;
  };
  return `
  <section class="hero">
    <img class="hero-bg" src="images/hero.jpg" alt="A woman in a red woolly hat wraps a grey blanket around an older man's shoulders at a winter market lit with string lights">
    <div class="hero-shade"></div>
    <div class="wrap hero-inner"><div class="hero-copy">
      <span class="eyebrow">Winter relief, coordinated</span>
      <h1>Every blanket, in the right hands.</h1>
      <p>Blanket Run connects donors, collection points, volunteers and shelters, so nothing is promised twice and nothing goes to the wrong place.</p>
      <div class="cta">
        <a class="btn btn-primary" href="#signup" data-role="volunteer">Get started</a>
        <button class="btn btn-ghost" data-scroll="how">See how it works</button>
      </div></div></div>
  </section>
  <div class="wrap"><div class="stats-card" id="live-stats" data-live></div></div>

  <section class="section wrap">
    <div class="section-head"><h2>Who it is for</h2><p>Three kinds of account, one shared picture of what is needed and what is on its way.</p></div>
    <div class="roles">
      ${card("donor", "donor.jpg", "Two people hand cardboard boxes of donations from a white van outside a brick building")}
      ${card("volunteer", "volunteer.jpg", "Three smiling people carry stacks of folded tartan blankets across a brick path in autumn")}
      ${card("shelter", "shelter.jpg", "Volunteers hand folded blankets to families at a tented stall on a leafy street")}
    </div>
  </section>

  <section class="section wrap" id="how">
    <div class="section-head"><h2>How it works</h2><p>A simple chain from a donated bundle to a warm night.</p></div>
    <div class="steps">
      <div class="step"><h3>Donors list a bundle</h3><p>Blankets and jackets are listed at a collection point with the item and how many.</p></div>
      <div class="step"><h3>Nearby shelters match</h3><p>Each bundle shows only the shelters in the same area that still need that item.</p></div>
      <div class="step"><h3>One volunteer claims it</h3><p>The first volunteer to claim a bundle gets it. Nobody else can take it.</p></div>
      <div class="step"><h3>Warmth arrives</h3><p>If a shelter's need changes on the way, the pickup is flagged and can be redirected.</p></div>
    </div>
  </section>

  <section class="section wrap">
    <div class="split">
      <img src="images/hall.jpg" alt="Volunteers sort blankets, scarves and hats at long tables in a bright community hall while snow falls outside" loading="lazy">
      <div>
        <div class="section-head" style="margin-bottom:0"><h2>Numbers you can trust</h2><p>Winter relief often fails from a lack of coordination, not generosity.</p></div>
        <ul class="checks">
          <li><span class="tick">✓</span><div><strong>One bundle, one volunteer</strong><span>Claiming is a single atomic database write, so two people can never both win.</span></div></li>
          <li><span class="tick">✓</span><div><strong>Plans change, the app notices</strong><span>When a shelter changes its request, pickups already on the way are flagged for review.</span></div></li>
          <li><span class="tick">✓</span><div><strong>Stock cannot drift</strong><span>Totals are counted from the bundles themselves, never kept as a number that could go wrong.</span></div></li>
        </ul>
      </div>
    </div>
  </section>

  <section class="section wrap">
    <div class="section-head"><h2>Questions</h2></div>
    <div class="faq">
      <details><summary>How are duplicate pickups prevented?</summary><p>Each claim is one conditional update in DynamoDB. It only succeeds if the bundle is still available, so exactly one volunteer wins.</p></details>
      <details><summary>What happens if a shelter changes its request?</summary><p>Bundles already claimed for that shelter are marked Needs review. The volunteer can redirect them to another nearby shelter or deliver them.</p></details>
      <details><summary>Which account do I need?</summary><p>Donors list bundles, volunteers claim and deliver them, and shelters post and change requests. Everyone can see the live numbers without an account.</p></details>
      <details><summary>Is this real data?</summary><p>No. The shelters, places, accounts and photographs are for illustration, and the photographs are AI-generated.</p></details>
    </div>
  </section>

  <section class="cta-band"><div class="wrap">
    <div><h2>${session ? "Welcome back" : "Ready to help this winter?"}</h2><p>${session ? "Pick up where you left off." : "Create a free demo account in a minute."}</p></div>
    ${session
      ? `<a class="btn btn-primary" href="#${ROLE_INFO[myRole()].view}">Open your page</a>`
      : `<div class="cta"><a class="btn btn-primary" href="#signup" data-role="volunteer">Sign up</a><a class="btn btn-ghost" href="#login">Log in</a></div>`}
  </div></section>`;
}

function volunteerHtml() {
  return pageHead("Volunteer", "Pick a bundle, choose a nearby shelter, claim it, and see every pickup in one place.")
    + `<div class="wrap page">${notice("volunteer")}${filterBar()}
      <div class="two">
        <section><h2>Collection points</h2><div id="live-points" data-live></div></section>
        <section><h2>Pickups</h2><div id="live-claims" data-live></div></section>
      </div></div>`;
}

function addForm(id, title, text, labelText, placeholder, button) {
  return `<form class="panel" id="${id}" novalidate>
    <h2>${title}</h2><p class="muted small">${text}</p>
    <label class="field">${labelText}<input name="label" maxlength="60" placeholder="${placeholder}" autocomplete="off"></label>
    <div class="pair">
      <label class="field">Area<select name="area" data-options="areas"></select></label>
      <label class="field">Item<select name="item" data-options="items"></select></label>
    </div>
    <label class="field">How many<input name="qty" type="number" min="1" max="1000" step="1" placeholder="e.g. 10"></label>
    <button class="btn btn-primary" type="submit">${button}</button></form>`;
}

function shelterHtml() {
  const form = myRole() === "shelter"
    ? `<div style="margin-top:12px">${addForm("form-request", "Add a request", "Need blankets or jackets? Post a request so volunteers nearby can bring them.", "Shelter name", "e.g. Sardarpura Night Shelter", "Add request")}</div>` : "";
  return pageHead("Shelter", "See what is coming to you, and change your need if plans change.")
    + `<div class="wrap page">${notice("shelter")}${filterBar()}<div id="live-requests" class="grid" data-live></div>${form}</div>`;
}

function donateHtml() {
  const mineSection = myRole() === "donor"
    ? `<h2>Your donations</h2><div id="live-mine" data-live style="margin-bottom:34px"></div>` : "";
  const form = myRole() === "donor"
    ? `<div style="margin-bottom:34px">${addForm("form-bundle", "List a bundle", "Have blankets or jackets to give? List a bundle so volunteers can pick it up.", "Collection point name", "e.g. Ratanada Library", "List bundle")}</div>` : "";
  return pageHead("Donate", "List a bundle of blankets or jackets at a collection point, and see what is waiting there.")
    + `<div class="wrap page">${notice("donor")}${form}${mineSection}${filterBar()}<h2>Waiting at collection points</h2><div id="live-points" data-live></div></div>`;
}

function loginHtml() {
  return `<div class="auth-wrap"><form class="panel" id="form-login" novalidate>
    <h2>Log in</h2><p class="muted small">Welcome back. Log in to claim, deliver or manage requests.</p>
    <label class="field">Email<input name="email" type="email" autocomplete="email" placeholder="you@example.com"></label>
    <label class="field">Password<input name="password" type="password" autocomplete="current-password"></label>
    <button class="btn btn-primary" type="submit">Log in</button>
    <p class="switch">New here? <a href="#signup">Create an account</a></p>
  </form></div>`;
}

function signupHtml() {
  const opt = (role, sub) => `<label><input type="radio" name="role" value="${role}" ${pendingRole === role ? "checked" : ""}>
    <span class="opt">${ROLE_INFO[role].label}<small>${sub}</small></span></label>`;
  return `<div class="auth-wrap"><form class="panel" id="form-signup" novalidate>
    <h2>Create your account</h2><p class="muted small">Choose how you want to help.</p>
    <div class="field">I am a
      <div class="role-pick">${opt("donor", "gives items")}${opt("volunteer", "delivers")}${opt("shelter", "needs items")}</div></div>
    <label class="field">Your name<input name="name" maxlength="50" autocomplete="name" placeholder="e.g. Asha"></label>
    <label class="field">Email<input name="email" type="email" autocomplete="email" placeholder="you@example.com"></label>
    <label class="field">Password (8 or more characters)<input name="password" type="password" autocomplete="new-password"></label>
    <button class="btn btn-primary" type="submit">Create account</button>
    <p class="switch">Already have an account? <a href="#login">Log in</a></p>
  </form></div>`;
}

function renderAccount() {
  const box = $("account");
  if (!box) return;
  box.innerHTML = session && session.user
    ? `<span class="who">${esc(session.user.name)}<span class="role-tag">${esc(session.user.role)}</span></span>
       <button class="btn btn-outline btn-small" data-action="logout">Log out</button>`
    : `<a class="btn btn-outline btn-small" href="#login">Log in</a>
       <a class="btn btn-primary btn-small" href="#signup" data-role="volunteer">Sign up</a>`;
}

function renderView() {
  const view = currentView();
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  const pages = { home: homeHtml, volunteer: volunteerHtml, shelter: shelterHtml, donate: donateHtml, login: loginHtml, signup: signupHtml };
  $("app").innerHTML = pages[view]();
  renderAccount();
  paintLive();
}

/* ---------- forms ---------- */
async function submitAuth(path, body, welcome) {
  if (busy) return;
  busy = true;
  try {
    const r = await api("POST", path, body);
    if (r.ok) {
      session = { token: r.json.token, user: r.json.user };
      saveSession();
      show(welcome(r.json.user), "ok");
      busy = false;
      go(ROLE_INFO[r.json.user.role].view);
      return;
    }
    show(MESSAGES[r.json.error] || "Something went wrong. Please try again.", "err");
  } catch (e) {
    show("Can't reach the API. Is sam local start-api running?", "err");
  }
  busy = false;
}

function submitAdd(form, isBundle) {
  const get = (name) => form.elements.namedItem(name);
  const label = get("label").value.trim();
  const area = get("area").value;
  const item = get("item").value;
  const qty = Number(get("qty").value);
  if (!label) return show(isBundle ? "Enter the collection point name." : "Enter the shelter name.", "err");
  if (!area) return show("Choose an area.", "err");
  if (!Number.isInteger(qty) || qty < 1 || qty > 1000) return show(MESSAGES.invalid_quantity, "err");
  const body = isBundle
    ? { collectionPoint: label, area, itemType: item, quantity: qty }
    : { shelterName: label, area, itemType: item, quantity: qty };
  return act(isBundle ? "/bundle/add" : "/request/add", body,
    isBundle ? "Bundle listed. Volunteers can claim it now." : "Request added. Volunteers can see it now.",
    () => form.reset());
}

document.addEventListener("submit", (e) => {
  const form = e.target;
  if (!form || !form.id) return;
  e.preventDefault();
  const val = (name) => form.elements.namedItem(name).value;
  if (form.id === "form-login") {
    const email = val("email").trim(), password = val("password");
    if (!email || !password) return show("Enter your email and password.", "err");
    submitAuth("/auth/login", { email, password }, (u) => `Welcome back, ${u.name}.`);
  } else if (form.id === "form-signup") {
    const picked = form.querySelector('input[name="role"]:checked');
    const body = { name: val("name").trim(), email: val("email").trim(), password: val("password"), role: picked ? picked.value : "" };
    if (!body.role) return show("Choose how you want to help.", "err");
    if (!body.name) return show("Enter your name.", "err");
    if (!body.email) return show("Enter your email.", "err");
    if (body.password.length < 8) return show(MESSAGES.invalid_password, "err");
    submitAuth("/auth/signup", body, (u) => `Welcome, ${u.name}. Your ${u.role} account is ready.`);
  } else if (form.id === "form-bundle") {
    submitAdd(form, true);
  } else if (form.id === "form-request") {
    submitAdd(form, false);
  }
});

/* ---------- clicks ---------- */
document.addEventListener("change", (e) => {
  if (e.target.id === "area-filter") { areaFilter = e.target.value; paintLive(); return; }
  const k = e.target.dataset && e.target.dataset.key;
  if (k) sel[k] = e.target.value;
});
document.addEventListener("input", (e) => { const k = e.target.dataset && e.target.dataset.key; if (k) sel[k] = e.target.value; });

document.addEventListener("click", (e) => {
  const roleLink = e.target.closest("[data-role]");
  if (roleLink) {
    pendingRole = roleLink.dataset.role;
    if (currentView() === "signup") renderView();   // already on the page: just update the choice
  }
  const scroller = e.target.closest("[data-scroll]");
  if (scroller) {
    const target = $(scroller.dataset.scroll);
    if (target && target.scrollIntoView) target.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = btn.dataset.id;
  const action = btn.dataset.action;
  const field = (key) => document.querySelector(`[data-key="${key}"]`);

  if (action === "logout") {
    session = null;
    saveSession();
    show("You are logged out.", "ok");
    go("home");
    return;
  }
  if (action === "claim") {
    return act("/claim", { bundleId: id, requestId: field("claim-" + id).value }, "Bundle claimed. Thank you!");
  }
  if (action === "redirect") {
    return act("/redirect", { bundleId: id, requestId: field("redirect-" + id).value }, "Bundle redirected to the new shelter.");
  }
  if (action === "delivered") {
    return act("/delivered", { bundleId: id }, "Marked as delivered.");
  }
  if (action === "need") {
    const n = Number(field("need-" + id).value);
    if (!Number.isInteger(n) || n < 0) return show("Enter a whole number, 0 or more.", "err");
    delete sel["need-" + id];
    return act("/request/update", { requestId: id, quantityNeeded: n }, "Shelter need updated.");
  }
  if (action === "cancel") {
    delete sel["need-" + id];
    return act("/request/update", { requestId: id, quantityNeeded: 0 }, "Marked as no longer needed. Claimed pickups were flagged for review.");
  }
});

window.addEventListener("hashchange", () => { try { window.scrollTo(0, 0); } catch (e) { /* ignore */ } renderView(); });

/* ---------- start ---------- */
async function start() {
  loadSession();
  renderView();
  if (session) {
    try {
      const r = await api("GET", "/auth/me");
      if (r.status === 401) { session = null; saveSession(); renderView(); }
    } catch (e) { /* the connection badge will show the problem */ }
  }
  await load();
  if (!location.search.includes("norefresh")) {
    setInterval(() => { if (!busy) load(); }, 4000);
  }
}
start();
