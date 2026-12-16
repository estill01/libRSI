/* Presentation of owner-supplied projections. Never authorize or simulate a transition. */
"use strict";

const trace = (() => {
  let section = "decision";
  const short = (root) => (typeof root === "string" ? root.slice(0, 12) : "Unknown");
  const num = (value) =>
    value instanceof RecordedQuantity
      ? String(value)
      : Number.isFinite(value)
        ? Math.abs(value) > 0 && Math.abs(value) < 1e-5
          ? String(value)
          : fmt(value, 6)
        : "Unknown";
  const count = (n, name, plural = name + "s") => num(n) + " " + (n === 1 ? name : plural);
  const signed = (value) => (Number.isFinite(value) && value > 0 ? "+" : "") + num(value);
  // Display values stay factual. Callers escape any HTML inserted in the right column.
  const meters = (usage, missing = "Unknown") => {
    if (!usage || typeof usage !== "object") return missing;
    const entries = Object.entries(usage);
    return entries.map(([k, v]) => labelFor(k) + " " + valueFor(k, v)).join(" · ") || missing;
  };
  const state = (value, absent = "Unknown") =>
    value === true
      ? "Yes"
      : value === false
        ? "No"
        : value == null || value === ""
          ? absent
          : value instanceof RecordedQuantity || typeof value === "number"
            ? num(value)
            : cap(value);
  const pairs = (entries) =>
    `<dl class="tracePairs">${entries
      .filter(Boolean)
      .map(([label, html]) => `<div><dt>${esc(label)}</dt><dd>${html}</dd></div>`)
      .join("")}</dl>`;
  const rows = (items) => `<div class="traceRows">${items.filter(Boolean).join("")}</div>`;
  const line = (title, note = "", extra = "") => `<div class="between traceLine">
    <span class="grow"><b>${esc(title)}</b>${note ? `<small>${esc(note)}</small>` : ""}</span>${extra}</div>`;
  function interval(estimate, threshold, lo, hi) {
    const { mean, lower, upper } = estimate;
    // Values outside the plotting range stay in the text and exact export.
    if (
      ![mean, lower, upper, threshold, lo, hi, hi - lo].every(Number.isFinite) ||
      hi <= lo ||
      lower > mean ||
      upper < mean
    )
      return "<small>See values</small>";
    const x = (value) => 6 + 288 * ((value - lo) / (hi - lo));
    return `<svg viewBox="0 0 300 30" aria-hidden="true">
          <path class="range" d="M6 15H294"/>
          <path class="zero" d="M${x(0)} 1V29"/>
          <path class="floor" d="M${x(threshold)} 1V29"/>
          <path class="interval" d="M${x(lower)} 15H${x(upper)}"/>
          <circle cx="${x(mean)}" cy="15" r="5"/>
        </svg>`;
  }
  // Use this only for known, bounded counts on a common denominator.
  function bar(label, value, maximum, kind = "") {
    if (
      !Number.isFinite(value) ||
      !Number.isFinite(maximum) ||
      maximum <= 0 ||
      value < 0 ||
      value > maximum
    )
      return "";
    const description = label + " · " + num(value) + " of " + num(maximum);
    return `<div class="traceBar ${kind}"><span>${esc(label)}</span><progress aria-label="${esc(description)}" value="${value}" max="${maximum}"></progress><b>${num(value)} / ${num(maximum)}</b></div>`;
  }
  const link = (id, title) =>
    !applicationCopy && typeof id === "string" && /^native-[a-f0-9]{32}$/.test(id)
      ? go(urlFor(id), title, "arrow", "link")
      : "";
  const open = (e, label = "Inspect step", icon = "eye") =>
    e ? btn("event", label + " · " + e.seq, icon, "link", e.seq) : "";
  const fact = (label, value, note = "") =>
    `<div class="traceFact"><span>${esc(label)}</span><b>${esc(value)}</b>${note ? `<small>${esc(note)}</small>` : ""}</div>`;
  const card = (
    label,
    icon,
    html,
    action = "",
    css = "",
  ) => `<section class="card stack traceCard ${css}">
    <div class="between"><h2>${ico(icon, "accent")}${esc(label)}</h2>${action}</div>${html}</section>`;
  const item = (
    e,
    title = e.title,
    hint = "",
    suffix = "",
  ) => `<button class="traceItem" data-act="event" data-v="${e.seq}">
    <span class="stepIndex">${e.seq}</span>
    <span class="grow"><b>${esc(title)}</b>${hint ? `<small>${esc(hint)}</small>` : ""}</span>${suffix}${ico("right")}</button>`;
  function notes(r) {
    const evidence = r.outcome || r.events.at(-1);
    const limitation = evidence.limitation || r.limitation;
    const next = evidence.next_step || r.next_step;
    const rows = [sub("Limits of this evidence", limitation), sub("Next step", next)]
      .filter(Boolean)
      .join("");
    return rows ? card("Interpretation", "guide", rows) : "";
  }
  function origin(r) {
    const native = r.mode === "native";
    const subject = native ? "Watched journal" : "Run ID";
    return `<section class="card stack sourceRecord">
      <div class="between"><h2>${ico("layers", "accent")}Record references</h2>${btn("export", "Export evidence", "save", "link")}</div>
      <p>${native ? "The host retains control. This view follows saved evidence in logical order. The original event times are unavailable." : "The history records local observations in order."} Check the selected step and revision before comparing exports.</p>
      ${dl(
        [
          [subject, r.id],
          ["Last visible step", r.seq],
          ["Revision", r.revision],
          ["Last observation", r.updated],
        ],
        "compact",
      )}
      <small>${native ? "The revision identifies a snapshot of the watched files and display labels. Source records and owner annotations have different authority." : "A consistent event chain detects changes. It cannot establish the accuracy of an external measurement."}</small></section>`;
  }
  function outcome(r, context) {
    const last = r.events.at(-1);
    const out = r.outcome;
    const status = out?.decision || (playback != null ? "saved step" : r.state);
    const note = context.explanation || out?.summary || last.detail || issue(r);
    const heading = out
      ? r.mode === "native"
        ? "Host decision"
        : "Recorded decision"
      : playback != null
        ? "At step " + r.seq
        : "Last observation";
    return `<section class="card traceHero">
      <div class="stack tight"><div class="actions"><span class="eyebrow">${esc(heading)}</span>${statusTag(status)}</div>
      <h2>${esc(context.headline || out?.title || last.title)}</h2><p>${esc(note)}</p>
      ${context.caution ? `<p class="caution">${ico("help")}${esc(context.caution)}</p>` : ""}
      <div class="actions">${open(last, out ? "Inspect decision" : "Inspect step")}${btn("plan", "Method & permissions", "target", "link")}</div></div>
      ${context.facts ? `<div class="traceFacts">${context.facts}</div>` : ""}
      </section>`;
  }
  function decisionFacts(r) {
    const o = r.outcome;
    if (!o || ![o.baseline, o.observed, o.verified, o.approved, o.active].some(Boolean)) return "";
    return card(
      "What changed",
      "shield",
      dl(
        [
          ["Baseline", o.baseline],
          ["Observed", o.observed],
          ["Verification", o.verified],
          ["Approval", o.approved],
          ["In use", o.active],
        ],
        "compact",
      ),
    );
  }
  function layout(r, context) {
    const fields = [
      ["decision", "Decision path"],
      ["measure", "Measurements"],
      ["activity", "Activity (" + r.seq + ")"],
      ["cost", "Costs & models"],
      ["source", "Provenance"],
    ];
    const summary =
      context.summary ||
      (teaching.lesson(r)
        ? `<details class="demoNotes"><summary>What is fixed and what can change?</summary>${teaching.summary(r)}</details>`
        : "");
    const pane = () => {
      if (section === "activity") return activity(r);
      if (section === "cost")
        return `<div class="traceSplit"><div class="stack loose">${context.cost || ""}${modelPanel(r) || card("Model activity", "cpu", "<p>No model receipts in the selected evidence.</p>")}</div><div class="stack loose">${budget(r)}${notes(r)}</div></div>`;
      if (section === "source")
        return `<div class="traceSplit">${origin(r)}<div class="stack loose">${notes(r)}${decisionFacts(r)}</div></div>`;
      if (section === "measure")
        return context.measure || `<div class="dashboard">${chart(r)}${decision(r)}</div>`;
      if (context.overview) return context.overview;
      return `<div class="traceSplit">
        <div class="stack loose">${context.main}</div>
        <div class="stack loose">${context.side || ""}${context.showFacts === false ? "" : decisionFacts(r)}${notes(r)}</div>
      </div>`;
    };
    const labelText =
      r.mode === "native" && r.events.some((e) => e.captions)
        ? `<small class="pair">${ico("guide")}Includes operator-provided labels. Evidence retains the original identifiers.</small>`
        : "";
    return `<div class="stack loose trace">
       ${outcome(r, context)}${summary}${labelText}
       ${tabs("trace", fields, section, "Investigation detail")}
       <div id="traceDetail" class="stack loose">${pane()}</div>
      </div>`;
  }
  function read(r) {
    if (r.mode === "live" && r.plan.key === "application-followup") return followupView.read(r);
    if (r.mode === "live" && r.plan.key === "application-opportunity") return trialView.read(r);
    if (r.mode === "live" && r.plan.key === "network-verification" && networkView.verification)
      return networkView.verification(r);
    if (["recursion", "reuse", "cartons", "network"].includes(r.plan.key) && teaching.lesson(r))
      return comparisonView[r.plan.key](r);
    if (r.plan.key === "matching" && teaching.lesson(r)) return controllerView.matches(r);
    if (r.mode === "native" && r.plan.key === "native-investigation") return targetView.read(r);
    if (r.mode === "native" && r.plan.key === "native-runtime") return runtimeView.read(r);
    if (r.mode === "native" && r.plan.key === "native-session") return controllerView.read(r);
    const adaptive = r.mode === "native" && r.plan.key === "native-learning";
    if (adaptive || (r.plan.key === "adaptive" && teaching.lesson(r))) return learningView.read(r);
    return r.mode === "live" ? panelView.read(r) : null;
  }
  function detail(e, r) {
    const evidence = e.evidence || {};
    const owner = r.mode === "native";
    const prior =
      owner && evidence.predecessor_input && link(evidence.predecessor, "Previous pass");
    const child =
      owner && evidence.child?.run_root && link(evidence.child?.journal, "Open child history");
    const labels =
      owner && e.captions
        ? `<section class="stack tight"><h4>Operator labels</h4>
      ${dl(
        Object.entries(e.captions).map(([k, v]) => [cap(k), v]),
        "compact",
      )}
      <small>Display annotations supplied separately from the saved evidence.</small></section>`
        : "";
    return (
      labels +
      (r.mode === "live" ? panelView.details(e) : "") +
      (owner && r.plan.key === "native-investigation" ? targetView.detail(e) : "") +
      (owner && r.plan.key === "native-runtime" ? runtimeView.detail(e) : "") +
      (owner && r.plan.key === "native-learning" ? intelligenceView.nativeDetails(e) : "") +
      (owner && r.plan.key === "native-session" ? controllerView.detail(e) : "") +
      (evidence.stage && evidence.threshold != null ? learningView.details(e, r) : "") +
      (child || prior
        ? `<div class="actions">${prior || ""}${child || ""}</div><small>Linked by the recorded identity. Child usage can already be included in the parent.</small>`
        : "")
    );
  }
  // Keep large, already disclosed tables bounded even when a snapshot spans many events.
  const pages = new Map();
  function table(name, data, display, render = rows, focus = null) {
    const size = 8;
    if (data.length <= size) return render(data.map(display));
    const preferred = Math.floor(Math.max(0, data.indexOf(focus)) / size);
    const n = Math.ceil(data.length / size);
    const index = Math.min(n - 1, pages.get(name) ?? preferred);
    const start = index * size;
    const id = "trace-table-" + name.replaceAll(" ", "-");
    const options = Array.from(
      { length: n },
      (_, i) =>
        `<option value="${i}" ${i === index ? "selected" : ""}>${num(i * size + 1)}–${num(Math.min(data.length, (i + 1) * size))}${i === preferred && focus ? " · highlighted" : ""}</option>`,
    ).join("");
    return (
      `<label class="between tracePage"><span>${count(data.length, name)}</span><select id="${esc(id)}" aria-label="${esc(cap(name))} range" data-page-group="${esc(name)}">${options}</select></label>` +
      render(data.slice(start, start + size).map((row, i) => display(row, start + i)))
    );
  }
  function changePage(el) {
    const index = Number(el.value);
    if (Number.isInteger(index) && index >= 0) {
      pages.set(el.dataset.pageGroup, index);
      present();
    }
  }
  function choose(name) {
    section = name;
    present();
  }
  return {
    short,
    count,
    num,
    signed,
    meters,
    bar,
    interval,
    state,
    pairs,
    line,
    rows,
    link,
    open,
    fact,
    card,
    item,
    read,
    layout,
    decisionFacts,
    detail,
    table,
    changePage,
    choose,
    reset: () => {
      pages.clear();
      section = "decision";
    },
  };
})();
