/* Local histories and opaque IDs from other, independently owned journals. */
"use strict";

const library = (() => {
  let search, source, scope, native, rows, canPage, include, revision;
  let demo, observed, checked;
  const summary = (row, seq) => urlFor(row.id) + (seq ? "?inspect=" + seq : "");
  const evidence = (r) => r.findings || findings(r.events || []).filter((e) => e.kind !== "result");
  function group(r) {
    const final = r.outcome;
    const events = evidence(r);
    const title = final?.title || r.latest || r.events?.at(-1)?.title || r.plan.title;
    const decision = final?.decision || r.state;
    const matches = events.filter(
      (f) =>
        !(final && f.seq === r.seq - 1 && f.title === title) &&
        (!search ||
          [f.detail, f.title, f.actor, f.disposition, r.plan.title]
            .join(" ")
            .toLowerCase()
            .includes(search)),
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
        <small>${esc(note)}</small></div>${workspace.status(r)}${ico("right")}</a>`;
  }
  function matches(r) {
    return (
      !search ||
      [
        r.id,
        r.title,
        r.kind,
        r.plan?.title,
        r.plan?.objective,
        r.latest,
        r.state,
        r.outcome?.title,
        r.outcome?.summary,
        r.outcome?.decision,
        ...evidence(r).map((f) => [f.title, f.detail, f.actor, f.disposition].join(" ")),
      ]
        .join(" ")
        .toLowerCase()
        .includes(search)
    );
  }

  function watched() {
    if (!native) return '<p role="status">Checking watched journals…</p>';
    const messages = native.issues.map((t) => `<p class="notice">${esc(t)}</p>`).join("");
    const active = workspace.sorted(native);
    function link(j) {
      const entry = observed.get(j.id);
      if (entry?.plan) {
        if (!matches(entry) && !matches(j)) return "";
        return scope && (entry.outcome || evidence(entry).length)
          ? group(entry)
          : workspace.row(entry);
      }
      if (!matches(j)) return "";
      const message = entry?.error
        ? "Evidence unavailable · inspect to retry"
        : j.steps == null
          ? "Inspect to validate the pass"
          : fmt(j.steps) + " indexed record" + (j.steps === 1 ? "" : "s");
      return `<a class="listItem" href="#${esc(urlFor(j.id))}">${glyph("eye", "blue")}<span class="grow"><b class="itemTitle">${esc(j.title)}</b><small>${esc(message)} · Read only</small></span>${ico("right")}</a>`;
    }
    const section = (items, title) =>
      items
        ? `<div class="stack"><h3>${title}</h3><div class="${scope ? "stack loose" : "list"}">${items}</div></div>`
        : "";
    const main = active
      .filter((j) => j.kind !== "runtime")
      .map(link)
      .join("");
    const calls = active
      .filter((j) => j.kind === "runtime")
      .map(link)
      .join("");
    const remaining = active.length > checked;
    return `<section class="stack loose">
      <div class="between"><h2>Watched workspace</h2>${tag("Read only", "", "eye")}</div>
      <p>${scope ? "Checked outcomes appear alongside journals awaiting inspection. " : ""}Only the original host controls these investigations. Individual histories can be part of a larger pass.</p>
      ${messages}${section(main, "Investigations and learning")}${section(calls, "Runtime histories")}
      ${!main && !calls && !messages ? "<p>No matching journals on this host.</p>" : ""}
      ${remaining ? btn("watchedMore", "Inspect the next four journals", "eye", "sm") : ""}</section>`;
  }

  function look() {
    if ($("#results")) retainFocus(renderResults);
  }

  function renderResults() {
    if (source === "watched") {
      $("#results").innerHTML = watched();
      return;
    }
    const items = rows
      .filter((r) => matches(r) && (!scope || (r.plan && (r.outcome || evidence(r).length))))
      .map(scope ? group : entry)
      .join("");
    const older =
      canPage && !offline
        ? `<div class="line actions">${btn("older", "Load earlier records", "clock", "sm")}<small>Searching loaded history</small></div>`
        : "";
    const emptyTitle =
      search || canPage
        ? "No matches on this page"
        : scope
          ? "No findings yet"
          : demo
            ? "No demonstrations saved"
            : "No application investigations yet";
    const note =
      search || canPage
        ? "Try another search term or load earlier records."
        : demo
          ? "Open the catalog to choose an example."
          : scope
            ? "A finding appears when an investigation records evidence or reaches a decision."
            : "Connect an application or open an existing history folder.";
    const action = demo
      ? go("demos", "Open catalog", "demos")
      : scope
        ? go("runs", "See investigations", "runs")
        : workspace.hasTarget()
          ? btn("new", "New investigation", "plus")
          : btn("connect", "Connection options", "connections");
    $("#results").innerHTML =
      (items || empty(scope ? "findings" : "runs", emptyTitle, note, action)) + older;
  }

  async function older() {
    const captured = revision;
    const cursor = rows.at(-1)?.cursor;
    const page = await getHistory(demo ? "demo" : "live", 51, cursor);
    if (captured !== generation || cursor !== rows.at(-1)?.cursor) return;
    canPage = page.length > 50;
    const known = new Set(rows.map((r) => r.id));
    rows.push(...page.slice(0, 50).filter((r) => !known.has(r.id)));
    look();
  }

  function page(params) {
    revision = generation;
    demo = route === "demo-history";
    rows = offline ? historyRows.slice() : historyRows.slice(0, 100);
    canPage = !offline && historyRows.length > 100;
    scope = route === "findings";
    search = "";
    native = null;
    observed = new Map();
    checked = 4;
    include = info.features.native && !demo;
    source =
      include && (params.get("source") === "watched" || (!params.has("source") && !rows.length))
        ? "watched"
        : "live";
    doc.innerHTML =
      heading(
        demo ? "Demonstration history" : scope ? "Findings" : "Investigations",
        demo
          ? "Isolated examples saved in this workspace."
          : scope
            ? "Review decisions, partial findings and evidence for keeping a baseline."
            : "Inspect application work and the evidence behind each decision.",
        demo ? go("demos", "Catalog", "demos") : "",
      ) +
      `<section class="card"><div class="cardTitle">
      ${
        include
          ? tabs(
              "mode",
              [
                ["live", "Application"],
                ["watched", "Watched"],
              ],
              source,
              "History source",
            )
          : `<h2>${demo ? "Isolated runs" : "Application history"}</h2>`
      }
      <input id="search" type="search" aria-label="Search history" placeholder="Search loaded history"></div>
      <div class="${scope ? "stack loose" : "list"}" id="results"></div></section>`;
    look();
    if (!offline) cycle(revision, true);
  }

  async function inspectBatch(version) {
    if (!native || source !== "watched") return;
    for (const j of workspace.sorted(native).slice(0, checked)) {
      if (generation !== version || source !== "watched") return;
      const previous = observed.get(j.id);
      if (previous?.revision === j.revision && j.kind !== "learning") continue;
      const item = await getRun(j.id).catch(() => ({ error: true }));
      if (version !== generation) return;
      observed.set(j.id, item);
      if (
        source === "watched" &&
        (!previous || previous.revision !== item.revision || previous.error !== item.error)
      )
        look();
    }
  }

  async function cycle(version, first = false) {
    if (version !== generation) return;
    try {
      const [inventory, batch] = await Promise.all([
        include ? api("/api/native") : null,
        first ? null : getHistory(demo ? "demo" : "live"),
      ]);
      if (version !== generation) return;
      if (inventory && JSON.stringify(inventory) !== JSON.stringify(native)) {
        native = inventory;
        for (const [id, r] of observed)
          if (!inventory.journals.some((j) => j.id === id && j.revision === r.revision))
            observed.delete(id);
        if (source === "watched") look();
      }
      if (batch) {
        const fresh = batch.slice(0, 100);
        const prior = new Map(rows.map((r) => [r.id, r]));
        // A burst of more than one page can move the entire leading window.
        // Drop the disconnected tail instead of silently splicing across a gap.
        const reset = rows.length && (!fresh.length || !batch.some((r) => prior.has(r.id)));
        let list = fresh;
        if (!reset && fresh.length === 100) {
          const tail = rows.filter((r) => r.cursor < fresh.at(-1).cursor);
          const pending = tail.filter((r) => !terminal(r.state) && r.state !== "unavailable");
          for (const r of pending) {
            const [current] = await getHistory(demo ? "demo" : "live", 1, r.cursor + 1);
            if (version !== generation) return;
            if (current?.id === r.id) tail[tail.indexOf(r)] = current;
          }
          list = fresh.concat(tail);
        }
        if (version !== generation) return;
        if (rows.length !== prior.size) {
          poll = setTimeout(() => cycle(version), 100);
          return;
        }
        if (reset || list.length <= 100) canPage = batch.length > 100;
        const changed = list.filter(
          (r) => prior.get(r.id)?.revision !== r.revision || prior.get(r.id)?.state !== r.state,
        );
        if (changed.length || list.length !== rows.length) {
          const finished = changed.find(
            (r) => r.outcome && prior.get(r.id)?.outcome?.title !== r.outcome.title,
          );
          if (reset) toast("History has changed. Load earlier records to continue.");
          else if (finished && source !== "watched")
            toast("New decision · " + finished.outcome.title);
          rows = list;
          historyRows = batch;
          if (source !== "watched") look();
        }
      }
      if (stale) fault();
      await inspectBatch(version);
    } catch (e) {
      if (version === generation) problem(e);
    }
    if (version === generation)
      poll = setTimeout(
        () => cycle(version),
        include || rows.some((r) => !terminal(r.state)) ? 3500 : 9000,
      );
  }

  function filter(value) {
    source = value;
    history.replaceState(null, "", "#" + route + "?source=" + source);
    document
      .querySelectorAll('[data-act="mode"]')
      .forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === value)));
    look();
    if (source === "watched") return inspectBatch(revision);
  }

  return {
    page,
    older,
    filter,
    more: () => {
      checked += 4;
      return inspectBatch(revision);
    },
    search: (value) => {
      search = value.trim().toLowerCase();
      look();
    },
  };
})();
