/* Interpretation belongs to a known method. Only run events can make outcome claims. */
"use strict";

const teaching = (() => {
  const intro = [
    "adaptive",
    "matching",
    "cartons",
    "network",
    "recursion",
    "reuse",
    "context",
    "recovery",
    "routing",
    "economics",
    "discovery",
    "archive",
  ];
  const instructions = (p) => obj(info.guidance || {}, p.key, null);
  function lesson(r) {
    if (
      !["demo", "example"].includes(r.mode) ||
      r.unconfirmed_model_use ||
      (r.usage?.model_calls ?? 0) !== 0
    )
      return null;
    const p = r.plan,
      d = info.demos.find((item) => item.key === p.key);
    // A custom demo or older job can reuse a name. Never attach today's
    // interpretation to different inputs, prices or experimental methods.
    if (
      !d ||
      !p.limits ||
      !["title", "objective", "workload", "method", "constraints"].every(
        (k) => JSON.stringify(d[k]) === JSON.stringify(p[k]),
      )
    )
      return null;
    if (
      Object.keys(d.limits).length !== Object.keys(p.limits).length ||
      !Object.entries(d.limits).every(([k, v]) => p.limits[k] === v)
    )
      return null;
    return instructions(p);
  }
  function method(note, full = false) {
    return `<div class="stack guideText">
      ${sub("Set by the host", note.supplied)}
      ${sub("What libRSI can decide", note.decided)}
      ${full ? sub("What to inspect", note.inspect) + sub("Scope", note.boundary) : ""}
    </div>`;
  }
  function summary(r) {
    const note = lesson(r);
    if (!note) return "";
    return `<section class="card lessonPanel">
      <div class="between"><h2>${ico("guide", "accent")}${esc(note.source)}</h2>
      <div class="actions">${tag(r.usage?.model_calls === 0 ? "0 model calls recorded" : "No model planned", "", "cpu")}${btn("plan", "Full method", "target", "link")}</div></div>
      <div class="lessonParts">${sub("Set by the host", note.supplied)}${sub("What libRSI can decide", note.decided)}${sub("How to read the evidence", note.inspect)}</div>
      <small class="line">${esc(note.boundary)}</small>
    </section>`;
  }

  let reviewed = null;
  function showPlan(p, launch = false) {
    if (!p) return;
    const note = launch ? instructions(p) : lesson(run);
    const start = launch && !info.readonly && note && p.available;
    const recalculate = p.key === "reuse";
    const scope = launch ? "Local demonstration" : modeName(run.mode);
    const limits = Object.entries(p.limits).map(([k, v]) => [labelFor(k), valueFor(k, v)]);
    const title = launch ? "Review demonstration" : "Method & permissions";
    reviewed = start ? p.key : null;
    show(
      title,
      `<div class="stack tight"><div class="row">${tag(scope, "violet")}${note ? tag(launch ? "No model calls" : run.usage?.model_calls === 0 ? "0 model calls recorded" : "No model planned", "", "cpu") : ""}</div>
        <h3>${esc(p.title)}</h3><p>${esc(p.objective)}</p></div>
        ${note ? method(note, true) : sub("Workload", p.workload) + sub("Method", p.method)}
        ${p.constraints?.length ? '<div class="stack tight"><h4>Constraints</h4>' + list(p.constraints) + "</div>" : ""}
        <div class="stack"><h4>${launch ? "Maximum authorized for one run" : "Recorded limits"}</h4>
        ${limits.length ? dl(limits, "compact") : "<p>No resource ceiling is available at this step.</p>"}
        ${start ? "<small>Uses local compute and stores a separate demonstration report. Temporary files are cleared on completion. No deployment permission.</small>" : ""}</div>
        ${
          launch && !offline
            ? `<details><summary>Terminal instructions</summary>
          <p>Use a separate history folder or stop the owning server first.</p><pre tabindex="0">librsi demo ${esc(p.key)}</pre>
          ${p.requires?.length ? sub("Requires", p.requires.join(", ")) : ""}</details>`
            : ""
        }
        ${launch && !p.available && !offline ? sub("Setup", p.setup) : ""}
        ${
          start
            ? `<div class="actions foot">${btn("launchDemo", recalculate ? "Recalculate from saved data" : "Start new demonstration", "play", "primary", p.key)}${btn("close", "Cancel")}</div>`
            : launch
              ? '<p class="note">Reading the method starts no work. This view cannot launch a new run.</p>'
              : ""
        }`,
    );
  }
  function start(key) {
    if (dialog.open && key === reviewed && !info.readonly) return submit({ demo: key });
  }

  function catalog() {
    const tile = (d) => {
      const note = instructions(d);
      const saved = historyRows.find(
        (r) => r.plan?.key === d.key && r.outcome && r.mode === "demo" && lesson(r),
      );
      const launch = !info.readonly && d.available;
      const count = d.limits.evaluations;
      const work =
        d.key === "reuse"
          ? "2 recalculations"
          : count != null
            ? "Up to " + fmt(count) + " evaluations"
            : "See limits";
      return `<article class="card tile" data-demo="${esc(d.key)}">
          <div class="between">${glyph(demoIcon(d.key), "large")}${tag(note?.source || d.capability)}</div>
          <h2>${esc(d.title)}</h2>
          <p>${esc(d.method)}</p>
          <div class="pair note">${ico("runs")}${esc(work)}${d.requires.length ? " · Server extra" : ""}</div>
          ${d.available || offline ? "" : `<div class="notice">${esc(d.setup)}</div>`}
          <div class="actions">
            ${saved ? go(urlFor(saved.id), offline ? "Open recording" : "Last result", "eye") : ""}
            ${btn("detail", launch ? "Review before running" : "See method", launch ? "arrow" : "guide", !saved && launch ? "" : "link", d.key)}
          </div>
        </article>`;
    };
    const all = [...info.demos].sort((a, b) => intro.indexOf(a.key) - intro.indexOf(b.key));
    const embedded =
      info.recording &&
      (!offline || offlineRuns.some((r) => r.id === info.recording && r.plan.key === "archive"));
    const examples = !info.readonly && info.features.goals;
    const recorded = embedded
      ? go(urlFor(info.recording), "Open compression recording", "box")
      : "";
    doc.innerHTML =
      heading(
        "Demonstrations",
        offline
          ? "Standalone saved investigations. These recordings make no network requests."
          : "A separate space for learning. Running an example leaves your applications untouched.",
        go("demo-history", offline ? "Saved recordings" : "Demonstration history", "clock") +
          btn("tour", "Quick tour", "guide"),
      ) +
      `<div class="stack loose">
        <section class="card savedPanel">
          <div class="stack tight"><h2>${ico("eye", "accent")}Explore saved evidence</h2>
          <p>Inspect the recorded work and its costs. Opening a recording runs no experiments or models.</p></div>
          <div class="actions">${!offline || offline.retrieval ? go("retrieval", "How a model wrote a ranking formula", "cpu", "btn primary") : ""}${!offline || offline.workers ? go("workers", "Why two model proposals were held", "cpu") : ""}${recorded}</div>
        </section>
        <div class="stack tight"><h2>${offline ? "Included recordings" : "Local examples"}</h2>
        <p>${
          info.readonly
            ? "Inspect how each method works and open any saved results."
            : "Review the method and budget before starting. These examples use no model service. All decisions rely on recorded evidence."
        }</p></div>
        <div class="tiles">${all.map(tile).join("")}</div>
        ${
          examples
            ? `<section class="card between"><div class="stack tight"><h2>Write a goal for a sample application</h2>
          <p>Try the message classifier. Optional model reflection requires separate permission and can cost money.</p></div>
          ${btn("demoGoal", "Try an example goal", "target")}</section>`
            : ""
        }
      </div>`;
  }
  return { lesson, summary, showPlan, catalog, start };
})();
