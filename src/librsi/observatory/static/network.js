/* Present the public Exchange adapter. Only explicit actions contact a registry. */
"use strict";

const networkView = (() => {
  let snapshot,
    pending = 0,
    ticket = 0;
  const fromUnix = (n) => date(n * 1000);
  const signed = (n) => (Number.isFinite(n) ? (n > 0 ? "+" : "") + fmt(n, 4) : "Unknown");
  const setup = () => `<details class="note"><summary>Connect your own installation</summary>
    <p>Ask the operator for the trusted registry origin, destination and family. Set LIBRSI_EXCHANGE_ORIGIN, LIBRSI_EXCHANGE_DESTINATION and LIBRSI_EXCHANGE_FAMILY on the host. For a private registry set LIBRSI_EXCHANGE_ACTOR and LIBRSI_EXCHANGE_KEY_FILE as well.</p>
    <pre>librsi observe --network-factory librsi.observatory.network:from_environment</pre>
    <p>The built-in adapter can read shared findings. A trusted host may register its own local profile, trial or approved draft. Choose Connect here after startup. Never put a key in a report or goal.</p></details>`;
  function flow(events) {
    const wire = events?.filter((e) => e.kind === "network");
    function station(title, icon, subtitle, latest, signals = []) {
      const note = latest
        ? `<button class="stationEvent" data-act="event" data-v="${latest.seq}">${esc(latest.title)} ${ico("right")}</button>`
        : `<small>${events ? "No activity recorded yet" : esc(subtitle)}</small>`;
      const chips = signals
        .map(
          (e) =>
            `<button class="tag ${e.sample.value < 0 ? "red" : "green"}" data-act="event" data-v="${e.seq}">${esc(e.sample.label + " " + signed(Math.round(e.sample.value * 100) / 100) + " " + e.sample.unit)}</button>`,
        )
        .join("");
      return `<div class="station stack"><div class="pair">${glyph(icon)}<h3>${esc(title)}</h3></div>${note}${chips ? `<div class="row">${chips}</div>` : ""}</div>`;
    }
    const owned = (id) =>
      events?.filter((e) => e.actor?.startsWith(id + " · ") && e.kind !== "network") || [];
    const measured = (id) => owned(id).filter((e) => e.kind === "finding" && e.sample);
    return `<div class="flow">
      ${station("A · Packing lab", "box", "Tests a packing rule on fresh orders.", owned("A").at(-1), measured("A"))}
      ${ico("arrow")}
      ${station("Exchange", "network", "Shares reviewed methods and aggregates over local HTTP.", wire?.at(-1) || events?.find((e) => e.actor === "Exchange"))}
      ${ico("arrow")}
      ${station("B · Dispatch", "runs", "Verifies the rule locally and retests it after a change.", owned("B").at(-1), measured("B"))}
    </div>`;
  }
  function trace(r) {
    if (r.plan.key !== "network" || r.mode !== "demo") return "";
    const sent = r.events.filter((e) => e.kind === "network");
    return `<section class="card transfer">
      <div class="cardTitle"><h2>What each application knows</h2>${btn("exchanges", "Exchange activity (" + sent.length + ")", "network", "link", "", !sent.length)}</div>
      ${flow(r.events)}
      <div class="pair note">${ico("shield")}Orders, individual scores and budgets stay private. Gain is measured in percentage points (pp).</div>
    </section>`;
  }
  function exchanges() {
    const items = run.events
      .filter((e) => e.kind === "network")
      .map(
        (e) => `<button class="listItem" data-act="event" data-v="${e.seq}">
      <span class="grow stack tight"><small>#${e.seq} · ${esc(e.actor)}</small><b>${esc(e.title)}</b><small>${esc(e.detail)}</small></span>${ico("right")}</button>`,
      )
      .join("");
    show(
      "Exchange activity",
      `<p>Only transfers and changes observed by event ${run.seq}. Select an entry to inspect the evidence.</p><div class="list">${items}</div>`,
    );
  }
  function lab() {
    const recent = historyRows.find((r) => r.plan?.key === "network" && r.mode === "demo");
    const demo = info.demos.find((d) => d.key === "network");
    return `<section class="card stack loose">
      <div class="between"><h2>Share a discovery between two applications</h2>${tag(offline ? "Recorded demo" : "Local demo", "violet", "demos")}</div>
      ${flow()}
      <div class="between"><p class="grow note">Fresh identities and generated orders. Your application stays separate.</p>
      <div class="actions">
        ${recent ? go(urlFor(recent.id), offline ? "Open recording" : "Open last run", "replay") : ""}
        ${info.readonly ? "" : btn("demo", "Run network demo", "play", "primary", "network", !demo?.available)}
      </div></div>
      ${demo && !demo.available && !info.readonly ? `<div class="notice">${esc(demo.setup)}</div>` : ""}</section>`;
  }

  function registry() {
    const s = snapshot;
    if (!s?.configured)
      return `<section class="card stack loose">
      <div class="between"><h2>Your application</h2>${tag("Disconnected", "", "dot")}</div>
      <p>No registry is configured. You can try the two-application demo without connecting to any external service.</p>${setup()}</section>`;
    const stage =
      s.busy || pending ? "Working" : s.connected ? (s.stale ? "Stale" : "Connected") : "Disconnected";
    return `<section class="card stack">
      <div class="between"><h2>${esc(s.instance)}</h2>${tag(stage, s.stale ? "orange" : s.connected ? "green" : "", "dot")}</div>
      ${dl(
        [
          ["Destination", s.destination],
          s.connected && ["Registry", s.registry],
          ["Family", s.family],
          ["Identity", s.actor || "Anonymous"],
          ["Role", cap(s.role)],
          ["Local profile", s.profile ? "Registered" : "Inspect only"],
          s.connected && ["Checked", fromUnix(s.updated_at)],
        ],
        "compact",
      )}
      <div class="actions">
        ${
          s.connected
            ? btn("exchangeRefresh", "Refresh", "replay", "", "", s.busy || pending)
            : btn("connect", "Connect", "network", "primary", "", s.busy || pending)
        }
        ${s.connected || s.busy || pending ? btn("disconnect", "Disconnect", "", "link danger") : ""}
      </div>
      <small>Connecting or refreshing sends your family query and requested finding IDs to the registered destination. Reading this page uses only the local snapshot.</small>
      ${s.stale ? '<p class="notice">This snapshot is stale. Refresh before making a decision.</p>' : ""}
      ${s.connected ? "<small>Disconnect to clear this snapshot and stop new requests. Work already in progress may still finish.</small>" : setup()}</section>`;
  }

  function updates(s) {
    if (!s?.changes.length) return "";
    return `<section class="card stack"><h2>Since the last check</h2>${s.changes.map((c) => `<div class="between">${esc(c.title)}${statusTag(c.state)}</div>`).join("")}
      ${raw("Changed finding IDs", s.changes)}</section>`;
  }

  function trial(f) {
    const t = snapshot.verification;
    if (!t || f.root !== t.root) return "";
    return `<div class="stack">
      <div class="between"><h4>Local verification</h4>${statusTag(t.state)}</div>
      ${dl(
        [
          ["Evaluation limit", fmt(t.evaluations)],
          ["Prepaid value", money(t.cost_usd)],
          ["Approved until", fromUnix(t.valid_until)],
        ],
        "compact",
      )}
      <p>${t.state === "available" ? "Check current registry authority, then compare on the host’s private panel. No publication or activation." : "Only a current, unused host grant permits verification."}</p>
      ${t.state === "available" ? btn("verify", "Start local verification", "play", "primary", t.root, snapshot.busy) : go("runs", "Inspect local history", "runs", "link")}
    </div>`;
  }
  function review(root) {
    const f = snapshot.findings.find((x) => x.root === root);
    if (!f) return;
    const reports = f.reports
      .map(
        (e) => `<div class="receipt stack">
      <div class="between"><b>${esc(e.actor)}</b>${tag(e.internal ? "Same organization" : "Other organization")}</div>
      ${dl(
        [
          ["Gain", signed(e.gain) + " " + f.unit],
          ["Groups", fmt(e.groups)],
          ["Cases", cap(e.basis)],
          ["Failures", fmt(e.failures)],
          ["Breaches", fmt(e.breaches)],
          ["Expires", fromUnix(e.expires_at)],
        ],
        "compact",
      )}
    </div>`,
      )
      .join("");
    show(
      f.title,
      `<div class="row reviewedNetwork">${statusTag(f.state)}${tag("Local assessment · " + cap(f.decision), "violet")}</div>
      <p>${esc(f.summary)}</p>
      ${f.reasons.length ? list(f.reasons.map(cap)) : ""}
      ${!snapshot.profile ? '<p class="notice info">The host has no local profile. Relevance is unknown.</p>' : ""}
      ${sub("Limits of this evidence", f.limitations)}
      ${
        f.assessment
          ? `<div class="stack"><h4>Local assessment · forecast</h4>
        ${dl(
          [
            ["Gain bounds", fmt(f.assessment.lower, 4) + " to " + fmt(f.assessment.upper, 4) + " " + f.unit],
            [
              "Estimated net value",
              f.assessment.conservative_net == null ? "No estimate" : money(f.assessment.conservative_net),
            ],
            ["Break-even uses", f.assessment.break_even_uses],
            ["Outside reports included", fmt(f.assessment.external_reports)],
          ],
          "compact",
        )}
        <small>These estimates depend on the registered profile and reported studies. Local verification and adoption are separate decisions.</small></div>`
          : ""
      }
      ${trial(f)}
      ${dl([
        ["Publisher", f.publisher],
        ["Method", f.method],
        ["Version", f.version],
        ["Baseline", f.baseline],
        ["Metric", f.metric + " · " + f.direction],
        ["Measured", fromUnix(f.measured_at)],
        ["Reported study cost", money(f.reported_cost)],
        ["Source gain", signed(f.gain) + " " + f.unit],
        ["Evidence", fmt(f.groups) + " groups · " + cap(f.basis)],
        ["Failures", fmt(f.failures)],
        ["Breaches", fmt(f.breaches)],
        ["Terms", f.terms],
        ["Expires", fromUnix(f.expires_at)],
      ])}
      <section class="stack"><h4>Reports · ${fmt(f.reports.length)} retained · ${fmt(f.retracted)} retracted</h4>
      ${reports || '<p class="note">No further evidence in this snapshot.</p>'}</section>
      ${raw("Review record", f)}`,
    );
  }

  function incoming(s) {
    const items = s.findings
      .map(
        (f) => `<button data-act="reviewFinding" data-v="${esc(f.root)}" class="listItem">
      <span class="grow stack tight"><b>${esc(f.title)}</b><small>${esc(f.publisher)} · v${fmt(f.version)} · ${esc(f.summary)}</small>
      <small>Reported ${signed(f.gain)} ${esc(f.unit)} · ${fmt(f.groups)} groups · ${fmt(f.reports.length)} reports</small></span>
      ${statusTag(f.state === "published" ? f.decision : f.state)} ${ico("right")}</button>`,
      )
      .join("");
    return `<section class="card stack">
      <div class="between"><h2>Shared findings</h2>${tag(fmt(s.findings.length) + " in view")}</div>
      ${
        items
          ? `<p>Review the source and any reports before considering a local test. A favorable assessment alone grants no authority.</p><div class="list">${items}</div>`
          : empty(
              "findings",
              "No findings in this snapshot",
              "Check the family and destination or refresh when another finding is available.",
            )
      }
      ${s.partial ? "<small>Showing a partial family page and any registered trial. Use the Exchange client for additional pages.</small>" : ""}
      ${s.verification && !s.findings.some((f) => f.root === s.verification.root) ? `<p class="notice">Registered trial · ${esc(cap(s.verification.state))}. Its finding is outside this snapshot.</p>` : ""}
    </section>`;
  }
  function outbound(s) {
    const d = s.publication;
    if (!d) return "";
    return `<section class="card stack"><div class="between"><h2>Outgoing finding</h2>${statusTag(d.state)}</div>
      <div><h3>${esc(d.title)}</h3><p>${esc(d.summary)}</p></div>
      ${btn("draft", "Review disclosure", "eye", "", d.root)}</section>`;
  }
  function draft(root) {
    const d = snapshot.publication;
    if (!d || root !== d.root) return;
    show(
      "Review disclosure",
      `<div class="row reviewedNetwork">${statusTag(d.state)}${tag(d.terms)}</div>
      <h3>${esc(d.title)}</h3>
      ${dl([
        ["From", snapshot.actor],
        ["To", snapshot.destination],
        ["Package ID", root],
      ])}
      <h4>Exact outgoing package</h4><pre tabindex="0">${esc(JSON.stringify(d.package, null, 2))}</pre>
      ${
        d.state === "available"
          ? `<p class="notice">Submitting sends this package for registry review. Copies disclosed to others may persist after withdrawal. No local activation will follow.</p>
        <div class="actions foot">${btn("close", "Keep private")}${btn("publish", "Authorize and submit", "arrow", "primary", root, snapshot.busy)}</div>`
          : ""
      }`,
    );
  }

  function render() {
    const s = snapshot;
    const registryPane = offline
      ? ""
      : s?.connected
        ? `<div class="dashboard">
      <div class="stack loose">${updates(s)}${incoming(s)}${outbound(s)}</div>${registry()}</div>`
        : registry();
    preserve(
      heading("Network", "Follow a shared finding from its source to a local decision.") +
        `<div class="stack loose">${s?.configured ? registryPane + lab() : lab() + registryPane}</div>`,
    );
  }
  function scheduleCheck(version) {
    clearTimeout(poll);
    // This reads expiration and grant state from the host without registry calls.
    if (info.features.network)
      poll = setTimeout(
        () =>
          read(version).catch((error) => {
            if (version !== generation) return;
            if (dialog.querySelector(".reviewedNetwork")) dialog.close();
            snapshot = null;
            problem(error);
            doc.innerHTML = empty(
              "network",
              "Local snapshot unavailable",
              "Reconnect to the local service to inspect the latest registry state.",
              btn("retry", "Try again", "replay"),
            );
          }),
        snapshot?.busy ? 1000 : 10000,
      );
  }
  async function read(version) {
    if (version !== generation) return;
    const id = ++ticket;
    const state = info.features.network ? await api("/api/network") : null;
    if (id !== ticket || version !== generation) return;
    const changed = JSON.stringify(state) !== JSON.stringify(snapshot);
    if (changed && dialog.open && dialog.querySelector(".reviewedNetwork")) {
      dialog.close();
      toast("The local network snapshot changed. Review it before acting.");
    }
    snapshot = state;
    pending = 0;
    fault();
    if (changed || !doc.querySelector(".flow")) render();
    scheduleCheck(version);
  }
  async function update(action, extra = {}) {
    const version = generation,
      id = ++ticket;
    clearTimeout(poll);
    pending = id;
    if (!dialog.open) render();
    try {
      const state = await api("/api/network", { action, ...extra });
      if (id !== ticket || version !== generation) return;
      snapshot = state;
      dialog.close();
      fault();
      toast(
        action === "disconnect"
          ? "Local connection cleared."
          : action === "publish"
            ? "Registry receipt · " + cap(state.publication?.state)
            : "Local snapshot updated.",
      );
    } catch (e) {
      if (id !== ticket || version !== generation) return;
      dialog.close();
      // Never keep displaying inaccessible data after revocation or a failed action.
      const local = await api("/api/network").catch(() => null);
      if (id !== ticket || version !== generation) return;
      snapshot = local;
      throw e;
    } finally {
      if (pending === id) pending = 0;
      if (id === ticket && version === generation) {
        render();
        scheduleCheck(version);
      }
    }
  }
  function command(action, value) {
    switch (action) {
      case "connect":
      case "disconnect":
        return update(action);
      case "exchangeRefresh":
        return update("refresh");
      case "reviewFinding":
        return review(value);
      case "draft":
        return draft(value);
      case "publish":
        return update("publish", { root: value, disclose: true });
      case "verify":
        return submit({ network: { action: "verify", root: value } });
    }
  }
  return { read, command, exchanges, trace };
})();
