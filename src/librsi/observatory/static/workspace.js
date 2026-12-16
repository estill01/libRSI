/* Operational history only. Opening a workspace must be a read-only action. */
"use strict";

const workspace = (() => {
  const highLevel = (j) => j.kind !== "runtime";
  const order = { learning: 0, investigation: 1, session: 2, runtime: 3 };
  const sorted = (inventory) =>
    [...inventory.journals].sort((a, b) => (order[a.kind] ?? 9) - (order[b.kind] ?? 9));
  const attention = (r) =>
    r.unconfirmed_model_use ||
    r.outcome?.decision === "failed" ||
    r.events?.at(-1)?.evidence?.decision?.unknown_charges > 0 ||
    ["interrupted", "failed", "unavailable", "paused", "waiting", "incomplete"].includes(r.state) ||
    r.events?.at(-1)?.evidence?.open_actions > 0;
  const clock = () =>
    new Date().toLocaleTimeString(undefined, {
      hour: "numeric",
      minute: "2-digit",
      second: "2-digit",
    });
  const checked = () =>
    `<span class="pair note refreshStamp">${ico("clock")}<span id="checked">Checked ${esc(clock())}</span></span>`;
  const hasTarget = () => !info.readonly && info.application?.targets > 0;

  function setup() {
    return `<div class="stack loose connectWays">
      <div class="stack tight"><h3>${ico("eye")} Watch an existing profile</h3>
      <p>Choose the directory your application already writes to. Passes, sessions and other investigations stay under the application’s control.</p>
      <pre tabindex="0">librsi observe --watch /path/to/profile --read-only</pre></div>
      <div class="stack tight"><h3>${ico("map")} Map an application</h3>
      <p>Inspect an approved Python, Node, Cargo or Go project once for places to measure. A read-only map cannot execute the application. Keep the history folder outside the project.</p>
      <pre tabindex="0">librsi observe --read-only --map-project /path/to/project --workspace /path/to/history</pre></div>
      <div class="stack tight"><h3>${ico("target")} Register a Python selector</h3>
      <p>Allow the built-in adapter to preview and run a supported Python selector comparison. Review the proposed checks before starting.</p>
      <pre tabindex="0">librsi observe --project /path/to/project</pre></div>
      <div class="stack tight"><h3>${ico("runs")} Register an application target</h3>
      <p>Supply a trusted Python factory with a baseline, allowed changes, a scorer and separate check cases. This imports your module at launch.</p>
      <pre tabindex="0">librsi observe --factory my_app.targets:register</pre></div>
      <div class="stack tight"><h3>${ico("layers")} Monitor work started by your code</h3>
      <p>Point to the same history folder your application passed to Observatory. The owner retains control. Keep this folder separate from the project being inspected.</p>
      <pre tabindex="0">librsi observe --workspace /path/to/history --read-only</pre></div>
    </div>`;
  }

  function connect() {
    show(
      "Connect an application",
      `<p>Use one of these commands in a terminal with libRSI installed. Replace paths and module names with your own. This page cannot open an arbitrary directory.</p>
      ${setup()}
      <div class="notice info">Only share local records and measurements you are authorized to display. Connecting a source grants no model or deployment permission.</div>`,
    );
  }

  function status(record) {
    if (record.unconfirmed_model_use) return tag("Unconfirmed usage", "orange");
    if (record.state === "completed" && record.outcome) return statusTag(record.outcome.decision);
    return statusTag(record.state);
  }

  function spend(r) {
    const usage = r.usage || r.outcome?.usage || {};
    const amounts = [
      "cost_usd",
      "dollars",
      "model_calls",
      "evaluations",
      "adapter_calls",
      "application_calls",
      "compute_units",
      "units",
    ]
      .filter(
        (k) => (Number.isFinite(usage[k]) && usage[k] > 0) || usage[k] instanceof RecordedQuantity,
      )
      .map((k) =>
        k === "cost_usd" || k === "dollars"
          ? money(usage[k])
          : exact(usage[k]) +
            " " +
            (usage[k] === 1
              ? labelFor(k).toLowerCase().replace(/s$/, "")
              : labelFor(k).toLowerCase()),
      );
    return amounts.slice(0, 3).join(" · ");
  }

  function row(r) {
    if (!r.plan)
      return `<div class="listItem">${glyph("help", "orange")}<div class="grow"><b>History unavailable</b><small>Check the host or recover an intact backup.</small></div></div>`;
    const watched = r.mode === "native";
    const last = r.events?.at(-1);
    // Keep the same host name as the unchecked index and the investigation heading.
    const title = r.plan.title;
    const progress = r.outcome?.title || last?.title || r.latest;
    const input = watched && r.events?.[0]?.captions?.input;
    const pass = watched && r.plan.key === "native-learning" ? last?.evidence?.decision : null;
    const sub = watched
      ? [
          ...(input && input !== title ? [input] : []),
          ...(pass?.sequence ? ["Pass " + exact(pass.sequence)] : []),
          pass?.unknown_charges > 0 ? "Charge unconfirmed" : "Saved by host",
        ]
      : [date(r.updated)];
    const note = spend(r);
    return `<a class="listItem opRow" href="#${esc(urlFor(r.id))}">
      ${glyph(watched ? "eye" : r.outcome ? "findings" : "activity", attention(r) ? "orange" : watched ? "blue" : "")}
      <div class="grow"><b class="itemTitle">${esc(title)}</b>
        ${progress && progress !== title ? `<small>${esc(progress)}</small>` : ""}
        <small>${esc(sub.join(" · "))}</small>${note ? `<small>${esc(note)}</small>` : ""}</div>
      ${status(r)}${ico("right")}</a>`;
  }

  function sourcePanel(inventory) {
    const targets = info.application?.targets || 0;
    const watched = info.features.native;
    const n = inventory.journals.length;
    const details = [
      [
        "work",
        "Application targets",
        targets ? fmt(targets) + " registered" : info.readonly ? "Read only" : "None registered",
      ],
      [
        "eye",
        "Watched journals",
        watched
          ? n
            ? fmt(n) + (inventory.limited ? "+" : "") + " indexed"
            : "Directory selected"
          : "No directory",
      ],
      ["layers", "Application history", info.readonly ? "Read only" : "Local supervisor"],
    ];
    return `<section class="card stack sourcePanel"><div class="between"><h2>Data sources</h2>${iconBtn("connect", "guide", "How to connect an application")}</div>
      <div class="list">${details
        .map(
          ([icon, name, value]) =>
            `<div class="listItem">${ico(icon)}<div class="grow"><b>${esc(name)}</b><small>${esc(value)}</small></div></div>`,
        )
        .join("")}</div>
      ${info.features.application_map ? go("map", "Inspect startup map", "map", "link") : ""}
      <small class="line">${
        watched
          ? "Journals show saved activity. Only the host knows which workers are running now."
          : "Only activity saved in this workspace is visible."
      }</small></section>`;
  }

  function first(inventory) {
    if (info.features.application_map && !hasTarget())
      return `<div class="opGrid"><section class="card stack firstVisit">
        ${glyph("map", "large")}<h2>Your application map is ready</h2>
        <p>Explore the structure the host found and decide where to collect measurements. The inspection grants no permission to run code.</p>
        <div class="actions">${go("map", "Open application map", "arrow", "btn primary")}${btn("connect", "Connect live activity", "guide", "link")}</div>
        <small>${info.features.native ? "Waiting for a saved investigation in the watched profile." : "No investigations have been recorded in this workspace yet."}</small>
      </section>${sourcePanel(inventory)}</div>`;
    const watched = info.features.native;
    const title = hasTarget()
      ? "Ready to investigate"
      : watched
        ? "Waiting for a saved investigation"
        : "Connect your first application";
    const description = hasTarget()
      ? "Choose a target and describe the improvement you want. You can review the proposed experiment and its limits before any evaluation runs."
      : watched
        ? "This directory has no readable journals yet. Observatory will check for committed work as your application runs."
        : "See what libRSI tried, which evidence changed its decision and what the investigation cost. Start with an existing application profile.";
    return `<div class="opGrid"><section class="card stack firstVisit">
      ${glyph(hasTarget() ? "target" : "activity", "large")}<h2>${esc(title)}</h2><p>${esc(description)}</p>
      ${!watched && !hasTarget() ? '<div class="stack tight"><h4>Watch a profile from a terminal</h4><pre tabindex="0">librsi observe --watch /path/to/profile --read-only</pre><small>Replace the path with the directory containing your libRSI records.</small></div>' : ""}
      <div class="actions">${hasTarget() ? btn("new", "Choose a target", "target", "primary") : ""}
        ${btn("connect", hasTarget() ? "Other ways to connect" : watched ? "Check setup" : "View connection options", "guide", hasTarget() ? "link" : "")}</div>
      </section>${sourcePanel(inventory)}</div>`;
  }

  function summary(rows, inventory, observed) {
    const issues = inventory.issues || [];
    const active = rows.filter((r) => !terminal(r.state) && !attention(r));
    const flags = rows.filter(attention);
    const done = rows.filter((r) => r.outcome && !attention(r));
    const metric = (icon, label, n, desc) =>
      `<div class="stat"><div class="pair">${ico(icon)}${label}</div><b>${fmt(n)}</b><small>${esc(desc)}</small></div>`;
    const head = heading(
      "Workspace activity",
      info.readonly
        ? "Read-only view of saved application work."
        : "Investigations and decisions from your applications.",
      checked() + iconBtn("retry", "replay", "Check for new work"),
    );
    const warning = issues.map((t) => `<p class="notice">${esc(t)}</p>`).join("");
    if (!rows.length && !inventory.journals.length) {
      return head + `<div class="stack loose">${warning}${first(inventory)}</div>`;
    }
    const saved = [...observed.values()].filter((r) => r.plan);
    const watchedAlerts =
      saved.filter(attention).length + [...observed.values()].filter((r) => r.error).length;
    const counts = rows.length
      ? `<div class="stats">
      ${metric("activity", "In progress", active.length, info.readonly ? "Last recorded status" : "Supervised here")}
      ${metric("shield", "Needs attention", flags.length, watchedAlerts ? "Application history only" : "Failed, paused or uncertain")}
      ${metric("findings", "Decisions", done.length, "With an outcome")}
      ${metric("eye", "Watched journals", inventory.journals.length, inventory.limited ? "Partial index" : "May include child runs")}
    </div>`
      : `<div class="stats">
      ${metric("eye", "Watched journals", inventory.journals.length, inventory.limited ? "Partial index" : "Includes runtime records")}
      ${metric("layers", "Checked here", saved.length, "Up to four summaries")}
      ${metric("findings", "Saved decisions", saved.filter((r) => r.outcome).length, "In checked summaries")}
      ${metric("shield", "Needs attention", watchedAlerts, "In checked summaries")}
    </div>`;
    const section = (name, icon, entries, route) =>
      !entries.length
        ? ""
        : `<section class="card">
      <div class="cardTitle"><h2>${ico(icon, "accent")}${name}</h2>${go(route, "View all", "arrow", "link")}</div>
      <div class="list">${entries.slice(0, 4).map(row).join("")}</div></section>`;
    const entries = sorted(inventory);
    const focus = entries.some(highLevel) ? entries.filter(highLevel) : entries;
    const attached = focus.length
      ? `<section class="card"><div class="cardTitle"><h2>${ico("eye", "accent")}Watched activity</h2>
      ${go("runs?source=watched", "All journals", "arrow", "link")}</div>
      ${rows.length && watchedAlerts ? `<small class="pair">${ico("help")}Needs attention · ${fmt(watchedAlerts)} in checked summaries</small>` : ""}
      <div class="list">${focus
        .slice(0, 4)
        .map((j) => {
          const r = observed.get(j.id);
          return r?.plan
            ? row(r)
            : `<a href="#${esc(urlFor(j.id))}" class="listItem opRow">${glyph("eye", "blue")}<span class="grow"><b class="itemTitle">${esc(j.title)}</b>
          <small>${r?.error ? "Snapshot unavailable. Check the writer and saved records." : "Checking saved evidence…"}</small></span>${ico("right")}</a>`;
        })
        .join("")}</div>
      ${focus.length > 4 ? '<small class="line">Showing four summaries. Pending learning passes come first within their profile, then newer recorded passes. Open All journals for the remaining indexed work.</small>' : ""}
      ${focus.length < entries.length ? '<small class="line">Child histories can overlap these summaries. Open All journals to inspect them separately.</small>' : ""}</section>`
      : "";
    const recent = [...done].sort((a, b) => (b.updated || "").localeCompare(a.updated || ""));
    const other = rows.filter((r) => terminal(r.state) && !attention(r) && !r.outcome);
    return (
      head +
      counts +
      `<div class="opGrid"><div class="stack loose">
      ${warning}${section("Needs attention", "shield", flags, "runs")}
      ${section("In progress", "activity", active, "runs")}${attached}
      ${section("Recent decisions", "findings", recent, "findings")}${section("Closed without a decision", "box", other, "runs")}
      </div><div class="stack loose">${sourcePanel(inventory)}
      <div class="stack scopeNote"><b>About these counts</b><p>${!rows.length ? "Counts reflect the summaries on this page. Open All journals to inspect the remaining histories." : (rows.length === 100 ? "Counts cover the latest 100 application investigations." : "The first three counts cover application history.") + " Watched records are listed separately."} A decision can leave the baseline in place.</p>${go("runs", "Browse history", "arrow", "link")}</div></div></div>`
    );
  }

  function page() {
    const version = generation;
    const observed = new Map();
    let prior = "";
    let newest = "";
    async function check(first = false) {
      if (version !== generation) return;
      try {
        const [inventory, rows] = await Promise.all([
          info.features.native ? api("/api/native") : { journals: [], issues: [] },
          first ? historyRows.slice(0, 100) : getHistory("live", 100),
        ]);
        if (version !== generation) return;
        const signature = JSON.stringify([inventory, rows.map((r) => [r.id, r.revision, r.state])]);
        const changed = prior !== signature;
        const entries = sorted(inventory);
        const targets = (entries.some(highLevel) ? entries.filter(highLevel) : entries).slice(0, 4);
        for (const [id, value] of observed) {
          if (!targets.some((j) => j.id === id && (value.error || value.revision === j.revision)))
            observed.delete(id);
        }
        if (changed) {
          prior = signature;
          historyRows = rows;
          preserve(summary(rows, inventory, observed));
        } else if ($("#checked")) $("#checked").textContent = "Checked " + clock();
        if (stale) fault();
        // Check a bounded selection. Never trigger a scan of all child histories.
        for (const j of targets) {
          // Learning receipts can reference artifacts outside the main journal.
          if (observed.get(j.id)?.plan && j.kind !== "learning") continue;
          const current = await getRun(j.id).catch(() => ({ error: true }));
          if (version !== generation) return;
          const before = observed.get(j.id);
          observed.set(j.id, current);
          if (!before || before.revision !== current.revision || before.error !== current.error)
            preserve(summary(rows, inventory, observed));
        }
        const fresh = rows.find((r) => r.outcome);
        if (newest && fresh && newest !== fresh.id) toast("New decision · " + fresh.outcome.title);
        if (fresh) newest = fresh.id;
      } catch (e) {
        if (version === generation) problem(e);
      }
      if (version === generation) poll = setTimeout(check, 3500);
    }
    return check(true);
  }

  return { page, connect, row, sorted, status, hasTarget };
})();
