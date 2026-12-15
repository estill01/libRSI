/* Explicitly approved startup inventory. Read the saved projection only. */
"use strict";
const projectMap = (() => {
  let data = null;
  let section = "leads";
  const { card, rows, num, count, line } = trace;
  const sources = new Map([
    ["python", "Python"],
    ["go", "Go"],
    ["cargo", "Cargo"],
    ["node", "Node"],
  ]);
  const identity = (x) => (sources.get(x.source) || "Other") + " · component " + num(x.ordinal);
  const label = (x) =>
    `<div class="stack tight"><b>${esc(x.label)}</b><small>${esc(identity(x))}</small></div>`;
  const titles = new Map([
    ["leads", "Measurement leads"],
    ["demand", "Observed demand"],
    ["inventory", "Components"],
  ]);
  function counters(x) {
    return dl(
      [
        ["Outer calls", num(x.calls)],
        ["All recorded calls", num(x.recorded_calls)],
        ["Work", num(x.work)],
        ["Elapsed (ns)", num(x.elapsed_ns)],
        ["Failures", num(x.failed)],
      ],
      "compact",
    );
  }
  function lead(x) {
    const saved = data.measured?.rows.find((r) => r.ordinal === x.ordinal);
    const references = [
      x.sites != null ? count(x.sites, "site") : null,
      x.entries != null ? count(x.entries, "entry", "entries") : null,
      x.tests != null ? count(x.tests, "linked test") : null,
      x.benchmarks ? count(x.benchmarks, "linked benchmark") : null,
    ].filter(Boolean);
    return `<div class="mapEntry stack">
      <div class="between">${label(x)}${tag(x.kind === "sort-extremum" ? "Full sort for one item" : cap(x.kind), "violet")}</div>
      <p>${esc(x.reason)}</p>
      <small>${esc(["Measure " + x.unit, ...references].join(" · "))}</small>
      ${saved ? `<details><summary>Host counters · ${count(saved.calls, "outer call")}</summary>${counters(saved)}</details>` : ""}
    </div>`;
  }
  function inventory(x) {
    const links = data.leads.filter((item) => item.ordinal === x.ordinal);
    const notes = [
      identity(x),
      cap(x.kind),
      x.entry ? "Entry point" : null,
      links.length ? count(links.length, "visible lead") : null,
    ].filter(Boolean);
    return `<div class="mapEntry stack">
       ${line(x.label, notes.join(" · "))}
       ${x.tests != null ? `<small>${count(x.loops, "loop")} · ${count(x.callees, "callee")} · ${count(x.tests, "linked test")} · ${count(x.benchmarks, "linked benchmark")}</small>` : ""}
       ${links.length ? `<details><summary>Why measure here?</summary>${list(links.map((x) => x.reason))}</details>` : ""}
       </div>`;
  }
  const signals = new Map([
    ["time", ["elapsed_ns", "elapsed time", "ns"]],
    ["work", ["work", "work", "work units"]],
    ["errors", ["failed", "failures", "failures"]],
  ]);
  function measured(x) {
    const [k, name, unit] = signals.get(x.focus) || ["", "signal", "units"];
    const share = fmt(100 * x.share) + "% of " + name;
    return `<div class="mapEntry stack">
      <div class="between">${label(x)}${tag(share, "green")}</div>
      <progress class="bar" aria-label="${esc(share)}" value="${esc(x.share)}" max="1"></progress>
      <small>${num(x[k])} of ${num(x.signal_total)} ${unit} · ${count(x.calls, "outer call")}</small>
      <details><summary>Recorded counts</summary>${counters(x)}</details>
      </div>`;
  }
  function body() {
    const m = data.measured;
    const { leads, components, counts } = data;
    const e =
      section === "leads"
        ? {
            items: leads,
            n: counts.leads,
            entry: lead,
            type: "findings",
            note: "These are suggestions from the project structure. Measure each one against a representative workload before estimating any gain.",
            none: "The inspector found no supported patterns here. Try a host-supplied activity window or a registered target.",
          }
        : section === "inventory"
          ? {
              items: components,
              n: counts.components,
              entry: inventory,
              type: "layers",
              note: "Component numbers connect the three lists within this snapshot. Test and benchmark links indicate possible coverage.",
              none: "No recognized functions or manifest declarations were visible. Review the folder and the inspection limits.",
            }
          : {
              items: m?.rows || [],
              n: m?.ranked,
              entry: measured,
              type: "activity",
              note: m
                ? "The host ranked each operation by its strongest share of work, elapsed time or failures. Denominators include unmatched activity. Never add shares across signals."
                : "A static inspection cannot establish which operations consume resources.",
              none: m
                ? "No operation qualified in this activity window. Check that its IDs match and that each has at least " +
                  num(m.minimum_calls) +
                  " outer calls."
                : "No activity window supplied. Attach existing counters from the same application revision using ProjectMap(activity=window).",
            };
    return card(
      titles.get(section),
      e.type,
      `<p>${esc(e.note)}</p>${section === "demand" && m?.dropped ? `<p class="notice">Incomplete activity. The collector dropped ${count(m.dropped, "call")}.</p>` : ""}
        ${e.items.length ? rows(e.items.map(e.entry)) : `<div class="mapNone">${ico("help")}<p>${esc(e.none)}</p></div>`}
        ${e.items.length < e.n ? `<small>Showing the first ${num(e.items.length)} of ${num(e.n)} in the approved projection.</small>` : ""}`,
      tag(
        section === "leads"
          ? "Inferred"
          : section === "inventory"
            ? "Static"
            : m
              ? "Host counters"
              : "Unavailable",
        m && section === "demand" ? "green" : "",
      ),
    );
  }
  function next() {
    const m = data.measured;
    const ready = workspace.hasTarget();
    return card(
      "Before experimenting",
      "shield",
      sub(
        "1. Confirm demand",
        m
          ? "Check the host’s observation window, missing calls and workload mix."
          : "Collect a representative activity window. The map alone cannot estimate return.",
      ) +
        sub(
          "2. Define a benchmark",
          "Keep representative cases separate for development and qualification. Include a direct alternative and protected limits.",
        ) +
        sub(
          "3. Register a target",
          "The host must supply an objective, evaluation method and grant. Opening this map authorizes no experiments.",
        ) +
        (ready
          ? btn("new", "Choose a registered target", "target", "primary")
          : btn("connect", "Review connection options", "connections")),
    );
  }
  function render() {
    const c = data.counts;
    const m = data.measured;
    const stats = [
      ["layers", "Components", c.components, count(c.manifests, "non-Python manifest")],
      ["target", "Entry points", c.entries, "Inferred or declared"],
      ["findings", "Measurement leads", c.leads, "From static inspection"],
      [
        "activity",
        "Ranked by demand",
        m?.ranked,
        m ? "Minimum " + count(m.minimum_calls, "outer call") : "No activity window",
      ],
    ];
    const summary = card(
      "Inspection scope",
      "guide",
      dl(
        [
          ["Recognized tests", c.tests],
          ["Benchmarks", c.benchmarks],
          ["Registered targets", info.application?.targets ?? 0],
          ["Execution from map", "Disabled"],
        ],
        "compact",
      ) +
        `<details><summary>Limits and provenance</summary>${list(data.limits)}
       <p>${data.truncated ? "Each published list stops at 32 items. " : ""}The host chose this folder at startup. Restart the host to inspect changes. The reference covers the public projection only.</p>
       <small>Snapshot</small><code>${esc(data.root)}</code></details>
       <a class="link" href="/api/application-map" download="application-map.json">${ico("save")}Export map JSON</a>`,
    );
    preserve(
      heading(
        "Application map",
        "One inspection at startup. No application code was executed by the inspector.",
        "",
        tag("Startup snapshot", "violet", "clock"),
      ) +
        `<div class="trace stack loose projectMap">
       <div class="stats">${stats.map(([icon, k, n, note]) => `<div class="stat"><div class="pair">${ico(icon)}${esc(k)}</div><b>${n == null ? "—" : num(n)}</b><small>${esc(note)}</small></div>`).join("")}</div>
       ${tabs("project", [...titles], section, "Map evidence")}
       <div class="traceSplit">${body()}<div class="stack loose">${next()}${summary}</div></div>
       </div>`,
    );
  }
  function select(name) {
    if (data && titles.has(name)) {
      section = name;
      render();
    }
  }
  async function page(version) {
    data = null;
    if (!info.features.application_map) {
      doc.innerHTML = empty(
        "map",
        "No application map attached",
        "The host can authorize one inspection with --map-project at startup.",
        btn("connect", "Review connection options", "guide"),
      );
      return;
    }
    const snapshot = await api("/api/application-map");
    if (version !== generation) return;
    if (
      snapshot.schema !== "librsi.application-map/v1" ||
      snapshot.execution_authorized !== false ||
      snapshot.scope !== "startup"
    )
      throw new ApiError("This application map is unsupported.");
    data = snapshot;
    section = data.leads.length ? "leads" : data.measured?.ranked ? "demand" : "inventory";
    render();
  }
  return { page, select };
})();
