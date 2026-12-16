"use strict";
const $ = (id) => document.getElementById(id);
const {
  root,
  tasks,
  inventory,
  current: routes,
  baseline,
  names,
  sites,
  waves,
  lanes,
} = JSON.parse($("plan").textContent);
const keys = waves.flat();
const mobile = matchMedia("(max-width: 875px)");
const details = $("details"),
  dialog = $("mobile");
const remote = root.startsWith("https://");
const directory = "docs/implementation/operations/";
const wave = (id) => waves.findIndex((row) => row.includes(id)) + 1;
const parents = (id) => tasks[id].needs;
const children = (id) => keys.filter((k) => parents(k).includes(id));
const done = (t) => ["checked", "measured"].includes(t.state);
const number = (n, word) => n + " " + word + (n === 1 ? "" : "s");
const attr = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
function closure(id, next, seen = new Set()) {
  for (const k of next(id))
    if (!seen.has(k)) {
      seen.add(k);
      closure(k, next, seen);
    }
  return seen;
}
function link(item, path) {
  item.href = root + path;
  item.target = "_blank";
  item.rel = "noopener";
}
link($("guide"), "_dev/README.md");
link($("inventory"), directory + "current.md");
link($("register"), directory + "register.json");
$("revision").textContent = remote
  ? "Source " + root.split("/").at(-2).slice(0, 10) + " · Links open on GitHub"
  : "Local register · Historical links open on GitHub";
$("scope").textContent =
  Object.keys(inventory).length +
  " capabilities · " +
  waves.length +
  " waves · Checks cover their stated scope. A measurement can be negative.";
for (const [k, v] of Object.entries(lanes)) $("lane").add(new Option(k + " · " + v, k));
const stateFits = (t, s) =>
  !s || (s === "ready" ? t.ready : s === "open" ? !done(t) : s === t.state);
$("summary").innerHTML = [
  ["", "All"],
  ["checked", "Checked"],
  ["measured", "Measured"],
  ["open", "Unresolved"],
  ["ready", "Ready"],
]
  .map(
    ([s, label]) =>
      `<button type="button" data-state="${s}">${label}<b>${keys.filter((k) => stateFits(tasks[k], s)).length}</b></button>`,
  )
  .join("");

const start = Object.hasOwn(tasks, "C2") ? "C2" : keys[0];
let selected = start,
  mode = "waves",
  branch = null;
const terms = Object.fromEntries(
  keys.map((k) => {
    const t = tasks[k];
    return [
      k,
      [
        t.title,
        lanes[k[0]],
        t.acceptance,
        t.verify,
        t.effect,
        ...t.evidence,
        ...t.capabilities.flatMap((c) => [
          c,
          names[c],
          inventory[c].description,
          routes[c].title,
          routes[c].inspect,
          routes[c].boundary,
        ]),
      ]
        .join(" ")
        .toLowerCase(),
    ];
  }),
);
function matches() {
  const lane = $("lane").value,
    state = $("state").value;
  const q = $("query").value.trim().replace(/^#/, "").toUpperCase();
  const query = q.toLowerCase();
  return keys.filter((k) => {
    const t = tasks[k];
    if (!k.startsWith(lane) || !stateFits(t, state)) return false;
    if (Object.hasOwn(tasks, q)) return k === q;
    if (Object.hasOwn(names, q)) return t.capabilities.includes(q);
    return !q || k.startsWith(q) || terms[k].includes(query);
  });
}
function node(k) {
  const a = tasks[k],
    role =
      k === selected
        ? "selected"
        : parents(selected).includes(k)
          ? "parent"
          : children(selected).includes(k)
            ? "child"
            : "";
  const status = a.waiting.length
    ? "Waiting for " + a.waiting.join(", ")
    : a.state === "external"
      ? "Needs independent input"
      : a.state === "inconclusive"
        ? "Evidence insufficient"
        : a.ready
          ? "Ready to work"
          : a.needs.length
            ? "After " + (a.needs.length > 4 ? number(a.needs.length, "task") : a.needs.join(", "))
            : "Independent start";
  return `<button id="task-${k}" data-task="${k}" aria-pressed="${k === selected}" class="node ${role}">
 <span class="idline"><b>${k}</b><span class="tag ${a.state}">${a.state}</span></span>
 ${attr(a.title)}<small>${status}</small></button>`;
}
function arcs() {
  const frame = $("map"),
    drawing = $("arcs"),
    center = $("task-" + selected);
  if (!drawing || !center) return;
  const r = frame.getBoundingClientRect();
  drawing.setAttribute("width", r.width);
  drawing.setAttribute("height", r.height);
  drawing.replaceChildren();
  if (mode !== "direct") return;
  const side = !mobile.matches;
  for (const k of [...parents(selected), ...children(selected)]) {
    const other = $("task-" + k);
    if (!other) continue;
    const up = parents(selected).includes(k);
    const a = (up ? other : center).getBoundingClientRect(),
      b = (up ? center : other).getBoundingClientRect();
    const x = (side ? a.right : a.left) - r.left,
      y = a.top + a.height / 2 - r.top;
    const X = b.left - r.left,
      Y = b.top + b.height / 2 - r.top;
    const path = document.createElementNS(drawing.namespaceURI, "path");
    path.setAttribute("class", up ? "up" : "down");
    // Mobile neighbors branch off the side. A centerline would suggest
    // siblings depended on one another.
    const mid = (x + X) / 2;
    path.setAttribute(
      "d",
      side ? `M ${x} ${y} C ${mid} ${y} ${mid} ${Y} ${X} ${Y}` : `M ${x} ${y} H 10 V ${Y} H ${X}`,
    );
    drawing.append(path);
  }
}
const page = { up: 0, down: 0 };
function neighbors(title, all, kind) {
  const size = 5;
  const current = (page[kind] || 0) * size;
  let label = attr(title);
  if (all.length > size) {
    const ranges = Array.from(
      { length: Math.ceil(all.length / size) },
      (_, i) =>
        `<option value="${i}" ${i === page[kind] ? "selected" : ""}>${i * size + 1}–${Math.min(all.length, (i + 1) * size)} / ${all.length}</option>`,
    );
    label += `<select data-group="${kind}" aria-label="${title} range">${ranges.join("")}</select>`;
  }
  const subset = all.slice(current, current + size);
  return `<div class="side"><h3 class="${kind}">${label}</h3>${subset.map(node).join("") || '<p class="micro">None</p>'}</div>`;
}
function map(ids) {
  let visible = new Set(ids);
  if (mode === "chain" && branch)
    visible = new Set([branch, ...closure(branch, parents), ...closure(branch, children)]);
  const before = selected && parents(selected),
    after = selected && children(selected);
  if (mode === "direct" && selected) visible = new Set([selected, ...before, ...after]);
  const main = $("map");
  const svg = '<svg id="arcs" aria-hidden="true"></svg>';
  $("counts").textContent =
    mode === "direct" && selected
      ? selected + " · " + number(visible.size - 1, "direct link")
      : visible.size + " of " + keys.length + " tasks" + (mode === "chain" ? " · " + branch : "");
  if (!selected)
    main.innerHTML =
      '<div class="empty"><h2>No matching tasks</h2><p>Try a task ID, a capability or a word from the evidence.</p><button data-reset>Clear filters</button></div>';
  else if (mode === "direct") {
    main.innerHTML =
      svg +
      '<div class="neighborhood">' +
      neighbors("Prerequisites", before, "up") +
      neighbors("Wave " + wave(selected), [selected], "") +
      neighbors("Dependents", after, "down") +
      "</div>";
  } else {
    main.innerHTML =
      svg +
      waves
        .map((row, i) => {
          const show = row.filter((k) => visible.has(k));
          return show.length
            ? `<div class="band"><div class="rowhead"><span>Wave ${i + 1}</span>
     <small>${number(show.length, "task")}${show.length > 1 ? " in parallel" : ""}</small></div>
     <div class="wave">${show.map(node).join("")}</div></div>`
            : "";
        })
        .join("");
  }
  $("hint").textContent =
    mode === "direct"
      ? "Select a neighbor to follow its links."
      : "Tasks can start as soon as their own prerequisites clear.";
  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.setAttribute("aria-pressed", mode === button.dataset.mode);
    button.disabled = !selected && button.dataset.mode !== "waves";
  });
  document
    .querySelectorAll("[data-state]")
    .forEach((button) =>
      button.setAttribute("aria-pressed", button.dataset.state === $("state").value),
    );
  requestAnimationFrame(arcs);
}

const anchor = (url, label) =>
  `<a href="${attr(url)}" target="_blank" rel="noopener">${attr(label)}</a>`;
const chips = (ids) =>
  ids.length
    ? `<div class="links">${ids.map((k) => `<button data-go="${k}" class="${done(tasks[k]) ? "" : "pending"}" title="${attr(tasks[k].title)}" aria-label="${k} · ${attr(tasks[k].title)}">${k}</button>`).join("")}</div>`
    : '<span class="micro">None</span>';
function capability(k) {
  const a = inventory[k];
  const route = routes[k];
  const pinned = anchor(
    root + directory + "capabilities.md#" + k.toLowerCase(),
    "Original assessment",
  );
  const active = $("query").value.replace(/^#/, "").trim().toUpperCase() === k;
  const others = keys.filter((id) => tasks[id].capabilities.includes(k));
  return `<details data-cap="${k}" ${active ? "open" : ""}><summary>${k} · ${attr(a.name)}</summary>
  <div class="operating"><p><b>Current guide</b> · ${anchor(root + route.guide, route.title)}</p>
  <p>${attr(route.inspect)}</p><p><b>Limit</b> · ${attr(route.boundary)}</p></div>
  <p class="micro">Assessment at ${baseline.slice(0, 7)} · ${attr(a.assessment)}</p>
  <p>${attr(a.description)}</p><p>${attr(a.mechanics)}</p>
  <p><b>Evidence at baseline</b> · ${attr(a.evidence)}</p>
  <p><b>Observatory at baseline</b> · ${attr(a.observatory)}</p>
  <ul class="sources">${a.sources.map(([title, url]) => "<li>" + anchor(url, title) + "</li>").join("")}</ul>
  <p><b>Later work on ${k}</b></p>${chips(others)}
  <div class="footlinks"><button data-related="${k}">Filter by ${k}</button>${pinned}</div></details>`;
}
function evidence(ref) {
  const [path, fn] = ref.split("::");
  const url = root + encodeURI(path) + (sites[ref] && remote ? "#L" + sites[ref] : "");
  return `<li>${anchor(url, fn || path.split("/").pop())}<span>${attr(path)}${sites[ref] ? " · line " + sites[ref] : ""}</span></li>`;
}
function inspect() {
  if (!selected) {
    details.innerHTML =
      '<div class="empty"><h2>No task selected</h2><p>Details will appear when a task matches.</p></div>';
    return;
  }
  const k = selected,
    t = tasks[k],
    state = t.state;
  const effects = {
    external: "Independent input required.",
    inconclusive: "Evidence remains inconclusive.",
    measured: "Read the scoped measurement in the evidence.",
    checked: "The cited checks establish behavior within scope. No effect was estimated.",
  };
  const result = t.effect === "unmeasured" ? effects[state] || "No result recorded yet." : t.effect;
  const cap = $("query").value.trim().replace(/^#/, "").toUpperCase();
  const related = [...t.capabilities].sort((a, b) => Number(b === cap) - Number(a === cap));
  details.innerHTML = `<div class="idline"><b>${k}</b> ${attr(lanes[k[0]])}</div>
  <h2>${attr(t.title)}</h2><div class="meta"><span class="tag ${state}">${state}</span>
  ${t.ready ? '<span class="tag ready">Ready now</span>' : ""} Wave ${wave(k)} · ${number(t.needs.length, "prerequisite")}</div>
  <div class="observed"><h3>${done(t) ? "Observed result" : state === "external" ? "External requirement" : "Current evidence"}</h3>
  <p>${attr(result)}</p>${t.waiting.length ? `<p><strong>Waiting for ${t.waiting.join(", ")}</strong></p>` : ""}</div>
  <h3>Acceptance criteria</h3><p>${attr(t.acceptance)}</p><h3>How to verify</h3><p>${attr(t.verify)}</p>
  <h3 class="up">Prerequisites</h3>${chips(t.needs)}
  <h3 class="down">Dependents</h3>${chips(children(k))}
  <h3>Evidence</h3>${t.evidence.length ? `<ul class="sources">${t.evidence.map(evidence).join("")}</ul>` : "<p class='micro'>No receipt recorded.</p>"}
  <h3>Existing capabilities</h3><p class="micro">Open an entry for its current use, limits, original assessment and related work.</p>
  ${related.map(capability).join("")}`;
  details.scrollTop = 0;
  if (dialog.open) dialog.scrollTop = 0;
}

function clearFilters() {
  for (const name of ["state", "query", "lane"]) $(name).value = "";
  branch = null;
  mode = "waves";
}
function address(hash) {
  if (location.hash !== "#" + hash) history.replaceState(null, "", "#" + hash);
}
function focusNode(scroll = true) {
  const target = $("task-" + selected);
  if (!target) return;
  target.focus({ preventScroll: true });
  if (scroll) target.scrollIntoView({ block: "nearest" });
}
function showDetail() {
  if (mobile.matches) {
    if (!dialog.open) {
      dialog.append(details);
      dialog.showModal();
    }
    dialog.scrollTop = 0;
    $("back").focus();
  } else focusNode();
}
function sync(ids, hash = selected || "") {
  page.up = page.down = 0;
  map(ids);
  inspect();
  address(hash);
}
function selectTask(id, fromInspector = false) {
  if (!Object.hasOwn(tasks, id)) return;
  if (fromInspector && mode !== "direct" && !$("task-" + id)) clearFilters();
  selected = id;
  sync(matches());
  showDetail();
}
function filters() {
  mode = "waves";
  branch = null;
  const ids = matches();
  if (!ids.includes(selected)) selected = ids[0] || null;
  const cap = $("query").value.trim().replace(/^#/, "").toUpperCase();
  sync(ids, selected && Object.hasOwn(names, cap) ? cap : selected || "");
  $("scroller").scrollTop = 0;
}
function reset() {
  clearFilters();
  selected = keys[0];
  sync(keys);
  $("scroller").scrollTop = 0;
}
function showMode(next) {
  if (!selected) return;
  clearFilters();
  mode = next;
  if (next === "chain") branch = selected;
  sync(keys);
  $("scroller").scrollTop = 0;
  if (dialog.open) closeDetails();
  else focusNode();
}
function visit() {
  const key = location.hash.slice(1).toUpperCase();
  clearFilters();
  page.up = page.down = 0;
  if (Object.hasOwn(names, key)) {
    $("query").value = key;
    selected = matches()[0];
    sync(matches(), key);
  } else {
    selected = Object.hasOwn(tasks, key) ? key : start;
    mode = "direct";
    map(keys);
    inspect();
  }
  if (key && [tasks, names].some((values) => Object.hasOwn(values, key))) showDetail();
}
$("map").addEventListener("change", (e) => {
  const group = e.target.dataset.group;
  if (group === "up" || group === "down") {
    page[group] = Number(e.target.value);
    map(keys);
    document.querySelector('[data-group="' + group + '"]').focus({ preventScroll: true });
  }
});
document.addEventListener("click", (e) => {
  const button = e.target.closest("button");
  if (!button) return;
  const d = button.dataset;
  if (d.task || d.go) selectTask(d.task || d.go, !!d.go);
  else if (d.mode) showMode(d.mode);
  else if (d.state === "") reset();
  else if (d.state !== undefined) {
    $("state").value = $("state").value === d.state ? "" : d.state;
    filters();
  } else if (d.related) {
    clearFilters();
    $("query").value = d.related;
    filters();
    if (dialog.open) closeDetails();
    else focusNode();
  } else if (d.reset !== undefined || button.id === "clear") {
    reset();
    $("query").focus();
  }
});
for (const name of ["state", "lane", "query"]) $(name).addEventListener("input", filters);
$("query").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && selected) {
    e.preventDefault();
    showDetail();
  }
});
$("trace").onclick = () => showMode("direct");
function closeDetails() {
  // Restore focus as part of the action, before a later key press can
  // move to a different control. The native close event is asynchronous.
  dialog.close();
  $("slot").append(details);
  focusNode();
}
$("back").onclick = closeDetails;
dialog.addEventListener("cancel", (e) => {
  e.preventDefault();
  closeDetails();
});
mobile.onchange = () => {
  if (dialog.open) closeDetails();
  requestAnimationFrame(arcs);
};
window.onhashchange = visit;
new ResizeObserver(arcs).observe($("map"));
visit();
