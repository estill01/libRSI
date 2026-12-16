/* A read-first client of the same projections as the terminal and Python host. */
"use strict";

const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const icons = {
  overview: "M3 3h7v8H3zM14 3h7v5h-7zM3 15h7v6H3zM14 12h7v9h-7z",
  runs: "M8 3h8M10 3v7L4 19a1.4 1.4 0 0 0 1.3 2h13.4a1.4 1.4 0 0 0 1.3-2l-6-9V3M7.5 14h9",
  findings: "M8 16c0-3-3-3.5-3-7.2a7 7 0 1 1 14 0C19 12.5 16 13 16 16ZM9 19h6m-5 3h4",
  map: "M4 4h7v6H4zM14 14h7v6h-7zM7.5 10v7H14M15 7h4m-2-2v4",
  network: "M9 2.5h6v6H9zM2 15.5h6v6H2zM16 15.5h6v6h-6zM12 8.5V12M5 15.5V12h14v3.5",
  demos: "M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM10 9l5 3.5-5 3.5z",
  connections: "M8 3v6m8-6v6M5 9h14M6 9v3a6 6 0 0 0 12 0V9M12 18v4",
  guide: "M12 6c-2-2-6-2-10-1v14c4-1 8-1 10 1 2-2 6-2 10-1V5c-4-1-8-1-10 1v14",
  menu: "M3 5h18M3 12h18M3 19h18",
  settings: "M4 6h16M4 12h16M4 18h16M8 3v6M16 9v6M10 15v6",
  work: "M3 5h18v12H3zM9 21h6M12 17v4",
  right: "M9 6l6 6-6 6",
  back: "M15 6l-6 6 6 6",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6 6 18",
  pause: "M7 4h3v16H7zM14 4h3v16h-3z",
  play: "M6 4.5v15a1 1 0 0 0 1.5.9l12-7.5a1 1 0 0 0 0-1.8l-12-7.5a1 1 0 0 0-1.5.9Z",
  prev: "M6 5v14M18 5 8 12l10 7z",
  next: "M18 5v14M6 5l10 7-10 7z",
  stop: "M5 5h14v14H5z",
  replay: "M3 4v6h6M3.6 10a8.5 8.5 0 1 1 .9 7M12 7v5l3 2",
  check: "m5 12 4 4 10-10",
  done: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-13 0 3 3 5-6",
  baseline: "M4 19h16M6 15V9m6 6V5m6 10v-3",
  chart: "M3 19V4m0 15h18M6 14l4-5 4 3 6-7",
  down: "M5 6l13 13M6 19h12V7",
  up: "m5 18 13-13M6 5h12v12",
  trend: "m3 6 7 7 4-4 7 8m-7 0h7v-7",
  layers: "m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 6v6l3 2",
  box: "M4 4h16v4H4zM5 8v12h14V8m-9 5h4",
  cpu: "M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3",
  copy: "M9 9h12v12H9zM5 15H3V3h12v2",
  activity: "M2 12h5l3-8 4 16 3-8h5",
  file: "M6 2h8l5 5v15H5V2zM14 2v6h5m-10 5h6m-6 4h5",
  save: "M12 3v12M7 10l5 5 5-5M4 16v5h16v-5",
  pin: "M12 22s7-8 7-13a7 7 0 1 0-14 0c0 5 7 13 7 13ZM15 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
  help: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM9 9a3 3 0 0 1 6 0c0 3-3 2-3 5m0 3v.2",
  shield: "M12 2 4 5v6q0 6 8 11 8-5 8-11V5zM9 11l2 2 4-4",
  target: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Zm-4 0v.01",
  coin: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM15 8h-4a2 2 0 0 0 0 4h2a2 2 0 0 1 0 4H9m3 0v2m0-12v2",
};
const ico = (name, extra = "") =>
  !name
    ? ""
    : `<svg aria-hidden="true" class="ico ${extra}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="${["play", "pause", "stop"].includes(name) ? "currentColor" : "none"}" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name] || icons.file}"/></svg>`;
const glyph = (icon, shade = "") => `<span class="glyph ${shade}">${ico(icon)}</span>`;
const tag = (label, color = "", icon = "") =>
  `<span class="tag ${color}">${icon === "dot" ? '<i class="dot"></i>' : ico(icon)}${esc(label)}</span>`;
const btn = (action, label, icon = "", style = "", value = "", disabled = false) =>
  `<button type="button" data-act="${esc(action)}" data-v="${esc(value)}" class="${style.includes("link") ? "" : "btn"} ${style}" ${disabled ? "disabled" : ""}>${ico(icon)}${esc(label)}</button>`;
const iconBtn = (action, name, label, disabled = false) =>
  `<button type="button" data-act="${action}" class="iconBtn" title="${esc(label)}" aria-label="${esc(label)}" ${disabled ? "disabled" : ""}>${ico(name)}</button>`;
const go = (route, label, icon = "", style = "btn") =>
  `<a href="#${esc(route)}" class="${style}">${ico(icon)}${esc(label)}</a>`;
const cap = (key) =>
  String(key || "")
    .replace(/[-_]+/g, " ")
    .replace(/^./, (c) => c.toUpperCase());
// Python ledgers can exceed the exact integer range of a browser Number.
// Keep the JSON token as evidence. Exclude it from graph arithmetic. Engines
// without reviver source support must never show the rounded integer.
class RecordedQuantity {
  constructor(token) {
    this.token = token;
    Object.freeze(this);
  }
  toString() {
    if (!this.token) return "See exact JSON export";
    return /^-?\d+$/.test(this.token) ? BigInt(this.token).toLocaleString("en-US") : this.token;
  }
  valueOf() {
    return NaN;
  }
  toJSON() {
    return this.token && JSON.rawJSON ? JSON.rawJSON(this.token) : String(this);
  }
}
function readSnapshot(text) {
  return JSON.parse(text, (_key, value, context) =>
    typeof value === "number" && Math.abs(value) > Number.MAX_SAFE_INTEGER
      ? new RecordedQuantity(context?.source)
      : value,
  );
}
const fmt = (number, precision = 2) =>
  number instanceof RecordedQuantity
    ? String(number)
    : Number.isFinite(number)
      ? number.toLocaleString("en-US", { maximumFractionDigits: precision })
      : "—";
// A ceiling or debit must never round down to a smaller authorization.
const money = (n) => {
  if (n instanceof RecordedQuantity) return n.token ? "$" + String(n) : String(n);
  if (!Number.isFinite(n)) return "Unknown";
  const amount = n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 12 });
  return "$" + (Number(amount.replaceAll(",", "")) === n ? amount : String(n));
};
const date = (stamp) =>
  stamp
    ? new Date(stamp).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "Time unavailable";
const elapsed = (end, begin) => {
  if (!end || !begin) return "—";
  const s = (Date.parse(end) - Date.parse(begin)) / 1000;
  if (!(s >= 0)) return "—";
  return s < 60
    ? fmt(s, 2) + " s"
    : s < 3600
      ? Math.floor(s / 60) + "m " + Math.floor(s % 60) + "s"
      : Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m";
};
const obj = (map, key, otherwise) => (Object.hasOwn(map, key) ? map[key] : otherwise);
const terminal = (state) =>
  ["failed", "cancelled", "interrupted", "completed", "unavailable"].includes(state);
const tone = (status) => {
  if (
    /^(qualified|verified|completed|accepted|passed|active|adopted|recovered|replicated|healthy|available|connected)$/.test(
      status,
    )
  )
    return "green";
  if (/^(failed|revoked|error|invalid|unavailable|withdrawn)$/.test(status)) return "red";
  if (
    /^(hold|rejected|infeasible|inconclusive|paused|pausing|cancelled|abstained|interrupted|declined|suspended|warning|expired|refused|adverse|cancelling)$/.test(
      status,
    )
  )
    return "orange";
  return "violet";
};
const statusTag = (state) => tag(cap(state), tone(state), state === "completed" ? "check" : "dot");
const modeName = (mode) =>
  obj(
    {
      example: "Recorded example",
      demo: "Demonstration",
      live: "Application",
      native: "Observed workspace",
    },
    mode,
    "Recording",
  );
const demoIcon = (key) =>
  obj(
    {
      archive: "box",
      adaptive: "activity",
      matching: "findings",
      cartons: "layers",
      reuse: "coin",
      context: "layers",
      network: "network",
      discovery: "target",
      routing: "cpu",
      economics: "coin",
      recursion: "replay",
      recovery: "shield",
    },
    key,
    "runs",
  );
const heading = (title, description, actions = "", tags = "") =>
  `<section class="heading"><div><div class="title"><h1>${esc(title)}</h1>${tags}</div>${description ? `<p>${esc(description)}</p>` : ""}</div>${actions ? `<div class="actions">${actions}</div>` : ""}</section>`;
const empty = (name, title, detail, actions = "") =>
  `<div class="empty">${glyph(name, "large")}<h3>${esc(title)}</h3><p>${esc(detail)}</p>${actions ? `<div class="actions">${actions}</div>` : ""}</div>`;
const dl = (rows, extra = "") =>
  `<dl class="details ${extra}">${rows
    .filter((r) => r && r[1] !== undefined && r[1] !== null && r[1] !== "")
    .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`)
    .join("")}</dl>`;
const raw = (label, data) =>
  `<details><summary>${esc(label)}</summary><pre tabindex="0">${esc(JSON.stringify(data, null, 2))}</pre></details>`;
const sub = (label, text) =>
  text ? `<div class="stack tight"><h4>${esc(label)}</h4><p>${esc(text)}</p></div>` : "";
const list = (items) => `<ul>${items.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>`;
const tabs = (action, pairs, current, name) =>
  `<div role="group" aria-label="${esc(name)}" class="tabs">${pairs.map(([v, l]) => `<button aria-pressed="${current === v}" data-act="${action}" data-v="${esc(v)}">${esc(l)}</button>`).join("")}</div>`;

const pages = {
  overview: "Overview",
  map: "Application map",
  runs: "Investigations",
  findings: "Findings",
  network: "Network",
  connections: "Models",
  demos: "Demonstrations",
};
const doc = $("#content"),
  dialog = $("#popup");
let info,
  route,
  historyRows = [],
  run,
  latest,
  generation = 0,
  poll,
  subtitle,
  stale = false,
  sending = false;
let playback = null,
  timer,
  speed = 1,
  chartTab = "measure",
  metric = "",
  stream = "all",
  seen = 6,
  lastFinding = 0;
let toastTimer, restoreFocus;
const offline = document.getElementById("recordings")
  ? readSnapshot($("#recordings").textContent)
  : null;
const applicationCopy = offline?.application || null;
// Each frame is a serialized public snapshot header. Keep the original
// number spelling and event bytes when exporting independently verifiable JSON.
function exportText({ id, seq }) {
  const source = offline.runs.find((r) => r.id === id);
  // Canonical snapshots put "events" first. Only the demo builder adds
  // a trailing LF. Source downloads contain the JSON bytes alone.
  return (
    '{"events":[' +
    source.events.slice(0, seq).join(",") +
    "]," +
    source.frames[seq - 1].slice(1) +
    (applicationCopy ? "" : "\n")
  );
}
const offlineRuns = (offline?.runs || []).map((r) =>
  readSnapshot(exportText({ id: r.id, seq: r.frames.length })),
);
const dataPath = (id) => "/api/runs/" + encodeURIComponent(id);
const urlFor = (id) => "run/" + encodeURIComponent(id);
function toast(message) {
  clearTimeout(toastTimer);
  $("#toast").hidden = false;
  $("#toast").textContent = message;
  toastTimer = setTimeout(() => {
    $("#toast").hidden = true;
  }, 4500);
}
function fault(message = "") {
  stale = Boolean(message);
  const resume = doc.querySelector('[data-act="resume"]');
  if (resume) resume.disabled = stale;
  if (dialog.open && $("#connectionWarning")) $("#connectionWarning").hidden = !stale;
  $("#fault").hidden = !stale;
  $("#fault").innerHTML = stale
    ? `<div class="between"><span>${esc(message)}</span>${btn("retry", "Refresh", "replay", "sm")}</div>`
    : "";
  if (info) host();
}
class ApiError extends Error {}
// Preserve the server's byte digest separately. Re-serializing JS numbers
// can change their spelling or lose precision. This map does not retain views.
const exportHashes = new WeakMap();
async function api(path, payload) {
  if (offline) throw new ApiError("This recording is read-only.");
  let response;
  try {
    response = await fetch(path, {
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
      ...(payload === undefined
        ? {}
        : {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Observatory": info.action_key || "" },
            body: JSON.stringify(payload),
          }),
    });
  } catch {
    throw new ApiError(
      payload === undefined
        ? "Connection lost. The last observation may be stale."
        : "No receipt. Check history before retrying. An operation may still be active.",
    );
  }
  const data = await response
    .text()
    .then(readSnapshot)
    .catch(() => null);
  if (!response.ok || !data)
    throw new ApiError(data?.error || "The service could not confirm this operation.");
  const sha = response.headers.get("X-libRSI-Export-SHA256");
  if (/^[0-9a-f]{64}$/.test(sha || "") && typeof data === "object") exportHashes.set(data, sha);
  return data;
}
function show(title, html) {
  stopPlay();
  if (run && playback != null) present();
  $("#popup").innerHTML =
    `<div class="dialogTitle"><h2 id="dialogTitle">${esc(title)}</h2>${iconBtn("close", "close", "Close")}</div><div class="dialogBody"><div hidden class="notice" role="alert" id="modalError"></div><div id="connectionWarning" class="notice" role="status" ${stale && run ? "" : "hidden"}>The connection needs attention. This snapshot may be stale.</div>${html}</div>`;
  if (!dialog.open) {
    restoreFocus = document.activeElement;
    dialog.showModal();
  }
  dialog.scrollTop = 0;
  (dialog.querySelector("[autofocus]") || dialog.querySelector("button")).focus({
    preventScroll: true,
  });
}
const errorText = (e) =>
  e instanceof ApiError
    ? e.message
    : "The view is unavailable. Refresh the workspace and inspect the last saved report.";
function problem(e) {
  const message = errorText(e);
  if (dialog.open && $("#modalError")) {
    $("#modalError").hidden = false;
    $("#modalError").textContent = message;
    dialog.scrollTop = 0;
  } else fault(message);
}
function menu(open = !$("#rail").classList.contains("open")) {
  $("#rail").classList.toggle("open", open);
  $("#menu")?.setAttribute("aria-expanded", String(open));
  $("#veil").hidden = !open;
  $(".shell").inert = open;
  if (open) $(".brand").focus();
}
function host() {
  const title = applicationCopy
    ? "Offline copy"
    : offline
      ? "Offline replay"
      : stale
        ? "Data unavailable"
        : info.workspace;
  const status = applicationCopy
    ? "No host connection"
    : offline
      ? "Read-only copy"
      : stale
        ? "Refresh to reconnect"
        : info.readonly
          ? "Read-only monitoring"
          : "Local service online";
  $("#railEnd").innerHTML =
    `${offline ? "" : `<button class="nav" data-act="connect">${ico("guide")}Integration guide</button>`}
    <div class="pair host ${stale ? "stale" : ""}">${applicationCopy ? ico("save") : `<i class="dot"></i>`}<div><b>${esc(title)}</b><small>${esc(status)}</small></div></div>`;
}
function copyLinks() {
  const endpoint = urlFor(applicationCopy);
  const count = offlineRuns[0].seq;
  const nav = (action, label, icon) =>
    `<button class="nav" data-act="${action}">${ico(icon)}${label}</button>`;
  return `<div class="eyebrow">Saved investigation</div>
      ${count > 1 ? go(endpoint + "?at=1", "First step", "replay", "nav") : ""}
      ${go(endpoint, count > 1 ? "Last saved step" : "Saved step", "runs", "nav")}
      <div class="eyebrow">Inspect this step</div>
      ${nav("plan", "Investigation plan", "target")}
      ${nav("bill", "Resource use", "cpu")}
      ${nav("export", "Check or export", "save")}
      <div class="scopeNote"><p>This file includes one investigation. Related journals remain with the host.</p></div>`;
}
function shell() {
  const examples =
    route === "demo-history" ||
    route === "demos" ||
    ["retrieval", "workers"].includes(route) ||
    (route === "run" && !applicationCopy && (offline || ["demo", "example"].includes(run?.mode)));
  const current = examples ? "demos" : route === "run" ? "runs" : route;
  $("#pages").innerHTML = applicationCopy
    ? copyLinks()
    : Object.entries(pages)
        .filter(([k]) =>
          offline
            ? k === "demos"
            : (k !== "connections" || info.features.connections) &&
              (k !== "map" || info.features.application_map),
        )
        .map(
          ([key, title]) =>
            `${key === "overview" ? '<div class="eyebrow">Workspace</div>' : key === "demos" ? '<div class="eyebrow">Learn</div>' : ""}
    <a href="#${key}" class="nav" ${current === key ? 'aria-current="page"' : ""}>${ico(key)}${title}</a>`,
        )
        .join("");
  host();
  const title =
    route === "run"
      ? examples
        ? "Demonstration"
        : "Investigation"
      : route === "demo-history"
        ? "Demonstration history"
        : ["retrieval", "workers"].includes(route)
          ? "Archived study"
          : obj(pages, route, "Overview");
  $("#mast").innerHTML =
    `<div class="crumbs"><button class="iconBtn" data-act="menu" id="menu" aria-label="Open navigation" aria-expanded="false">${ico("menu")}</button>
    <span class="wide pair sub">${ico("work")} ${applicationCopy ? "Saved evidence" : offline ? "Offline archive" : examples ? "Learn" : "Workspace"}</span>${ico("right", "wide")}<b>${title}</b></div>
    <div class="row">${
      info.readonly
        ? tag(applicationCopy ? "Offline · read only" : "Read only", "", "eye")
        : examples
          ? go("overview", "Workspace", "work")
          : workspace.hasTarget()
            ? btn("new", "New investigation", "plus", "primary")
            : btn("connect", "Connect application", "connections", "primary")
    }</div>`;
  document.title = title + " · libRSI Observatory";
}

/* Plot measured points and cumulative invoices only. No interpolation of
   missing measurements and no decision threshold or eligibility logic here. */
const resources = {
  cost_usd: "Cost (USD)",
  scenario_usd: "Illustrative cost (USD)",
  prepaid_usd: "Prepaid (USD)",
  fixture_calls: "Simulated calls",
  fixture_tokens: "Simulated tokens",
  sqlite_commits: "SQLite commits",
  proposer_calls: "Proposer calls",
  adapter_calls: "Adapter calls",
  application_calls: "Application calls",
  dollars: "Dollars",
  compute_units: "Compute units",
  model_calls: "Model calls",
  tokens: "Tokens",
  evaluations: "Evaluations",
  seconds: "Seconds",
  memory_mb: "Memory (MB)",
};
const labelFor = (k) => obj(resources, k, cap(k));
const exact = (v) => {
  if (v instanceof RecordedQuantity) return String(v);
  if (!Number.isFinite(v)) return "Unknown";
  const pretty = fmt(v, 5);
  return Number(pretty.replaceAll(",", "")) === v ? pretty : String(v);
};
const valueFor = (k, v) => (k.endsWith("_usd") ? money(v) : exact(v));
const isLimit = (k, use) => k === "candidate_limit" && use[k] == null;
const isFinding = (e) => ["finding", "decision", "result"].includes(e.kind);
const isTrial = (e) => e.kind === "experiment";
const findings = (events) =>
  events.filter(
    (e, i) =>
      isFinding(e) &&
      !(
        e.kind === "result" &&
        events[i - 1]?.kind === "finding" &&
        events[i - 1]?.title === e.title
      ),
  );
const measurements = (r) => r.events.filter((e) => e.sample && Number.isFinite(e.sample.value));
function spendRows(r) {
  const limits = r.plan.limits,
    use = r.usage;
  return [...new Set([...Object.keys(limits), ...Object.keys(use)])].map((k) => [
    labelFor(k),
    isLimit(k, use)
      ? "Up to " + valueFor(k, limits[k])
      : valueFor(k, use[k]) + (limits[k] != null ? " of " + valueFor(k, limits[k]) : ""),
  ]);
}
function stats(r) {
  const out = r.outcome,
    usage = r.usage,
    limit = r.plan.limits;
  const evals = usage.evaluations,
    calls = usage.model_calls;
  const stat = (icon, label, value, unit, note, css = "") =>
    `<div class="stat"><span class="pair">${ico(icon)}${esc(label)}</span><b class="${css}">${value}${unit ? ` <em>${esc(unit)}</em>` : ""}</b><small>${esc(note)}</small></div>`;
  const time = stat(
    "clock",
    "Elapsed time",
    elapsed(r.updated, r.started),
    "",
    terminal(r.state) ? "Recorded duration" : "At last observation",
  );
  const use = modelUse(r);
  const cost = r.unconfirmed_model_use
    ? stat("coin", "Model cost", "Pending", "", "Usage unconfirmed")
    : stat(
        "coin",
        use?.charges === "unknown"
          ? "Cost reserved"
          : use?.charges === "estimated"
            ? "Estimated cost"
            : "Cost recorded",
        usage.cost_usd != null ? money(usage.cost_usd) : limit.cost_usd === 0 ? "$0 cap" : "—",
        "",
        use?.charges === "unknown"
          ? "Actual charge unknown"
          : calls != null
            ? fmt(calls) + " model call" + (calls === 1 ? "" : "s")
            : limit.model_calls === 0
              ? "No inference authorized"
              : "Usage unconfirmed",
      );
  const checks =
    evals != null || limit.evaluations != null
      ? stat(
          "runs",
          "Evaluations",
          fmt(evals),
          limit.evaluations ? " / " + fmt(limit.evaluations) : "",
          elapsed(r.updated, r.started) + " elapsed",
        )
      : stat("runs", "Experiments", fmt(r.events.filter(isTrial).length), "", "Observed so far");
  const qual = r.plan.key === "archive" && teaching.lesson(r) && out?.evidence?.qualification;
  let metrics;
  if (r.mode === "native") {
    const event = r.events.at(-1),
      ev = event.evidence || {};
    const count = stat("activity", "Events", fmt(r.seq), "", "In this snapshot");
    const used = Object.keys(usage).find((k) => usage[k] > 0) || Object.keys(limit)[0];
    const bill = used
      ? stat(
          "cpu",
          labelFor(used),
          fmt(usage[used]),
          limit[used] ? " / " + fmt(limit[used]) : "",
          "Reported by host",
        )
      : stat("eye", "Scope", "Local", "", "Read-only journal");
    metrics =
      count +
      (ev.actions != null
        ? stat("layers", "Actions", fmt(ev.actions), "", "Requested") +
          stat("clock", "Pending", fmt(ev.pending), "", "Unsettled work")
        : stat("runs", "Experiments", fmt(r.events.filter(isTrial).length), "", "Recorded") +
          stat(
            "findings",
            "Decisions",
            fmt(r.events.filter((e) => e.kind === "decision").length),
            "",
            "Recorded",
          )) +
      bill;
  } else if (qual && qual.metrics?.bytes?.baseline > 0) {
    const scores = qual.metrics.bytes,
      pct = (100 * scores.mean) / scores.baseline;
    metrics =
      stat("baseline", "Baseline", fmt(scores.baseline / 1000, 2), "kB", "Level 1 · fresh logs") +
      stat(
        "done",
        qual.accepted ? "Verified size" : "Tested size",
        fmt(scores.candidate / 1000, 2),
        "kB",
        out.verified.split(" ·")[0] + " · " + fmt(scores.n) + " paired checks",
      ) +
      stat(
        "trend",
        pct >= 0 ? "Size reduction" : "Size increase",
        ico(pct >= 0 ? "down" : "up") + fmt(Math.abs(pct), 1) + "%",
        "",
        fmt(Math.abs(scores.mean) / 1000, 2) +
          " kB " +
          (pct >= 0 ? "saved" : "added") +
          " per file",
        pct >= 0 ? "good" : "danger",
      ) +
      checks;
  } else {
    metrics =
      checks +
      stat(
        "findings",
        "Findings",
        fmt(findings(r.events).length),
        "",
        fmt(r.seq) + " recorded events",
      ) +
      (usage.scenario_usd != null || limit.scenario_usd != null
        ? stat(
            "coin",
            "Illustrative cost",
            money(usage.scenario_usd),
            "",
            "Synthetic price schedule",
          )
        : usage.prepaid_usd != null || limit.prepaid_usd != null
          ? stat("coin", "Prepaid cost", money(usage.prepaid_usd), "", "Host valuation")
          : usage.compute_units != null || limit.compute_units != null
            ? stat(
                "cpu",
                "Compute units",
                fmt(usage.compute_units),
                limit.compute_units ? " / " + fmt(limit.compute_units) : "",
                limit.compute_units ? "Authorized ceiling" : "Reported by host",
              )
            : stat(
                "chart",
                "Measurements",
                fmt(measurements(r).length),
                "",
                "Plotted observations",
              )) +
      (evals == null && limit.evaluations == null
        ? time
        : usage.cost_usd == null && limit.cost_usd == null
          ? stat("chart", "Events", fmt(r.seq), "", "Recorded by the host")
          : cost);
  }
  return `<section aria-label="Investigation metrics" class="stats">${metrics}</section>`;
}
function chart(r, resourcesOnly = false) {
  const samples = resourcesOnly ? [] : measurements(r),
    archive = r.plan.key === "archive" && !!teaching.lesson(r),
    metrics = [
      ...new Set(
        samples.map((e) => JSON.stringify([e.sample.metric, e.sample.unit, e.sample.direction])),
      ),
    ];
  const budgets = [
    ...new Set([
      "compute_units",
      "evaluations",
      "cost_usd",
      "tokens",
      "model_calls",
      ...Object.keys(r.usage),
    ]),
  ].filter((k) => r.events.some((e) => Number.isFinite(e.usage?.[k])));
  // Only the registered archive method binds these sample events to the same files.
  // Ordinary samples have no case identities. Their labels cannot establish a control.
  const base =
    archive &&
    samples.find(
      (e) =>
        e.sample.phase === "baseline" &&
        e.evidence?.panel === "development" &&
        e.evidence.level === 1,
    );
  const peers = base
    ? samples.filter(
        ({ sample: s, seq, evidence }) =>
          seq > base.seq &&
          evidence?.panel === "development" &&
          s.phase === "candidate" &&
          s.metric === base.sample.metric &&
          s.unit === base.sample.unit &&
          s.direction === base.sample.direction,
      )
    : [];
  const axes = base
    ? budgets.filter(
        (k) => Number.isFinite(base.usage?.[k]) && peers.some((e) => e.usage?.[k] > base.usage[k]),
      )
    : [];
  if (chartTab === "gain" && !axes.length) chartTab = "measure";
  if (!metrics.length && budgets.length) chartTab = "usage";
  const choose = chartTab === "measure" ? metrics : chartTab === "gain" ? axes : budgets;
  const selected = choose.includes(metric) ? metric : choose[0];
  const groups = samples.filter(
    (e) => JSON.stringify([e.sample.metric, e.sample.unit, e.sample.direction]) === selected,
  );
  const series = (k) => {
    if (chartTab !== "measure") return labelFor(k);
    const [name, unit, direction] = JSON.parse(k);
    return [name, unit, direction === "min" ? "lower is better" : "higher is better"]
      .filter(Boolean)
      .join(" · ");
  };
  const options =
    choose.length < 2
      ? ""
      : `<select id="metric" aria-label="Plot series">${choose.map((k) => `<option value="${esc(k)}" ${selected === k ? "selected" : ""}>${esc(series(k))}</option>`).join("")}</select>`;
  const m = groups[0]?.sample,
    invoice = chartTab === "usage",
    benefit = chartTab === "gain";
  const points = [];
  let baseline, subtitle, footer;
  if (invoice) {
    let prev = NaN;
    for (const e of r.events) {
      const value = e.usage?.[selected];
      if (Number.isFinite(value) && value !== prev) {
        prev = value;
        points.push({
          event: e,
          label: "#" + e.seq,
          value,
          caption: "Event " + e.seq + " · " + e.title,
          text: valueFor(selected, value),
        });
      }
    }
    subtitle = selected ? labelFor(selected) : "Usage";
    footer = "Cumulative totals at each reported change";
  } else if (benefit) {
    for (const e of [base, ...peers]) {
      if (!Number.isFinite(e.usage?.[selected])) continue;
      const s = e.sample;
      const value = (s.value - base.sample.value) * (s.direction === "min" ? -1 : 1);
      points.push({
        event: e,
        label: valueFor(selected, e.usage[selected]),
        caption:
          s.label +
          " · " +
          valueFor(selected, e.usage[selected]) +
          " " +
          labelFor(selected).toLowerCase(),
        value,
        text: exact(value) + " " + s.unit,
      });
    }
    subtitle = base ? "Bytes saved per file" : "Comparison";
    baseline = 0;
    footer = selected
      ? "Compared with level 1 on the same 10 files. Horizontal axis shows cumulative " +
        labelFor(selected).toLowerCase() +
        " in search order."
      : "Cumulative cost unavailable";
  } else {
    for (const e of groups) {
      const s = e.sample;
      if (archive && s.phase === "qualification") continue;
      if (s.phase === "baseline" && baseline == null) baseline = s.value;
      points.push({
        event: e,
        label: s.label,
        caption: s.label + " · " + cap(s.phase),
        value: archive ? s.value / 1000 : s.value,
        text: exact(s.value) + " " + s.unit,
      });
    }
    if (archive && baseline != null) baseline /= 1000;
    else if (!archive) baseline = undefined;
    subtitle = m
      ? m.metric + (m.unit ? " (" + (archive ? "kB" : m.unit) + ")" : "")
      : "Measurements";
    footer = archive
      ? "Mean of 10 development files per level. Lower is better. The dashed line is level 1."
      : m
        ? (m.direction === "min" ? "Lower" : "Higher") +
          " is better. Values are shown in recorded order. A shared scale alone cannot establish a gain."
        : "Recorded observations";
  }
  const modes =
    !metrics.length && budgets.length
      ? [["usage", "Resources"]]
      : [
          ["measure", "Performance"],
          ["usage", "Resources"],
        ];
  if (axes.length) modes.push(["gain", "Size saved"]);
  const phase = points.length
    ? `<div class="legend"><span class="pair tight"><i></i>${esc(subtitle)}</span>${baseline != null ? '<span class="pair tight"><i class="base"></i>Baseline</span>' : ""}</div>${options}
    <div id="plot"></div><div id="tip" class="tip" hidden></div>
    <div class="chartFoot"><small>${esc(footer)}</small>${btn("data", "View data", "layers", "link")}</div>`
    : empty(
        invoice ? "cpu" : "chart",
        terminal(r.state) ? "No comparable series" : "Waiting for measurements",
        invoice
          ? "No resource totals are available in this snapshot."
          : "Select an activity below to inspect the available evidence.",
        r.usage && Object.keys(r.usage).length && !invoice
          ? btn("chart", "See resource use", "cpu", "sm", "usage")
          : "",
      );
  plotState = { points, baseline, subtitle, invoice, benefit, archive, selected };
  return `<section class="card chart" aria-label="Investigation plot"><div class="cardTitle"><h2>${invoice ? "Resource use" : benefit ? "Size saved" : archive ? "Development results" : "Observations"}</h2>${tabs("chart", modes, chartTab, "Chart view")}</div>${phase}</section>`;
}
let plotState;
function comparisons({ points }, target) {
  const min = Math.min(0, ...points.map((p) => p.value)),
    max = Math.max(0, ...points.map((p) => p.value));
  // Use a common zero for all bars, preserving the sign of observed changes.
  const at = (value) => Math.max(0, Math.min(100, ((value - min) / (max - min || 1)) * 100));
  const zero = at(0);
  // Registered goal runners emit the exact development means again on their
  // branch finding. Do not attach a verdict to an unrelated point by name.
  const outcomes = new Map();
  if (run.mode === "live" && run.plan.key.startsWith("goal-")) {
    const unique = new Map();
    for (const p of points) {
      if (p.event.source !== "IntakeComparison" || p.event.sample.phase !== "candidate") continue;
      unique.set(p.label, unique.has(p.label) ? null : p.event);
    }
    for (const e of run.events) {
      if (e.kind !== "finding" || e.source !== "InvestigationResult" || !e.evidence?.branch)
        continue;
      const p = unique.get(e.evidence.alternative);
      if (
        p?.evidence?.means &&
        p.seq < e.seq &&
        JSON.stringify(p.evidence.means) === JSON.stringify(e.evidence.means)
      ) {
        outcomes.set(p.seq, outcomes.has(p.seq) ? null : e);
      }
    }
  }
  target.innerHTML = `<div class="comparisons">${points
    .map((p) => {
      const x = at(p.value),
        stage = p.event.sample.phase;
      const finding = stage === "candidate" && outcomes.get(p.event.seq);
      const denied = finding?.disposition === "rejected";
      const phase = obj(
        {
          baseline: "Baseline",
          candidate: "Candidate",
          qualification: "Qualification",
          monitor: "Monitoring",
        },
        stage,
        "Observed",
      );
      const color = denied ? "#b95b23" : stage === "baseline" ? "#7888a7" : "#705ce6";
      const note = finding?.disposition ? cap(finding.disposition) : phase;
      return `<div class="compare">
      <button class="measure" data-act="event" data-v="${p.event.seq}">
      <span><b>${esc(p.label)}</b><small>#${p.event.seq} · ${esc(note)}</small></span>
      <svg viewBox="0 0 100 14" preserveAspectRatio="none" aria-hidden="true">
        <rect x="0" y="3" width="100" height="8" rx="2" fill="#f1f2f8"/>
        <rect x="${Math.min(x, zero)}" y="3" width="${Math.abs(x - zero)}" height="8" rx="1.7" fill="${color}"/>
        <path d="M${zero} 1v12" stroke="#7b839a" stroke-width="1" vector-effect="non-scaling-stroke"/>
      </svg><b>${esc(exact(p.value))}</b>
      </button>
      ${denied ? btn("event", "Why it failed", "help", "link", finding.seq) : ""}
    </div>`;
    })
    .join("")}</div>`;
}
function draw() {
  const target = $("#plot");
  if (!target || !plotState) return;
  const { points, baseline, subtitle, archive, invoice, benefit } = plotState;
  if (!archive && !invoice && !benefit) {
    comparisons(plotState, target);
    return;
  }
  const w = Math.max(target.clientWidth, 226),
    h = w < 410 ? 190 : w < 560 ? 205 : 225;
  const values = points.map((p) => p.value);
  if (baseline != null) values.push(baseline);
  if (invoice) values.push(0);
  const bottom = Math.min(...values),
    top = Math.max(...values);
  const delta = top - bottom || Math.abs(top) * 0.25 || 1,
    raw = delta / 4,
    factor = 10 ** Math.floor(Math.log10(raw));
  const step =
    ([1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((v) => v * factor >= raw) || 10) * factor;
  const lo = Math.floor(bottom / step) * step,
    hi = bottom === top ? lo + step * 2 : Math.ceil(top / step) * step;
  const steps = Math.round((hi - lo) / step);
  if (!(steps >= 1 && steps <= 16 && hi > lo)) {
    target.innerHTML =
      '<p class="note">Cannot scale these values reliably. Use View data for the exact observations.</p>';
    return;
  }
  const ticks = Array.from({ length: steps + 1 }, (_, i) => lo + i * step);
  const num = (n) =>
    Math.abs(n) > 99999 || (n !== 0 && Math.abs(n) < 0.001) ? n.toExponential(1) : fmt(n, 5);
  const left = Math.min(
    w * 0.25,
    Math.max(28, Math.max(...ticks.map((v) => num(v).length)) * 7 + 10),
  );
  const right = w - (invoice ? 18 : archive && !benefit ? 23 : 27);
  const y = (v) => 16 + (h - 54) * ((hi - v) / (hi - lo));
  const axis = points.map((p, i) =>
    benefit ? p.event.usage[plotState.selected] : invoice ? p.event.seq : i,
  );
  const scaled = axis.at(-1) > axis[0] && axis.every((n, i) => i === 0 || n > axis[i - 1]);
  if (!scaled && benefit) {
    comparisons(plotState, target);
    return;
  }
  const x = (i) =>
    points.length === 1
      ? (left + right) / 2
      : left +
        (right - left) *
          (scaled ? (axis[i] - axis[0]) / (axis.at(-1) - axis[0]) : i / (points.length - 1));
  const path = points
    .map((p, i) =>
      invoice && i ? `H${x(i)}V${y(p.value)}` : `${i ? "L" : "M"}${x(i)} ${y(p.value)}`,
    )
    .join(" ");
  const every = Math.ceil(
    points.length / Math.max(2, Math.floor((right - left) / (archive ? 43 : 72)) + 1),
  );
  const skip = Math.max(every, 1);
  let lastLabel = -Infinity;
  const line = archive || invoice || benefit;
  target.innerHTML = `<svg class="plot" viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(subtitle)}">
  <defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
    <stop offset="0%" stop-color="#7561ee" stop-opacity=".22"/><stop offset="100%" stop-color="#7561ee" stop-opacity=".015"/>
  </linearGradient></defs>
  ${ticks.map((v) => `<path d="M${left} ${y(v)}H${right}" stroke="#e9ebf2"/><text x="${left - 10}" y="${y(v) + 4}" text-anchor="end">${num(v)}</text>`).join("")}
  ${baseline != null ? `<path d="M${left} ${y(baseline)}H${right}" stroke="#929db6" stroke-width="1.35" stroke-dasharray="5 5"/>` : ""}
  ${line ? `<path d="${path}V${y(lo)}H${x(0)}Z" fill="url(#fill)"/><path d="${path}" stroke="#6551e8" stroke-width="2.8" stroke-linejoin="round" fill="none"/>` : ""}
  ${points
    .map((p, i) => {
      const tx = x(i),
        ty = y(p.value),
        label = archive && !invoice && !benefit ? p.label.replace("Level ", "L") : p.label;
      const selected = i === points.length - 1;
      const name = label.length > (w < 520 ? 7 : 11) ? "#" + p.event.seq : label;
      const spacing = archive && !invoice ? 28 : 58;
      const showLabel =
        selected || (!(i % skip) && tx > lastLabel + spacing && tx < right - spacing);
      if (showLabel) lastLabel = tx;
      return `<g class="point" data-act="event" data-v="${p.event.seq}" tabindex="0" role="button" aria-label="${esc(p.caption + " · " + p.text)}">
      ${!line ? `<path d="M${tx} ${y(Math.min(hi, Math.max(lo, 0)))}V${ty}" stroke="#dfdbfd" stroke-width="${Math.min(((right - left) / points.length) * 0.36, 30)}"/>` : ""}
      <circle class="halo" cx="${tx}" cy="${ty}" r="10" fill="#e6e1ff" opacity="${selected ? 1 : 0}"/>
      <circle class="pin" cx="${tx}" cy="${ty}" r="${selected ? 5 : 4}" fill="${selected ? "#5745db" : "white"}" stroke="#6551e8" stroke-width="2.4"/>
      <circle cx="${tx}" cy="${ty}" r="13" fill="transparent"/>
      ${showLabel ? `<text x="${tx}" y="${h - 13}" text-anchor="middle">${esc(name)}</text>` : ""}</g>`;
    })
    .join("")}</svg>`;
}
function hover(point) {
  const tip = $("#tip");
  if (!tip) return;
  if (!point) {
    tip.hidden = true;
    return;
  }
  const p = plotState.points.find((p) => p.event.seq == point.dataset.v);
  if (!p) return;
  tip.innerHTML = `<small>${esc(p.caption)}</small><b>${esc(p.text)}</b>`;
  tip.hidden = false;
  const parent = $(".chart").getBoundingClientRect(),
    pos = point.querySelector("circle").getBoundingClientRect();
  tip.style.left =
    Math.max(
      4,
      Math.min(
        parent.width - tip.offsetWidth - 4,
        pos.left - parent.left - tip.offsetWidth / 2 + 10,
      ),
    ) + "px";
  tip.style.top = Math.max(4, pos.top - parent.top - tip.offsetHeight - 5) + "px";
}

function budget(r) {
  const caps = r.plan.limits,
    used = r.usage;
  const positive = Object.keys(caps).filter(
    (k) =>
      Number.isFinite(caps[k]) &&
      caps[k] > 0 &&
      (used[k] == null || Number.isFinite(used[k])) &&
      !isLimit(k, used),
  );
  const bars = positive
    .slice(0, 3)
    .map((k) => {
      const value = used[k],
        limit = caps[k];
      return `<div class="between note"><span>${esc(labelFor(k))}</span><span><b class="${value > limit ? "danger" : ""}">${esc(valueFor(k, value))}</b> / ${esc(valueFor(k, limit))}</span></div>
    <progress class="bar" aria-label="${esc(labelFor(k))}" ${value != null ? `value="${value}"` : ""} max="${limit}"></progress>`;
    })
    .join("");
  return `<section class="card budget"><div class="cardTitle"><h2>Resource budget</h2>${btn("plan", "Method", "", "link")}</div>
  ${bars}
  ${[...Object.values(caps), ...Object.values(used)].some((v) => v instanceof RecordedQuantity) ? '<p class="note">Large values are excluded from charts. Check the original figures in the JSON export.</p>' : ""}
  ${dl(
    [...new Set([...positive.slice(3), ...Object.keys(used), ...Object.keys(caps)])]
      .filter((k) => !positive.slice(0, 3).includes(k) && (k in used || k in caps))
      .map((k) => [
        labelFor(k),
        isLimit(k, used)
          ? "Up to " + valueFor(k, caps[k])
          : valueFor(k, used[k]) + (caps[k] != null ? " / " + valueFor(k, caps[k]) : ""),
      ]),
    "compact",
  )}
    ${r.mode === "native" && !Object.keys(used).length ? '<p class="note">This checkpoint carries no usage totals.</p>' : ""}
  ${r.unconfirmed_model_use ? '<p class="notice">Last settled totals only. Check any outstanding model charge.</p>' : r.state === "completed" ? "" : playback != null ? '<p class="note line">Only charges known at this step are included.</p>' : '<p class="note line">Unsettled work can still incur charges.</p>'}
  <div class="line">${btn("bill", "All resources", "cpu", "link")}</div></section>`;
}
function issue(r) {
  const last = r.events.at(-1);
  if (playback != null) {
    return (
      last.next_step ||
      last.limitation ||
      "This view shows the evidence saved at this step. Playback cannot restart work."
    );
  }
  if (r.state === "paused" && (info.readonly || r.mode === "native"))
    return "Only the owning host can resume or cancel this investigation.";
  return r.state === "paused"
    ? "Resume or cancel to continue."
    : r.state === "cancelling"
      ? "Waiting for work already dispatched."
      : r.state === "pausing"
        ? "Waiting for a safe place to pause."
        : last.next_step || last.limitation || "No action required.";
}
function decision(r) {
  const out = r.outcome,
    last = r.events.at(-1),
    result = out || last;
  return `<section class="card decision">
    <div class="cardTitle"><h2>${ico(out ? "findings" : "activity", "accent")}${out ? (r.mode === "native" ? "Host outcome" : "Key finding") : terminal(r.state) ? "Last observation" : playback != null || applicationCopy ? "Recorded activity" : "Current activity"}</h2>
    ${out ? statusTag(out.decision) : statusTag(r.state)}</div>
    <h3>${esc(result.title)}</h3><p>${esc(out?.summary || last.detail)}</p>
    ${
      out
        ? dl(
            [
              ["Verification", out.verified],
              ["Authorization", out.approved],
              ["In use", out.active],
            ],
            "line",
          )
        : `<div class="line stack tight"><h4>${terminal(r.state) ? "Status" : playback != null ? "At this step" : "Up next"}</h4><p>${esc(issue(r))}</p></div><br>`
    }
    <button class="link" data-act="event" data-v="${last.seq}">${out ? "Inspect evidence" : "Inspect activity"} ${ico("arrow")}</button></section>`;
}
const entryStyle = {
  plan: ["target", ""],
  stage: ["layers", "blue"],
  status: ["activity", "gray"],
  experiment: ["runs", "blue"],
  finding: ["findings", ""],
  decision: ["shield", ""],
  result: ["done", "green"],
  routing: ["cpu", ""],
  network: ["network", "blue"],
  checkpoint: ["replay", "gray"],
};
function eventItem(e, r) {
  const [icon, shade] = obj(entryStyle, e.kind, ["file", "gray"]);
  const detail = e.actor || e.disposition || e.sample?.phase || e.kind;
  const title =
    e.kind === "result" && r.events[e.seq - 2]?.title === e.title
      ? "Decision recorded · " + cap(e.disposition)
      : e.title;
  return `<button class="listItem" data-act="event" data-v="${e.seq}">
    ${glyph(icon, e.disposition && tone(e.disposition) === "orange" ? "orange" : shade)}
    <span class="grow"><span class="itemTitle">${esc(title)}</span>
    <small>#${e.seq} · ${esc(cap(e.kind))}${detail === e.kind ? "" : " · " + esc(cap(detail))}</small></span>
    ${e.sample ? `<b class="note wide">${esc(exact(e.sample.value) + " " + e.sample.unit)}</b>` : ""}
    ${e.at && r.started ? `<small>+${elapsed(e.at, r.started)}</small>` : ""}${ico("right")}</button>`;
}
function activity(r) {
  const rows = (
    stream === "trials"
      ? r.events.filter(isTrial)
      : stream === "findings"
        ? findings(r.events)
        : stream === "network"
          ? r.events.filter((e) => e.kind === "network")
          : r.events
  )
    .slice()
    .reverse();
  const choices = [
    ["all", "All"],
    ["trials", "Experiments"],
    ["findings", "Findings"],
  ];
  if (r.events.some((e) => e.kind === "network")) choices.push(["network", "Network"]);
  return `<section class="card" id="activity"><div class="cardTitle"><h2>Activity <span class="counter">${rows.length}</span></h2>
    ${tabs("filter", choices, stream, "Activity filter")}</div>
    ${
      !rows.length
        ? empty(
            "activity",
            "No " + (stream === "trials" ? "experiments" : stream) + " here",
            "This part of the timeline has no matching events.",
          )
        : `<div class="list">${rows
            .slice(0, seen)
            .map((e) => eventItem(e, r))
            .join("")}</div>`
    }
    ${seen < rows.length ? `<div class="line">${btn("more", "Show more activity", "", "link")}</div>` : ""}
    </section>`;
}
function playbar() {
  const end = latest.seq;
  return `<div class="playNote">Viewing saved steps. Moving through them runs no experiments or models.</div><section class="controls" aria-label="Saved steps"><div class="pair">
    ${iconBtn("prev", "prev", "Previous event", playback <= 1)}
    ${iconBtn("play", timer ? "pause" : "play", timer ? "Pause playback" : "Play recording")}
    ${iconBtn("next", "next", "Next event", playback >= end)}</div>
    <input aria-label="Event position" type="range" id="scrub" min="1" max="${end}" value="${playback}">
    <span class="note pos">${playback} of ${end}</span>
    <select id="speed" aria-label="Playback speed">${[0.5, 1, 2, 4, 8].map((s) => `<option value="${s}" ${s === speed ? "selected" : ""}>${s}×</option>`).join("")}</select>
    ${btn("end", applicationCopy ? "Last saved step" : "Show latest step", "close", "sm")}</section>`;
}
function runButtons(r) {
  if (playback != null)
    return btn("plan", "Method", "target") + btn("export", "Export through step " + r.seq, "save");
  const closed = terminal(r.state);
  let buttons =
    (closed || applicationCopy) && r.seq > 1 ? btn("replay", "Review saved steps", "replay") : "";
  buttons += btn("export", "Export evidence", "save");
  const fromDemo = teaching.lesson(r);
  if (!info.readonly && r.mode !== "native") {
    if (!closed) {
      if (["running", "paused", "pausing"].includes(r.state)) {
        buttons +=
          r.state === "running"
            ? btn("pause", "Pause", "pause")
            : btn("resume", "Resume", "play", "primary", "", stale);
      }
      if (r.state !== "cancelling") buttons += btn("cancel", "Cancel", "stop", "danger");
    } else if (fromDemo) buttons += btn("demo", "Review a new run", "play", "primary", r.plan.key);
  }
  return buttons;
}
// A poll can replace the live page while its older evidence is open in a
// modal. Keep the trigger, including which copy of the event was selected.
function retainFocus(render) {
  const modal = dialog.open;
  const el = modal ? restoreFocus : document.activeElement;
  if (!el || !doc.contains(el)) return render();
  const action = el.dataset.act,
    value = el.dataset.v,
    href = el.getAttribute("href");
  const inPlot = Boolean(el.closest("#plot"));
  const cls = el.getAttribute("class") || "";
  const id = el.id;
  render();
  if (el.isConnected) return;
  const hits = Array.from(doc.querySelectorAll("button,[tabindex],input,select,a,summary")).filter(
    (n) =>
      id
        ? n.id === id
        : href
          ? href === n.getAttribute("href")
          : action
            ? n.dataset.act === action && n.dataset.v === value
            : n.tagName === "SUMMARY" &&
              el.tagName === "SUMMARY" &&
              el.textContent === n.textContent,
  );
  const match =
    hits.find(
      (n) => (n.getAttribute("class") || "") === cls && Boolean(n.closest("#plot")) === inPlot,
    ) ||
    hits[0] ||
    (["pause", "resume"].includes(action) &&
      doc.querySelector('[data-act="pause"],[data-act="resume"]')) ||
    doc;
  if (modal) restoreFocus = match;
  else match.focus({ preventScroll: true });
}
function preserve(html) {
  retainFocus(() => {
    doc.innerHTML = html;
    draw();
  });
}
function present() {
  const r = run;
  const snapshot = playback != null;
  if (applicationCopy)
    for (const link of document.querySelectorAll("#pages a")) {
      const first = link.hash.endsWith("?at=1");
      if ((first && snapshot && r.seq === 1) || (!first && r.seq === latest.seq))
        link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
  const scope = snapshot
    ? tag("Saved step " + r.seq, "violet", "replay")
    : tag(
        modeName(r.mode),
        r.mode === "live" ? "green" : "violet",
        r.mode === "live" ? "activity" : r.mode === "native" ? "eye" : "demos",
      );
  const rich = trace.read(r);
  const badge =
    rich || snapshot || r.mode === "example" || !terminal(r.state) ? "" : statusTag(r.state);
  const observed =
    r.mode === "native"
      ? `<p class="notice info">${esc(r.limitation || "Read-only native records. This view cannot control the host.")}</p><br>`
      : route === "overview" && info.features.native
        ? `<div class="between notice info"><span class="pair">${ico("eye")}A local workspace is attached.</span>${go("runs", "Inspect journals", "arrow", "link")}</div><br>`
        : "";
  const last = r.events.at(-1);
  const note = [
    !rich &&
      ["interrupted", "failed", "cancelled"].includes(r.state) &&
      (last.detail || "Usage can be incomplete."),
    last.cleanup,
  ]
    .filter(Boolean)
    .map((message) => `<div class="notice">${esc(message)}</div><br>`)
    .join("");
  const summary = heading(
    r.plan.title,
    rich?.subheading || r.plan.objective,
    runButtons(r),
    `<div class="row">${scope}${badge}${applicationCopy && !snapshot ? tag("Saved through step " + r.seq, "", "save") : ""}</div>`,
  );
  if (rich) {
    preserve(summary + (snapshot ? playbar() : "") + note + trace.layout(r, rich));
    document.title = r.plan.title + " · libRSI Observatory";
    return;
  }
  const plan = `<div class="between line"><div class="pair note">${ico("layers")}${esc(teaching.lesson(r) ? "Demonstration history · " + (r.recorded_run || r.id) : r.plan.workload)}</div>
    <div class="row">${btn("plan", "Method & permissions", "target", "link")}</div></div>`;
  preserve(
    summary +
      (snapshot ? playbar() : "") +
      observed +
      note +
      teaching.summary(r) +
      stats(r) +
      networkView.trace(r) +
      `<div class="dashboard">
    ${chart(r)}${decision(r)}${activity(r)}
    <div class="stack loose">${modelPanel(r)}${budget(r)}${r.outcome ? `<section class="card stack"><h2>Next step</h2><p>${esc(r.outcome.next_step)}</p><small>${esc(r.outcome.limitation)}</small></section>` : ""}</div>
    </div>` +
      plan,
  );
  document.title = r.plan.title + " · libRSI Observatory";
}
function inspect(n) {
  const e = run.events.find((item) => item.seq === Number(n));
  if (!e) return;
  const sample = e.sample,
    out = e.outcome;
  const summary = `<div class="row">${tag("#" + n + " · " + cap(e.kind))}${e.disposition ? statusTag(e.disposition) : ""}${e.actor ? tag(e.actor, "violet") : ""}</div>
    <p>${esc(e.detail)}</p>
    ${trace.detail(e, run)}
    ${
      sample
        ? dl([
            ["Measurement", sample.metric],
            ["Setting", sample.label],
            ["Value", exact(sample.value) + " " + sample.unit],
            ["Phase", cap(sample.phase)],
            [
              "Better",
              sample.direction === "min"
                ? "Lower"
                : sample.direction === "max"
                  ? "Higher"
                  : "Not specified",
            ],
          ])
        : ""
    }
    ${
      out
        ? dl([
            ["Baseline", out.baseline],
            ["Observed", out.observed],
            ["Verification", out.verified],
            ["Approval", out.approved],
            ["Active", out.active],
          ])
        : ""
    }
    ${sub("Limitations", e.limitation || out?.limitation)}${sub("Next step", e.next_step || out?.next_step)}
    ${
      Object.keys(e.usage || {}).length
        ? `<div class="stack"><h4>Ledger totals</h4>${dl(
            Object.entries(e.usage).map(([k, v]) => [labelFor(k), valueFor(k, v)]),
            "compact",
          )}</div>`
        : ""
    }
    ${receiptView(out?.evidence?.model_receipt || (e.evidence?.schema === "librsi.model-use/v1" ? e.evidence : null))}
    <div class="stack line">${dl([
      ["Source", e.source || out?.source || "Local supervisor"],
      ["Observed", e.at],
      ["State", cap(e.state)],
      ["Run", run.recorded_run || run.id],
    ])}</div>
    ${Object.keys(out?.evidence || e.evidence || {}).length ? raw("Supporting evidence", out?.evidence || e.evidence) : ""}
    ${raw("Event record", e)}
    <div class="actions foot">${terminal(run.state) || playback != null ? btn("asOf", "View at this point", "clock", "link", n) : ""}${btn("event", "Previous", "back", "", Number(n) - 1, Number(n) <= 1)}${btn("event", "Next event", "right", "", Number(n) + 1, Number(n) >= run.seq)}</div>`;
  show(e.title, summary);
}
function tour() {
  const step = (title, minutes, details, id) => {
    const demo = info.demos.find((d) => d.key === id);
    const saved = historyRows.find(
      (r) => r.plan?.key === id && r.outcome && r.mode === "demo" && teaching.lesson(r),
    );
    const recording = id === "archive" ? info.recording : saved?.id;
    const link = recording ? go(urlFor(recording), "Open recording", "eye", "link") : "";
    const review =
      !recording && demo && !offline
        ? btn(
            "detail",
            info.readonly ? "Read method" : "Review before running",
            "guide",
            "link",
            demo.key,
          )
        : "";
    const study =
      id === "workers" && (!offline || offline.workers)
        ? go("workers", "Inspect the model study", "cpu", "link")
        : "";
    return `<li><div class="stack tight"><div class="between"><h4>${esc(title)}</h4>${tag(minutes + " min")}</div>
      <p>${esc(details)}</p><div class="actions">${link || review || study || "No recording in this copy."}</div></div></li>`;
  };
  show(
    "A seven-minute tour",
    `<p>Return to Demonstrations to continue. ${info.readonly ? "This view only reads saved material." : "Recordings cost no additional experiments. For a new demonstration, review the method and authorize the local work first."}</p>
    <ol class="tour">
    ${step("Check the measurements", 1, "Start with a compression level. Inspect the individual file sizes on ten generated files. Compare the selected level with the original on eight new files. Did anything change in use?", "archive")}
    ${step("See a proposal change", 2, "Follow the SQLite writer. Inspect why the first two proposals missed a deadline and how measured failures informed a timer setting. Separate actual commits from simulated waits.", "adaptive")}
    ${step("Follow a real model call", 2, "Inspect the two proposed staffing rules, their token receipt and the held decisions. Compare the same cases with the direct estimate. Why can a lower average loss still fail the test?", "workers")}
    ${step("Test the search strategy itself", 2, "See how earlier attempts inform a new search. Compare the learned policy with simpler alternatives. Check which work was charged and what the host retained.", "recursion")}
    </ol>`,
  );
}
let exported;
async function showExportCheck(r, target) {
  let hash = exportHashes.get(r);
  if (offline && globalThis.crypto?.subtle) {
    const bytes = new TextEncoder().encode(exportText(r));
    hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join("");
  }
  if (!target.isConnected) return;
  if (!hash) {
    target.textContent =
      "Fingerprint unavailable. Use the original journal to check the downloaded JSON.";
    return;
  }
  const where =
    r.mode === "native"
      ? "Add --watch with the original profile and the same --labels file if used. A later journal revision needs a new export."
      : offline && !applicationCopy
        ? "This copy can check file bytes and event links. The temporary workspace is no longer available."
        : r.mode === "example"
          ? "The checker also compares this example with the packaged recording."
          : "Add --workspace with the original history directory to compare this step with the source.";
  target.innerHTML = `<strong>JSON file · SHA-256</strong>
    <code id="exportHash">${esc(hash)}</code>
    <details><summary>Check this file</summary>
    <p>Keep the fingerprint separately. Run this command from the download directory with libRSI installed.</p>
    <pre>librsi verify-export ${esc(r.id)}-${r.seq}.json --sha256 ${esc(hash)}</pre>
    <p>${where} The check does not repeat the experiment.</p></details>`;
}
function exportRun() {
  const r = run;
  exported = r;
  const interactive = !offline && (r.mode === "native" || r.mode === "live");
  const link = (style) =>
    dataPath(r.id) +
    "/report?style=" +
    style +
    "&through=" +
    r.seq +
    "&revision=" +
    encodeURIComponent(r.revision);
  const action = (style, title) =>
    offline
      ? btn("download", title, "save", "", style)
      : `<a class="btn" href="${esc(link(style))}" download>${ico("save")}${title}</a>`;
  show(
    "Export report",
    `<h3>${esc(r.plan.title)}</h3>
    <p>Includes the observations through event ${r.seq} and their evidence references. Check your data policy before sharing.</p>
    ${dl([
      ["Source", modeName(r.mode)],
      ["Status", cap(r.state)],
      ["Run", r.id],
      ["As of", r.updated],
    ])}
    <section id="exportCheck" aria-live="polite">Reading the JSON fingerprint…</section>
    ${interactive ? `<p class="line"><b>Interactive copy</b> opens offline through step ${r.seq}. It includes visible labels and observations. You can inspect earlier steps without connecting to the host.</p>` : ""}
    <div class="actions foot">${offline ? "" : action("text", "Text report")}${action("json", "JSON snapshot")}${interactive ? action("html", "Interactive copy") : ""}</div>`,
  );
  const target = $("#exportCheck");
  showExportCheck(r, target).catch(() => {
    target.textContent = "Fingerprint unavailable. Check the original record.";
  });
}
function recording(id, n) {
  const full = offlineRuns.find((r) => r.id === id);
  if (!full) throw new ApiError("Choose a run included in this offline copy.");
  if (n != null && (!Number.isInteger(n) || n < 1 || n > full.seq))
    throw new ApiError("This step is outside the saved copy.");
  if (!n || n === full.seq) return full;
  return readSnapshot(exportText({ id, seq: n }));
}
async function getRun(id, n) {
  const pin =
    n && id.startsWith("native-") ? "&revision=" + encodeURIComponent(latest.revision) : "";
  return offline ? recording(id, n) : api(dataPath(id) + (n ? "?through=" + n + pin : ""));
}
async function getHistory(mode = "live", limit = 101, before = null) {
  if (offline) return offlineRuns;
  return (
    await api(
      "/api/runs?mode=" + mode + "&limit=" + limit + (before == null ? "" : "&before=" + before),
    )
  ).runs;
}
function stopPlay() {
  ++seekNumber;
  clearTimeout(timer);
  timer = null;
}
let seekNumber = 0;
async function seek(n, play = false) {
  stopPlay();
  const seq = seekNumber,
    version = generation;
  const event = Math.max(1, Math.min(latest.seq, n));
  const visible = await getRun(latest.id, event);
  if (seq !== seekNumber || version !== generation) return;
  run = visible;
  playback = event;
  if (play && event < latest.seq)
    timer = setTimeout(() => seek(event + 1, true).catch(problem), 1100 / speed);
  history.replaceState(null, "", "#" + urlFor(run.id) + "?at=" + event);
  present();
}
function schedule(version) {
  clearTimeout(poll);
  if (!offline && playback == null && run && (!terminal(run.state) || run.mode === "native"))
    poll = setTimeout(() => observe(version), run.mode === "native" ? 2200 : 480);
}
// A control reply and a poll can finish in any order. A supervisor's
// history is append-only. Native projections may legitimately change shape.
function receive(data) {
  if (data.id !== run.id || data.mode !== run.mode)
    throw new ApiError("Unexpected history. Reopen the investigation.");
  if (run.mode !== "native") {
    const earlier = data.seq < run.seq ? data : run;
    const later = earlier === data ? run : data;
    if (later.events[earlier.seq - 1]?.revision !== earlier.revision)
      throw new ApiError(
        "This history differs from the last observation. Verify the original journal before continuing.",
      );
    if (data.seq < run.seq) return;
  }
  if (stale) fault();
  if (run.revision === data.revision) return;
  const recent = findings(data.events);
  if (recent.length > lastFinding) toast("New finding · " + recent.at(-1).title);
  lastFinding = recent.length;
  latest = run = data;
  present();
}
async function observe(version) {
  if (version !== generation || playback != null || !run) return;
  try {
    const data = await getRun(run.id);
    if (version !== generation || playback != null) return;
    receive(data);
  } catch (e) {
    if (version === generation && playback == null) fault(errorText(e));
  }
  if (version === generation) schedule(version);
}
async function navigate() {
  const version = ++generation;
  $("#toast").hidden = true;
  clearTimeout(poll);
  stopPlay();
  menu(false);
  dialog.close();
  playback = latest = run = null;
  trace.reset();
  chartTab = "measure";
  metric = "";
  stream = "all";
  seen = 6;

  const [path, params] = location.hash.slice(1).split("?");
  const [page, requested] = path.split("/");
  const id = applicationCopy && (page !== "run" || !requested) ? applicationCopy : requested;
  route =
    ["run", "demo-history", "retrieval", "workers"].includes(page) || Object.hasOwn(pages, page)
      ? page
      : "overview";
  if (applicationCopy) route = "run";
  else if (offline && !["demos", "demo-history", "run", "retrieval", "workers"].includes(route))
    route = "demos";
  if (route === "run" && !id) route = offline ? "demos" : "overview";
  window.scrollTo(0, 0);
  doc.innerHTML = '<div class="loading" role="status">Reading local evidence…</div>';
  try {
    const [configuration, rows] = await Promise.all([
      offline ? offline.info : api("/api/status"),
      ["overview", "runs", "findings"].includes(route)
        ? getHistory("live")
        : ["demos", "demo-history"].includes(route)
          ? getHistory("demo")
          : [],
    ]);
    if (version !== generation) return;
    info = configuration;
    historyRows = rows;
    fault();
    shell();
    if (route === "overview") return await workspace.page();
    if (route === "map") return await projectMap.page(version);
    if (route === "run") {
      const query = new URLSearchParams(params);
      const at = query.get("at");
      const pin = query.get("revision");
      const companion = query.get("result");
      if (
        companion !== null &&
        (at !== null ||
          pin !== null ||
          !/^[a-f0-9]{64}$/.test(companion) ||
          !/^native-[a-f0-9]{32}$/.test(id))
      )
        throw new ApiError("Choose the recorded verification pass.");
      if (
        pin !== null &&
        (!/^[a-f0-9]{64}$/.test(pin) || at !== null || !/^live-[a-f0-9]{32}$/.test(id))
      )
        throw new ApiError("Choose one recorded application revision.");
      if (at != null) {
        // A shared step URL may be opened before anyone has seen the result.
        const seq = Number(at);
        if (!Number.isSafeInteger(seq) || seq < 1) throw new ApiError("Choose a valid saved step.");
        const snapshot = offline
          ? recording(id, seq)
          : await api(dataPath(id) + "?through=" + seq + "&include_count=true");
        if (version !== generation) return;
        const { event_count, ...view } = snapshot;
        if (exportHashes.has(snapshot)) exportHashes.set(view, exportHashes.get(snapshot));
        if (view.seq !== seq) throw new ApiError("This step is unavailable.");
        latest = { id, seq: offline ? recording(id).seq : event_count, revision: view.revision };
        run = view;
        playback = seq;
      } else {
        const current =
          pin && !offline ? await api(dataPath(id) + "?revision=" + pin) : await getRun(id);
        if (pin && (current.state !== "completed" || current.revision !== pin))
          throw new ApiError("The recorded application revision is unavailable.");
        if (version !== generation) return;
        if (
          companion !== null &&
          (current.mode !== "native" ||
            current.plan.key !== "native-learning" ||
            current.events.at(-1)?.evidence?.decision?.result_root !== companion)
        )
          throw new ApiError(
            "This pass does not match the parent investigation. Reopen the matching journal.",
          );
        latest = run = current;
      }
      shell();
      lastFinding = findings(run.events).length;
      present();
      const event = Number(query.get("inspect"));
      if (Number.isInteger(event) && event >= 1 && event <= run.seq) inspect(event);
      // This link identifies one completed result. Never poll into a different pass.
      if (companion === null) schedule(version);
      return;
    }
    if (["runs", "findings", "demo-history"].includes(route))
      library.page(new URLSearchParams(params));
    if (route === "demos") teaching.catalog();
    if (route === "retrieval") await study.page(version, new URLSearchParams(params));
    if (route === "workers") await workerStudy.page(version, new URLSearchParams(params));
    if (route === "network") await networkView.read(version);
    if (route === "connections") {
      if (info.features.connections) await modelView.refresh(version);
      else
        doc.innerHTML = empty(
          "connections",
          "Model connections are disabled",
          "The host must enable this integration at startup.",
          go("overview", "Return to overview"),
        );
    }
  } catch (e) {
    if (version !== generation) return;
    problem(e);
    doc.innerHTML = empty(
      "help",
      "Cannot load this view",
      "Check the local service and workspace. Refreshing only reads existing records.",
      btn("retry", "Try again", "replay"),
    );
  }
}

// A lost HTTP response is ambiguous. Carry the same ID across reloads of
// this tab until a receipt arrives. Store only a digest and a random ID.
// Browsers with storage disabled retain the retry key in memory.
const submissionIDs = new Map();
async function submit(request) {
  if (info.readonly || sending) return;
  sending = true;
  try {
    const bytes = new TextEncoder().encode(JSON.stringify(request));
    const digest = await crypto.subtle.digest("SHA-256", bytes);
    const key = "librsi.pending." + btoa(String.fromCharCode(...new Uint8Array(digest)));
    let submission = submissionIDs.get(key);
    if (!submission) {
      try {
        submission = sessionStorage.getItem(key);
      } catch {
        /* Tab storage unavailable. */
      }
      if (!submission) submission = crypto.randomUUID();
      submissionIDs.set(key, submission);
      try {
        sessionStorage.setItem(key, submission);
      } catch {
        /* Keep the in-memory ID. */
      }
    }
    const receipt = await api("/api/runs", { ...request, submission });
    location.hash = urlFor(receipt.id);
    submissionIDs.delete(key);
    try {
      sessionStorage.removeItem(key);
    } catch {
      /* Keep the confirmed receipt. */
    }
    dialog.close();
  } finally {
    sending = false;
  }
}
async function action(name, value) {
  switch (name) {
    case "new":
      return goalsView.open(false);
    case "demoGoal":
      return goalsView.open(true);
    case "connect":
      return workspace.connect();
    case "modelReceipt":
      return inspect(value);
    case "startGoal":
      return goalsView.start();
    case "editGoal":
      return goalsView.edit();
    case "suggest":
      return goalsView.suggest(value);
    case "retry":
      return navigate();
    case "menu":
      return menu();
    case "close":
      return dialog.close();
    case "launchDemo":
      return teaching.start(value);
    case "demo":
    case "detail":
      return teaching.showPlan(
        info.demos.find((d) => d.key === value),
        true,
      );
    case "plan":
      return teaching.showPlan(run.plan);
    case "bill":
      return show(
        "Resource use",
        `<p>${run.unconfirmed_model_use ? "Outstanding model use is unconfirmed. " : ""}Ledger totals and authorized ceilings at event ${run.seq}. A missing measurement is unknown. Allowances may be retained when the provider does not report usage.</p>${dl(spendRows(run), "compact")}${allModelReceipts(run)}${raw("Usage record", run.usage)}`,
      );
    case "event":
      return inspect(value);
    case "export":
      return exportRun();
    case "download": {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([exportText(exported)], { type: "application/json" }));
      a.download = exported.id + "-" + exported.seq + ".json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      return;
    }
    case "tour":
      return tour();
    case "exchanges":
      return networkView.exchanges();
    case "data":
      return show(
        plotState.subtitle,
        `<p>${plotState.points.length} plotted observations. Select one to see its source.</p>
      <div class="list">${plotState.points.map((p) => `<button data-act="event" data-v="${p.event.seq}" class="listItem"><span class="grow">#${p.event.seq} · ${esc(p.caption)}</span><b>${esc(p.text)}</b>${ico("right")}</button>`).join("")}</div>`,
      );
    case "project":
      return projectMap.select(value);
    case "trace":
      return trace.choose(value);
    case "mode":
      return library.filter(value);
    case "older":
      return library.older();
    case "watchedMore":
      return library.more();
    case "chart":
      metric = "";
      chartTab = value;
      return present();
    case "filter":
      stream = value;
      seen = 6;
      return present();
    case "more":
      seen += 20;
      return present();
    case "replay":
      $("#toast").hidden = true;
      clearTimeout(poll);
      return seek(1);
    case "asOf":
      dialog.close();
      clearTimeout(poll);
      $("#toast").hidden = true;
      return seek(Number(value));
    case "prev":
      return seek(playback - 1);
    case "next":
      return seek(playback + 1);
    case "play":
      return seek(!timer && playback === latest.seq ? 1 : playback, !timer);
    case "end":
      history.replaceState(null, "", "#" + urlFor(latest.id));
      return navigate();
    case "pause":
    case "resume":
    case "cancel": {
      if (
        !run ||
        playback != null ||
        info.readonly ||
        run.mode === "native" ||
        (name === "resume" && stale)
      )
        return;
      const id = run.id,
        version = generation;
      try {
        const data = await api(dataPath(id) + "/control", { action: name });
        if (version === generation && run?.id === id && playback == null) {
          receive(data);
          schedule(version);
        }
      } catch (e) {
        if (version === generation && playback == null) throw e;
      }
      return;
    }
    default:
      if (route === "connections") return modelView.command(name, value);
      if (route === "network") return networkView.command(name, value);
  }
}
async function dispatch(button) {
  if (button.hasAttribute("disabled")) return;
  if (button.dataset.pending) return;
  try {
    button.dataset.pending = "yes";
    button.setAttribute("aria-busy", "true");
    await action(button.dataset.act, button.dataset.v);
  } catch (e) {
    problem(e);
  } finally {
    delete button.dataset.pending;
    button.removeAttribute("aria-busy");
  }
}
document.addEventListener("click", (e) => {
  const button = e.target.closest("[data-act]");
  if (button) return void dispatch(button);
  const link = e.target.closest("a[href^='#']");
  if (link) {
    menu(false);
    dialog.close();
    if (link.hash === "#content") {
      e.preventDefault();
      doc.focus();
      return;
    }
    if (link.hash === location.hash) {
      e.preventDefault();
      navigate();
    }
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") menu(false);
  if (["Enter", " "].includes(e.key) && e.target.closest(".point")) {
    e.preventDefault();
    dispatch(e.target.closest(".point"));
  }
});
dialog.addEventListener("close", () => {
  if (restoreFocus?.isConnected) restoreFocus.focus({ preventScroll: true });
});
["focusin", "pointerover"].forEach((name) =>
  document.addEventListener(name, (e) => {
    const hit = e.target.closest(".point");
    if (hit) hover(hit);
  }),
);
["focusout", "pointerout"].forEach((name) =>
  document.addEventListener(name, (e) => {
    if (e.target.closest(".point")) hover(null);
  }),
);
document.addEventListener("input", (e) => {
  if (e.target.id === "search") library.search(e.target.value);
  if (e.target.id === "scrub") stopPlay();
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  if (e.target.id === "goalForm") goalsView.preview(e).catch(problem);
  if (["choiceForm", "policyForm"].includes(e.target.id))
    modelView.save(e.target.id).catch(problem);
});
document.addEventListener("change", (e) => {
  if (e.target.id === "target") {
    goalsView.form(e.target.value);
    return;
  }
  if (route === "connections") modelView.field(e.target);
  const el = e.target;
  if (el.id === "comparison" && route === "retrieval") study.compare(el.value);
  if (route === "workers") workerStudy.changed(el);
  if (route === "run" && ["traffic", "prices"].includes(el.id))
    return comparisonView.changed(el, run);
  if (el.dataset.pageGroup) return trace.changePage(el);
  if (el.id === "metric") {
    metric = el.value;
    present();
  }
  if (el.id === "scrub") seek(Number(el.value)).catch(problem);
  if (el.id === "speed") {
    speed = Number(el.value);
    seek(playback, Boolean(timer)).catch(problem);
  }
});
window.addEventListener("hashchange", navigate);
window.addEventListener("resize", () => {
  if (innerWidth > 1050) menu(false);
  retainFocus(draw);
});
navigate();
