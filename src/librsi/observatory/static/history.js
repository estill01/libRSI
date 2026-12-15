/* Local histories and opaque IDs from other, independently owned journals. */
"use strict";

const library = (() => {
  let search, source, scope, native, rows, canPage, include, revision;
  const sort = (a, b) => (b.started || "").localeCompare(a.started || "");
  const summary = (row, seq) => urlFor(row.id) + (seq ? "?inspect=" + seq : "");
  const evidence = (r) => r.findings || findings(r.events || []).filter((e) => e.kind !== "result");
  function group(r) {
    const final = r.outcome;
    const events = evidence(r);
    const title = final?.title || r.latest;
    const decision = final?.decision || r.state;
    const matches = events.filter(
      (f) =>
        !(final && f.seq === r.seq - 1 && f.title === title) &&
        (!search ||
          [f.detail, f.title, f.actor, f.disposition, r.plan.title].join(" ").toLowerCase().includes(search)),
    );
    if (!matches.length && !final) return "";
    return `<article class="card stack findings">
      <div class="between"><span class="pair note">${ico(demoIcon(r.plan.key))}${esc(r.plan.title)}</span>
        <span class="note">${esc(modeName(r.mode))} · ${esc(date(r.updated))}</span></div>
      <div class="between top"><h2 class="grow">${esc(title)}</h2>${statusTag(decision)}</div>
      ${
        final
          ? `<p>${esc(final.summary)}</p><small>${esc(final.limitation)}</small>`
          : '<div class="notice">Partial evidence. This run has no final decision.</div>'
      }
      ${
        matches.length
          ? `<div class="list">${matches
              .slice()
              .reverse()
              .map(
                (f) => `<a class="listItem" href="#${esc(summary(r, f.seq))}">
        <span class="grow"><span class="itemTitle">${esc(f.title)}</span>
        <small>#${f.seq}${f.actor ? " · " + esc(f.actor) : ""} · ${esc(f.detail)}</small></span>
        ${f.disposition ? statusTag(f.disposition) : ""}${ico("right")}</a>`,
              )
              .join("")}</div>`
          : ""
      }
      ${r.finding_count > events.length ? "<small>Showing the latest 16 findings and decisions. View the full run for earlier evidence.</small>" : ""}
      <div class="actions">${go(summary(r), "Open investigation", "activity", "btn sm")}
      ${go(summary(r, final ? r.seq : matches.at(-1).seq), "Inspect evidence", "eye", "link")}</div></article>`;
  }
  function entry(r) {
    if (r.state === "unavailable")
      return `<div class="listItem">${glyph("help", "orange")}An observation is unavailable. Check an intact workspace backup.</div>`;
    const note = r.latest || r.outcome?.title || "";
    return `<a class="listItem" href="#${esc(urlFor(r.id))}">
      ${glyph(demoIcon(r.plan.key), "gray")}
      <div class="grow"><b class="itemTitle">${esc(r.plan.title)}</b>
        <small>${esc(modeName(r.mode))} · ${esc(date(r.updated))} · ${r.seq} events</small>
        <small>${esc(note)}</small></div>${statusTag(r.state)}${ico("right")}</a>`;
  }
  function look() {
    if (!$("#results")) return;
    const filtered = rows.filter(
      (r) =>
        (source === "all" || r.mode === source) &&
        (!search ||
          [
            r.id,
            r.plan?.title,
            r.plan?.objective,
            r.latest,
            r.outcome?.title,
            r.outcome?.summary,
            r.outcome?.decision,
            ...evidence(r).map((f) => [f.title, f.detail, f.actor, f.disposition].join(" ")),
          ]
            .join(" ")
            .toLowerCase()
            .includes(search)),
    );
    const items = filtered
      .filter((r) => !scope || (r.plan && (r.outcome || evidence(r).length)))
      .map(scope ? group : entry)
      .join("");
    const filtering = search || source !== "all" || canPage;
    const emptyTitle = filtering
      ? scope
        ? "No matching findings"
        : "No matching investigations"
      : scope
        ? "No findings yet"
        : "No investigations yet";
    const none = filtering
      ? "Try another filter, search term or page."
      : info.readonly
        ? "This view only shows the selected history. You can still explore the separate archive recording."
        : "Start a demo or a registered comparison, or explore the archive recording without starting a run.";
    const older =
      canPage && !offline
        ? `<div class="line actions">${btn("older", "Load earlier records", "replay", "sm")}<small>Searching loaded history</small></div>`
        : "";
    $("#results").innerHTML =
      (items ||
        empty(
          scope ? "findings" : "runs",
          emptyTitle,
          none,
          go(urlFor(info.recording), "Archive recording", "box"),
        )) + older;
  }
  async function older() {
    const captured = revision;
    const pages = await Promise.all(
      ["demo", "live"].map((mode) => {
        const batch = rows.filter((r) => r.mode === mode);
        const end = batch.at(-1)?.cursor;
        return api("/api/runs?mode=" + mode + "&limit=50" + (end ? "&before=" + end : ""));
      }),
    );
    if (captured !== generation) return;
    canPage = pages.some((p) => p.runs.length >= 50);
    // A mixed page may have omitted a whole mode, or refreshed while loading.
    const merged = new Map(pages.flatMap((p) => p.runs).map((r) => [r.id, r]));
    for (const row of rows) merged.set(row.id, row);
    rows = [...merged.values()].sort(sort);
    look();
  }
  function inventory(data) {
    const area = $("#observed");
    if (!area || !data) return;
    const notices = data.issues.map((note) => `<p class="notice">${esc(note)}</p>`).join("");
    const links = data.journals
      .map(
        (j) => `<a class="listItem" href="#${esc(urlFor(j.id))}">
      ${glyph("work", "blue")}<span class="grow"><b class="itemTitle">${esc(j.title)}</b><small>${fmt(j.steps)} indexed record${j.steps === 1 ? "" : "s"} · Read only</small></span>${ico("right")}</a>`,
      )
      .join("");
    area.innerHTML = `<div class="between"><h2>Watched workspace</h2>${tag("Observing", "green", "eye")}</div>
      <p class="note">Select a journal to check the latest committed evidence. Only the original host can change these runs.</p>
      ${notices}<div class="list">${links || (!notices ? "<p>No supported journals found yet.</p>" : "")}</div>`;
  }
  function page() {
    revision = generation;
    rows = historyRows.slice();
    canPage = rows.length >= 100;
    scope = route === "findings";
    search = "";
    source = "all";
    native = null;
    const watch = info.features.native && !scope;
    include = watch;
    doc.innerHTML =
      heading(
        scope ? "Findings" : "Investigations",
        scope
          ? "Review measured results, counterexamples and reasons to keep the baseline."
          : "Inspect a run or replay the evidence that led to a decision.",
        info.readonly ? "" : go("demos", "Browse demos", "demos"),
      ) +
      `<div class="stack loose">
      ${watch ? '<section id="observed" class="card stack"><small>Looking for local journals…</small></section>' : ""}
      <section class="${scope ? "" : "card"}"><div class="cardTitle">
        ${tabs(
          "mode",
          [
            ["all", "All"],
            ["live", "Application"],
            ["demo", "Demos"],
          ],
          source,
          "Source filter",
        )}
        <input id="search" type="search" aria-label="Search history" placeholder="Search history"></div>
        <div class="${scope ? "stack loose" : "list"}" id="results"></div></section></div>`;
    look();
    if (!offline) cycle(revision, true);
  }
  async function cycle(version, first = false) {
    if (version !== generation) return;
    try {
      const [view, batch] = await Promise.all([
        include ? api("/api/native") : null,
        first ? null : getHistory(),
      ]);
      if (version !== generation) return;
      if (include && JSON.stringify(view) !== JSON.stringify(native)) {
        native = view;
        inventory(view);
      }
      if (batch) {
        const current = new Map(rows.map((r) => [r.id, r]));
        const changed = batch.filter(
          (r) => current.get(r.id)?.revision !== r.revision || current.get(r.id)?.state !== r.state,
        );
        if (changed.length) {
          const fresh = changed.find(
            (r) => r.outcome && current.get(r.id)?.outcome?.title !== r.outcome.title,
          );
          if (fresh) toast("New decision · " + fresh.outcome.title);
          for (const r of changed) current.set(r.id, r);
          rows = [...current.values()].sort(sort);
          historyRows = batch;
          look();
        }
      }
      if (stale) fault();
    } catch (e) {
      if (version === generation) problem(e);
    }
    if (version === generation)
      poll = setTimeout(() => cycle(version), include || rows.some((r) => !terminal(r.state)) ? 1800 : 9000);
  }
  function filter(value) {
    source = value;
    document
      .querySelectorAll('[data-act="mode"]')
      .forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === value)));
    look();
  }
  return {
    page,
    older,
    filter,
    search: (value) => {
      search = value.trim().toLowerCase();
      look();
    },
  };
})();
