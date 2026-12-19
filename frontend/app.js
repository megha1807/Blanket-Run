const API = "http://127.0.0.1:3000";
const AUTO_REFRESH = !location.search.includes("norefresh");
let data = null;
const sel = {}; // remembers dropdown and form values between refreshes

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const byId = (list) => Object.fromEntries(list.map((r) => [r.requestId, r]));

/* ---------- illustrations (drawn here as inline SVG, nothing downloaded) ---------- */
const COLORS = { blankets: "#b8432f", jackets: "#1f6f78", muffler: "#c98a1b", sweater: "#6d4c9f" };
const SHAPES = {
  blankets: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="6" y="14" width="52" height="36" rx="5" fill="${c}"/><rect x="6" y="24" width="52" height="5" fill="#fff" fill-opacity=".55"/><rect x="6" y="35" width="52" height="5" fill="#fff" fill-opacity=".55"/><path d="M10 50v7M18 50v7M26 50v7M34 50v7M42 50v7M50 50v7" stroke="${c}" stroke-width="3" stroke-linecap="round"/></svg>`,
  jackets: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M23 8l9 8 9-8 16 11-4 15-7-2v24H22V32l-7 2-4-15z" fill="${c}"/><path d="M32 16v40" stroke="#fff" stroke-opacity=".7" stroke-width="2"/><rect x="24" y="42" width="6" height="8" rx="2" fill="#fff" fill-opacity=".45"/><rect x="34" y="42" width="6" height="8" rx="2" fill="#fff" fill-opacity=".45"/></svg>`,
  muffler: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><ellipse cx="32" cy="22" rx="20" ry="9" fill="none" stroke="${c}" stroke-width="9"/><rect x="34" y="28" width="13" height="26" rx="3" fill="${c}"/><rect x="34" y="36" width="13" height="4" fill="#fff" fill-opacity=".55"/><rect x="34" y="45" width="13" height="4" fill="#fff" fill-opacity=".55"/><path d="M37 54v6M41 54v6M45 54v6" stroke="${c}" stroke-width="2.5" stroke-linecap="round"/></svg>`,
  sweater: (c) => `<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M24 9h16l5 5 13 8-4 14-8-3v22H22V33l-8 3-4-14 13-8z" fill="${c}"/><path d="M26 9c2 6 10 6 12 0" fill="none" stroke="#fff" fill-opacity=".75" stroke-width="3"/><rect x="22" y="40" width="20" height="4" fill="#fff" fill-opacity=".45"/><rect x="22" y="48" width="20" height="4" fill="#fff" fill-opacity=".45"/></svg>`,
};
function icon(item) {
  const key = SHAPES[item] ? item : "blankets";
  return `<span class="ico">${SHAPES[key](COLORS[key])}</span>`;
}
$("logo").innerHTML = icon("muffler");

/* ---------- messages ---------- */
const MESSAGES = {
  already_claimed: "Someone else just claimed this bundle. Pick another one.",
  not_yours: "Only the volunteer who claimed this bundle can do that. Check the name above.",
  not_claimed: "This bundle isn't in a claimed state any more.",
  not_found: "That bundle no longer exists.",
  request_not_found: "That shelter request no longer exists.",
  missing_fields: "Something was missing. Check the form and try again.",
  name_too_long: "Please use a shorter name (50 characters or fewer).",
  invalid_name: "Please enter a name of 60 characters or fewer.",
  invalid_item: "Please choose blankets or jackets.",
  invalid_area: "Please choose one of the listed areas.",
  invalid_quantity: "How many must be a whole number from 1 to 1000.",
};
let msgTimer;
function show(text, kind) {
  const el = $("msg");
  el.textContent = text;
  el.className = "msg " + kind;
  clearTimeout(msgTimer);
  msgTimer = setTimeout(() => { el.className = "msg hidden"; }, 6000);
}

try { $("name").value = localStorage.getItem("volunteer") || ""; } catch (e) {}
$("name").addEventListener("input", () => {
  try { localStorage.setItem("volunteer", $("name").value); } catch (e) {}
});

/* ---------- talking to the API ---------- */
async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (body) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(API + path, opts);
  let json = {};
  try { json = await res.json(); } catch (e) {}
  return { ok: res.ok, status: res.status, json };
}

let busy = false;

// returns true when the server accepted the action
async function act(path, body, okText, onSuccess) {
  if (busy) return false;   // ignore clicks while a request is still in flight
  busy = true;
  let ok = false;
  try {
    const r = await api("POST", path, body);
    ok = r.ok;
    if (r.ok) {
      show(okText, "ok");
      if (onSuccess) onSuccess();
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
    render();
  } catch (e) {
    $("conn").textContent = "Can't reach the API";
    $("conn").className = "conn";
  }
}

/* ---------- views ---------- */
function currentView() {
  const v = location.hash.replace("#", "");
  return v === "volunteer" || v === "shelter" ? v : "home";
}

function totals() {
  let available = 0, delivered = 0, onTheWay = 0, needed = 0;
  data.collectionPoints.forEach((p) => Object.values(p.stock).forEach((q) => { available += q; }));
  data.claims.forEach((c) => { if (c.status === "delivered") delivered += c.quantity; else onTheWay += c.quantity; });
  data.requests.forEach((r) => { needed += r.remaining; });
  return { available, delivered, onTheWay, needed };
}

function impact() {
  const t = totals();
  const stat = (n, label) => `<div class="stat"><b>${esc(n)}</b><span>${esc(label)}</span></div>`;
  return `<div class="impact">
    ${stat(t.available, "items waiting at collection points")}
    ${stat(t.onTheWay, "items on the way to shelters")}
    ${stat(t.delivered, "items delivered")}
    ${stat(t.needed, "items shelters still need")}
  </div>`;
}

// a small form for adding a bundle (prefix "nb") or a shelter request (prefix "nr")
function optionList(values, key) {
  const current = sel[key] ?? values[0];
  return values.map((v) => `<option value="${esc(v)}" ${v === current ? "selected" : ""}>${esc(v)}</option>`).join("");
}
function addForm(prefix, title, hint, nameLabel, placeholder, action, buttonText) {
  const opts = (data && data.options) || { items: ["blankets", "jackets"], areas: [] };
  return `<div class="card form"><h2>${title}</h2>
    <div class="muted small">${hint}</div>
    <label>${nameLabel}<input data-key="${prefix}-name" maxlength="60" placeholder="${placeholder}" value="${esc(sel[prefix + "-name"] ?? "")}"></label>
    <div class="pair">
      <label>Area<select data-key="${prefix}-area">${optionList(opts.areas, prefix + "-area")}</select></label>
      <label>Item<select data-key="${prefix}-item">${optionList(opts.items, prefix + "-item")}</select></label>
    </div>
    <label>How many<input type="number" min="1" max="1000" step="1" data-key="${prefix}-qty" placeholder="e.g. 10" value="${esc(sel[prefix + "-qty"] ?? "")}"></label>
    <button data-action="${action}">${buttonText}</button></div>`;
}

function renderHome() {
  const tile = (item, bg) => `<div class="tile" style="background:${bg}">${icon(item)}</div>`;
  return `
  <section class="hero">
    <div>
      <h1>Warm blankets, to the right place.</h1>
      <p class="lead">Collection points list what they have. Shelters say what they need. Volunteers claim a pickup and deliver it, and no bundle is ever promised to two people.</p>
      <div class="roles">
        <a class="role" href="#volunteer">${icon("blankets")}<div><strong>I'm a volunteer</strong><span class="muted">See bundles, claim one, deliver it</span></div></a>
        <a class="role" href="#shelter">${icon("jackets")}<div><strong>I'm a shelter</strong><span class="muted">Tell volunteers what you need</span></div></a>
      </div>
    </div>
    <div class="art">
      ${tile("blankets", "#fdece7")}${tile("jackets", "#e6f3f4")}${tile("muffler", "#fdf3dc")}${tile("sweater", "#efe8f7")}
    </div>
  </section>
  ${data ? impact() : ""}
  <h2>How it works</h2>
  <div class="steps">
    <div class="step"><div class="n">1</div><div><strong>Shelters ask</strong><div class="muted small">A shelter posts how many blankets or jackets it needs.</div></div></div>
    <div class="step"><div class="n">2</div><div><strong>Volunteers claim</strong><div class="muted small">Pick a bundle at a collection point and a shelter nearby. First to claim wins.</div></div></div>
    <div class="step"><div class="n">3</div><div><strong>Plans change, the app notices</strong><div class="muted small">If a shelter's need changes, claimed pickups are flagged so no one drives for nothing.</div></div></div>
  </div>`;
}

function renderVolunteer() {
  const reqs = byId(data.requests);
  const points = data.collectionPoints.map((p) => {
    const stock = Object.entries(p.stock)
      .map(([item, qty]) => `<span class="chip">${esc(qty)} ${esc(item)}</span>`).join("");
    const rows = p.bundles.map((b) => {
      const key = "claim-" + b.bundleId;
      const options = b.suggestedRequestIds.map((id) =>
        `<option value="${esc(id)}" ${sel[key] === id ? "selected" : ""}>${esc(reqs[id].shelterName)} · needs ${esc(reqs[id].remaining)}</option>`
      ).join("");
      const act = b.suggestedRequestIds.length
        ? `<div class="act"><select data-key="${key}" aria-label="Deliver to">${options}</select>
           <button data-action="claim" data-id="${esc(b.bundleId)}">Claim</button></div>`
        : `<div class="act muted small">No nearby shelter needs this right now</div>`;
      return `<div class="bundle">${icon(b.itemType)}
        <div><strong>${esc(b.quantity)} ${esc(b.itemType)}</strong><div class="muted small">Bundle ${esc(b.bundleId)}</div></div>${act}</div>`;
    }).join("") || `<p class="muted small">Nothing available here right now.</p>`;
    return `<div class="card">
      <div class="between"><strong>${esc(p.name)}</strong><span class="muted small">${esc(p.area)}</span></div>
      <div>${stock}</div>${rows}</div>`;
  }).join("") || `<p class="muted">No collection points yet.</p>`;

  const claims = data.claims.map((c) => {
    const badge = c.status === "delivered" ? `<span class="badge done">Delivered</span>`
      : c.needsReview ? `<span class="badge review">Needs review</span>`
      : `<span class="badge claimed">On the way</span>`;
    let actions = "";
    if (c.status === "claimed") {
      const key = "redirect-" + c.bundleId;
      const options = data.requests
        .filter((r) => r.itemType === c.itemType && r.requestId !== c.requestId && r.remaining > 0)
        .map((r) => `<option value="${esc(r.requestId)}" ${sel[key] === r.requestId ? "selected" : ""}>${esc(r.shelterName)} · needs ${esc(r.remaining)}</option>`)
        .join("");
      const redirect = options
        ? `<select data-key="${key}" aria-label="Redirect to">${options}</select>
           <button class="secondary" data-action="redirect" data-id="${esc(c.bundleId)}">Redirect</button>` : "";
      actions = `<div class="act">${redirect}<button data-action="delivered" data-id="${esc(c.bundleId)}">Mark delivered</button></div>`;
    }
    return `<div class="card claim">${icon(c.itemType)}<div>
      <div class="between"><strong>${esc(c.quantity)} ${esc(c.itemType)}</strong>${badge}</div>
      <div class="small">${esc(c.collectionPoint)} → ${esc(c.shelterName || "unknown shelter")}</div>
      <div class="muted small">Volunteer: ${esc(c.claimedBy)}</div>
      ${c.needsReview ? `<div class="warn">The shelter's need changed. Check this pickup or redirect it.</div>` : ""}
      ${actions}</div></div>`;
  }).join("") || `<p class="muted">No pickups claimed yet. Claim a bundle to get started.</p>`;

  const form = addForm("nb", "Add a bundle",
    "Have blankets or jackets to donate? List a bundle so volunteers can pick it up.",
    "Collection point name", "e.g. Ratanada Library", "addbundle", "Add bundle");

  return `
  <div class="page-title"><h1>Volunteer</h1><div class="muted">Pick a bundle, choose a nearby shelter, claim it.</div></div>
  <div class="two">
    <section><h2>Collection points</h2>${points}${form}</section>
    <section><h2>Pickups</h2>${claims}</section>
  </div>`;
}

function renderShelter() {
  const cards = data.requests.map((r) => {
    const closed = r.quantityNeeded === 0;
    const pct = closed ? 100 : Math.min(100, Math.round((100 * r.covered) / r.quantityNeeded));
    const incoming = data.claims.filter((c) => c.requestId === r.requestId).map((c) => {
      const state = c.status === "delivered" ? "delivered" : c.needsReview ? "needs review" : "on the way";
      return `<div class="small">${esc(c.quantity)} ${esc(c.itemType)} · ${esc(c.claimedBy)} · ${state}</div>`;
    }).join("");
    const key = "need-" + r.requestId;
    const value = sel[key] ?? r.quantityNeeded;
    return `<div class="card">
      <div class="rhead">${icon(r.itemType)}<div>
        <div class="between"><strong>${esc(r.shelterName)}</strong><span class="muted small">${esc(r.area)}</span></div>
        <div class="muted small">${closed ? "No longer needed" : `${esc(r.quantityNeeded)} ${esc(r.itemType)} needed`}</div>
      </div></div>
      <div class="bar2"><span style="width:${pct}%"></span></div>
      <div class="small">${esc(r.covered)} covered · ${esc(r.remaining)} still needed</div>
      ${r.surplus ? `<div class="warn">${esc(r.surplus)} more than needed is already on its way</div>` : ""}
      ${incoming ? `<div class="incoming"><strong class="small">Coming to you</strong>${incoming}</div>` : ""}
      <div class="controls">
        <label class="small">Change need <input type="number" min="0" data-key="${key}" value="${esc(value)}"></label>
        <button class="secondary" data-action="need" data-id="${esc(r.requestId)}">Update</button>
        ${closed ? "" : `<button class="danger" data-action="cancel" data-id="${esc(r.requestId)}">No longer needed</button>`}
      </div></div>`;
  }).join("") || `<p class="muted">No shelter requests yet.</p>`;

  const form = addForm("nr", "Add a request",
    "Need blankets or jackets? Post a request so volunteers nearby can bring them.",
    "Shelter name", "e.g. Sardarpura Night Shelter", "addrequest", "Add request");

  return `
  <div class="page-title"><h1>Shelter</h1><div class="muted">See what is coming to you, and change your need if plans change.</div></div>
  <div class="grid">${cards}</div>
  <div class="formwrap">${form}</div>`;
}

function render() {
  const v = currentView();
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === v));
  $("namebar").classList.toggle("hidden", v !== "volunteer");
  if (!data) { $("app").innerHTML = `<p class="muted" style="padding:24px 0">Loading…</p>`; return; }
  $("app").innerHTML = v === "volunteer" ? renderVolunteer() : v === "shelter" ? renderShelter() : renderHome();
}

window.addEventListener("hashchange", () => { window.scrollTo(0, 0); render(); });

/* ---------- user actions ---------- */
document.addEventListener("change", (e) => { const k = e.target.dataset && e.target.dataset.key; if (k) sel[k] = e.target.value; });
document.addEventListener("input", (e) => { const k = e.target.dataset && e.target.dataset.key; if (k) sel[k] = e.target.value; });

document.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = btn.dataset.id;
  const action = btn.dataset.action;
  const name = $("name").value.trim();
  const field = (key) => document.querySelector(`[data-key="${key}"]`);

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
  if (action === "addbundle" || action === "addrequest") {
    const isBundle = action === "addbundle";
    const p = isBundle ? "nb" : "nr";
    const label = field(p + "-name").value.trim();
    const area = field(p + "-area").value;
    const item = field(p + "-item").value;
    const qty = Number(field(p + "-qty").value);
    if (!label) return show(isBundle ? "Enter the collection point name." : "Enter the shelter name.", "err");
    if (!area) return show("Choose an area.", "err");
    if (!Number.isInteger(qty) || qty < 1 || qty > 1000) return show(MESSAGES.invalid_quantity, "err");
    const path = isBundle ? "/bundle/add" : "/request/add";
    const body = isBundle
      ? { collectionPoint: label, area, itemType: item, quantity: qty }
      : { shelterName: label, area, itemType: item, quantity: qty };
    const okText = isBundle ? "Bundle added. Volunteers can claim it now." : "Request added. Volunteers can see it now.";
    return act(path, body, okText, () => {
      ["name", "area", "item", "qty"].forEach((k) => { delete sel[p + "-" + k]; });
    });
  }
  if (!name) return show("Type your name at the top first.", "err");
  if (action === "claim") {
    return act("/claim", { bundleId: id, volunteer: name, requestId: field("claim-" + id).value }, "Bundle claimed. Thank you!");
  }
  if (action === "redirect") {
    return act("/redirect", { bundleId: id, volunteer: name, requestId: field("redirect-" + id).value }, "Bundle redirected to the new shelter.");
  }
  if (action === "delivered") {
    return act("/delivered", { bundleId: id, volunteer: name }, "Marked as delivered.");
  }
});

render();
load();
if (AUTO_REFRESH) {
  setInterval(() => {
    const a = document.activeElement;
    // don't redraw while someone is choosing from a dropdown or typing in a form
    if (a && (a.tagName === "SELECT" || (a.tagName === "INPUT" && a.id !== "name"))) return;
    load();
  }, 4000);
}
