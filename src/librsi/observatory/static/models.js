/* Registered host identities only. The browser never accepts a credential. */
"use strict";

const modelView = (() => {
  let book,
    policy,
    editing,
    editingIndex,
    writing = null,
    changeId = 0;
  const preferences = {
    balanced: "Balanced",
    economy: "Economy",
    quality: "Maximum quality",
    latency: "Minimum latency",
    local: "Local only",
  };
  const modes = { off: "Off", manual: "Manual", auto: "Automatic" };
  const registered = (id) => book.connections.find((c) => c.provider === id);
  const provider = (id) => book.providers.find((c) => c.id === id);
  const available = () =>
    book.providers.filter((p) => registered(p.id)?.enabled && registered(p.id)?.health !== "changed");
  const source = (p) =>
    p.source === "none" ? "No credential" : p.source === "host" ? "Managed by host" : p.source;
  const account = (p) => (p.label === p.id ? p.label : p.label + " (" + p.id + ")");
  const description = (m) =>
    (provider(m.provider) ? account(provider(m.provider)) : m.provider) +
    " / " +
    m.model +
    (m.effort === "default" ? "" : " · " + m.effort);
  const options = (items, current) =>
    items
      .map(
        ([k, title]) =>
          `<option value="${esc(k)}" ${String(k) === String(current) ? "selected" : ""}>${esc(title)}</option>`,
      )
      .join("");
  const number = (
    id,
    label,
    value,
    min = 0,
    max = 1000000,
    step = "any",
  ) => `<label class="stack">${esc(label)}
    <input type="number" required id="${id}" min="${min}" max="${max}" step="${step}" value="${esc(value)}"></label>`;
  const val = (id) => $("#" + id).valueAsNumber;
  const badge = (c) => {
    const p = provider(c.provider);
    if (!c.enabled) return tag("Disabled");
    if (!p || c.health === "changed") return tag("Registration changed", "orange");
    if (!p.ready) return tag("Source missing", "orange");
    return tag(
      cap(c.health),
      c.health === "available" ? "green" : c.health === "unavailable" ? "orange" : "",
      "dot",
    );
  };
  function providerRow(c) {
    const p = provider(c.provider);
    const valid = p && c.health !== "changed",
      id = c.provider;
    const hint = !valid
      ? "Remove and add this connection after reviewing the host registration."
      : !p.ready
        ? "Supply " + p.source + " outside the dashboard and restart Observatory."
        : !p.discovery
          ? "Use a host-approved identifier. This source has no catalog."
          : c.health === "unavailable"
            ? "Check the host and credential source. No inference was requested."
            : c.checked
              ? fmt(c.models.length) + " models listed · Checked " + date(c.checked)
              : "Model list has not been requested.";
    return `<section class="registered stack"><div class="between"><div class="pair">${glyph(p?.local ? "work" : "connections", "gray")}
      <div><h3>${esc(p ? account(p) : id)}</h3><small>${p?.local ? "Local" : "Hosted"} · ${esc(valid ? source(p) : id)}</small></div></div>${badge(c)}</div>
      <p class="note">${esc(hint)}</p>
      <div class="actions">${valid && p.discovery ? btn("check", "Check models", "replay", "sm", id, !p.ready || !c.enabled) : ""}
      ${valid ? btn("useModel", "Choose model", "plus", "sm", id, !c.enabled) : ""}
      ${valid ? btn(c.enabled ? "disable" : "enable", c.enabled ? "Disable" : "Enable", "", "link", id) : ""}
      ${btn("removeConnection", "Remove", "", "link danger", id)}</div></section>`;
  }
  function overview() {
    const plan = book.policy;
    const active = plan.mode !== "off";
    const missing = plan.models.some(
      (m) =>
        !registered(m.provider)?.enabled ||
        !provider(m.provider)?.ready ||
        registered(m.provider)?.health === "changed",
    );
    const add = btn(
      "addConnection",
      "Add connection",
      "plus",
      "primary",
      "",
      book.providers.every((p) => registered(p.id)),
    );
    const edit = btn("policy", "Edit policy", "settings", "", "", !available().length && !active);
    const chips = plan.models
      .map(
        (
          m,
          i,
        ) => `<div class="pair top">${ico("cpu", "accent")}<div><b>${esc(description(m))}</b><small>
      ${i === 0 && plan.mode === "manual" ? "Default · " : ""}${esc(m.revision || "No separate revision pin")}</small></div></div>`,
      )
      .join("");
    doc.innerHTML =
      heading(
        "Model connections",
        "Choose providers for investigations that permit model use.",
        add,
      ) +
      `<div class="dashboard">
      <div class="stack loose">
        <section class="card stack loose"><div class="between"><h2>Model providers</h2>${tag(fmt(book.connections.length) + " registered")}</div>
        ${
          book.connections.length
            ? book.connections.map(providerRow).join("")
            : empty(
                "connections",
                "No connections yet",
                "Choose a local inference server, a hosted API or a provider registered by your application. You can also use libRSI without a model.",
                btn("addConnection", "Choose a provider", "plus"),
              )
        }
        <small><b>Check models</b> requests a catalog from the provider. It sends no task and requests no inference. A listing confirms neither quota nor support for a specific task.</small>
        </section>
        ${
          provider("ollama")?.local
            ? `<section class="card stack">
          <div class="between"><h2>Use Ollama locally</h2>${tag("Optional", "", "work")}</div>
          <p>If Ollama is installed on the computer hosting Observatory, start it there with <code>ollama serve</code> unless it is already running. In another terminal, check which models are available.</p>
          <pre tabindex="0">ollama list</pre>
          <small>Installing a model separately can download files and use disk space. Choose an approved model that fits your task and context window.</small>
          <p>Add the local provider, then choose <b>Check models</b>. Set call and token ceilings. A zero dollar cap can suit local inference. Compute and time still count.</p>
          <div class="actions">${!registered("ollama") ? btn("add", "Add Ollama", "plus", "", "ollama") : tag("Registered", "green", "check")}</div>
          <small>Adding a provider saves its registration. Observatory never runs an installer or downloads weights.</small>
        </section>`
            : ""
        }
        <section class="card stack"><h2>Other providers and host adapters</h2>
        <p>Keep credentials in the host environment. Register additional compatible endpoints with an operator-owned file or load a trusted Python provider at startup.</p>
        <details><summary>Setup commands and sources</summary>
        ${dl(book.providers.map((p) => [p.label, source(p)]))}
        <pre>librsi observe --connection-file providers.json
librsi observe --provider-factory my_app.models:register</pre>
        <p class="note">Restart after changing credential sources. A managed reasoning backend must enforce its own token and cost limits. Keep identifier fields free of private text.</p></details>
        </section></div>
      <section class="card stack loose">
        <div class="between"><h2>Model selection</h2>${tag(modes[plan.mode], active ? "violet" : "", "dot")}</div>
        <p>${active ? (plan.mode === "manual" ? "Use the default model unless a role has its own explicit pin." : "Choose from the approved list by task requirements and policy.") : "Use local procedures without model inference."}</p>
        ${active && missing ? '<div class="notice">A selected source is disabled or unavailable. A pinned model cannot be replaced automatically.</div>' : ""}
        ${chips}
        ${
          active
            ? dl(
                [
                  ["Preference", preferences[plan.preference]],
                  ["Calls per run", fmt(plan.calls)],
                  ["Total tokens", fmt(plan.tokens)],
                  ["Output per call", fmt(plan.output_tokens)],
                  ["Spend limit", money(plan.max_usd)],
                  ["Role pins", fmt(Object.keys(plan.roles).length)],
                  ["Escalation", plan.mode === "auto" && plan.escalate ? "If authorized" : "Off"],
                ],
                "compact",
              )
            : ""
        }
        <div class="actions">${edit}${active ? btn("off", "Turn off", "", "link") : ""}</div>
        <small>Saving a policy never launches work. New investigations still require a scoped disclosure and spending decision.</small>
        <div class="stack line"><h3>What can a model do?</h3>
          <p>The goal form can request advice after measurement. Host code can separately authorize proposals, reflection or candidate generation through a scoped session.</p>
          <p>A model cannot approve its own work. Inspect the recorded role, attempts and debits in an investigation. A selected provider alone gives no evidence it ran.</p>
          ${go("retrieval", "Inspect a recorded model investigation", "arrow", "link")}
        </div>
      </section></div>`;
  }
  async function refresh(version) {
    const snapshot = await api("/api/connections");
    if (version === generation) {
      book = snapshot;
      overview();
    }
  }
  async function change(action, value) {
    // A catalog lookup may block on I/O. Allow revocation to win the
    // revision check without waiting for the provider to respond.
    if (writing && !(writing === "check" && ["disable", "off", "remove"].includes(action)))
      throw new ApiError("An update is pending. Wait for its receipt and try again.");
    const version = generation,
      ticket = ++changeId;
    const origin = dialog.open ? $("#dialogTitle") : null;
    writing = action;
    try {
      const snapshot = await api("/api/connections", { action, revision: book.revision, ...value });
      if (version !== generation || ticket !== changeId) return;
      if (!origin && dialog.open && dialog.querySelector("#policyForm,#choiceForm")) {
        dialog.close();
        book = snapshot;
        overview();
        toast("The settings changed. Reopen and review the latest policy.");
        return;
      }
      if (origin && origin === $("#dialogTitle")) dialog.close();
      book = snapshot;
      overview();
      const message =
        action === "check"
          ? "Catalog check · " + cap(registered(value.provider).health)
          : action === "configure"
            ? "Model policy saved. No inference requested."
            : action === "add"
              ? "Connection added. No request sent."
              : "Connection updated.";
      toast(message);
    } catch (e) {
      if (version === generation && ticket === changeId) throw e;
    } finally {
      if (ticket === changeId) writing = null;
    }
  }
  function add() {
    const all = book.providers.filter((p) => !registered(p.id));
    show(
      "Add a connection",
      `<p>Select a registered source. Access stays with the host. You can check for models after adding it.</p>
      <div class="list">${all
        .map(
          (
            p,
          ) => `<button data-act="add" data-v="${esc(p.id)}" class="listItem">${glyph(p.local ? "work" : "connections")}
        <span class="grow"><b>${esc(account(p))}</b><small>${esc(source(p))}</small></span>${tag(!p.ready ? "Source missing" : p.local ? "Local" : "Hosted", !p.ready ? "orange" : "")}${ico("plus")}</button>`,
        )
        .join("")}</div>
      <small>No credentials or endpoint addresses are accepted here. Additions do not authorize disclosure.</small>`,
    );
  }
  function remove(id) {
    const selected = book.policy.models.some((m) => m.provider === id);
    show(
      "Remove connection",
      `<p>Remove ${esc(provider(id)?.label || id)} from this workspace? ${selected ? "This also removes the current model selections and turns inference off." : ""} The host credential remains outside Observatory.</p>
    <div class="actions foot">${btn("close", "Keep connection")}${btn("remove", "Remove", "close", "danger", id)}</div>`,
    );
  }
  function start(id) {
    policy = structuredClone(book.policy);
    if (id) {
      if (policy.mode === "off") policy.mode = "manual";
      choose(policy.models.length, id);
    } else form();
  }

  function capture() {
    if (!$("#policyForm")) return;
    policy.mode = $("#modelMode").value;
    policy.preference = $("#preference").value;
    for (const key of ["calls", "tokens", "output_tokens", "max_usd", "minimum_quality"])
      policy[key] = val(key);
    policy.escalate = $("#escalate").checked;
    policy.roles = {};
    for (const el of dialog.querySelectorAll("select[data-role]")) {
      if (el.value !== "") policy.roles[el.dataset.role] = Number(el.value);
    }
  }
  function allowChange(index) {
    const pins = Object.keys(policy.roles).filter((role) => policy.roles[role] === index);
    if (pins.length)
      throw new ApiError(
        "Reassign or clear these role pins before replacing this choice: " +
          pins.map(cap).join(", ") +
          ".",
      );
  }
  function reorder(index, drop = false) {
    capture();
    if (drop) allowChange(index);
    // Role pins identify a particular approved row even across a reorder.
    const pins = Object.entries(policy.roles).map(([role, i]) => [role, policy.models[i]]);
    const [m] = policy.models.splice(index, 1);
    if (!drop) policy.models.unshift(m);
    const update = pins.map(([role, item]) => [role, policy.models.indexOf(item)]);
    policy.roles = Object.fromEntries(update.filter(([, n]) => n !== -1));
    form();
  }
  function form() {
    const rows = policy.models
      .map(
        (m, i) => `<div class="between modelOption">
      <div class="grow"><b>${esc(description(m))}</b>
      <small>Choice ${i + 1} · ${provider(m.provider)?.local ? "Local" : "Hosted"} · ${money(m.usd_per_million)} per million tokens</small>
      ${!registered(m.provider)?.enabled ? tag("Disabled", "orange") : ""}</div>
      <div class="actions">${i ? btn("firstModel", "Make first", "", "link", i) : ""}
      ${btn("editModel", "Edit", "", "link", i)}${btn("deleteModel", "Remove", "", "link danger", i)}</div></div>`,
      )
      .join("");
    const roles = book.roles
      .map((role) => {
        const choices = policy.models
          .map((m, i) => [i, i + 1 + ". " + description(m)])
          .filter(
            ([i]) =>
              !provider(policy.models[i].provider)?.typed_only ||
              book.typed_roles.includes(role) ||
              policy.roles[role] === i,
          );
        return `<label class="stack">${esc(cap(role))}<select data-role="${esc(role)}">${options([["", "Use policy"], ...choices], policy.roles[role] ?? "")}</select></label>`;
      })
      .join("");
    show(
      "Model selection",
      `<form id="policyForm" class="stack loose" autocomplete="off">
      <div class="stack tight"><label for="modelMode">Operation mode</label>
        <select id="modelMode">${options(Object.entries(modes), policy.mode)}</select><p class="note" id="modeNote"></p></div>
      <div id="policyFields" class="stack loose">
        <section class="stack tight">
          <div class="between"><h4>Authorized models</h4>${btn("newModel", "Add model", "plus", "sm", "", !available().length || policy.models.length >= 32)}</div>
          ${rows || '<p class="note">Choose an enabled connection and a model to continue.</p>'}
        </section>
        <div class="pair top">
          <label class="grow stack">Preference<select id="preference">${options(Object.entries(preferences), policy.preference)}</select></label>
          ${number("minimum_quality", "Min. quality (0–1)", policy.minimum_quality, 0, 1)}
        </div>
        <section class="stack"><h4>Limits for each investigation</h4>
          <div class="policyGrid">
          ${number("calls", "Maximum calls", policy.calls, 1, 128, 1)}
          ${number("max_usd", "Spending cap (USD)", policy.max_usd)}
          ${number("tokens", "Total tokens", policy.tokens, 1, 100000000, 1)}
          ${number("output_tokens", "Output tokens per call", policy.output_tokens, 1, 65536, 1)}
          </div>
          <small>Leave spending at zero for free local inference. Include input, output and provider overhead. Check your account’s limits separately.</small>
        </section>
        <label id="escalateRow" class="pair top"><input type="checkbox" id="escalate" ${policy.escalate ? "checked" : ""}>
          <span>Allow one eligible fallback after an invalid proposal
          <small>Requires available calls and budget. No escalation on a pinned role, a missing fact or an ambiguous charge.</small></span></label>
        <details><summary>Override roles · ${Object.keys(policy.roles).length} pinned</summary>
          <p class="note">Optional. A pinned role cannot switch to another provider or effort. The goal form uses reflection. Other roles are available through the host API.</p>
          <div class="policyGrid line">${roles}</div></details>
      </div>
      <div class="actions foot reviewFoot">${btn("close", "Discard")}<button type="submit" class="btn primary">Save policy</button></div>
      </form>`,
    );
    modeHint();
  }
  function modeHint() {
    const mode = $("#modelMode").value;
    for (const el of $("#policyFields").querySelectorAll("input,select"))
      el.disabled = mode === "off";
    $("#policyFields").hidden = mode === "off";
    $("#escalateRow").hidden = mode !== "auto";
    $("#preference").closest("label").hidden = mode === "off";
    $("#modeNote").textContent =
      mode === "off"
        ? "Block inference. Saving this selection retains the list for later review."
        : mode === "manual"
          ? "The first choice is the default. A pinned role overrides it. Only the local-only preference restricts manual selection."
          : "Rank eligible choices using their estimates and task needs. You can select multiple models on one account.";
  }
  function choose(index, sourceID) {
    editingIndex = index;
    editing = policy.models[index];
    const id = sourceID || editing?.provider || available()[0]?.id;
    const accounts = available().map((p) => [p.id, account(p)]);
    if (!accounts.some(([key]) => key === id))
      accounts.push([id, (provider(id)?.label || id) + " · Unavailable"]);
    show(
      editing ? "Edit model" : "Choose model",
      `<form id="choiceForm" autocomplete="off" class="stack loose">
      <label class="stack">Connection<select id="account">${options(accounts, id)}</select></label>
      <div class="stack loose" id="modelFields"></div>
      <div class="actions foot reviewFoot">${btn("policyBack", "Back", "back")}<button class="btn primary" type="submit">Use this choice</button></div>
      </form>`,
    );
    modelFields(id);
  }
  function modelFields(id) {
    const p = provider(id),
      catalog = registered(id);
    const m = editing?.provider === id ? editing : {};
    if (!p || !catalog?.enabled || catalog.health === "changed") {
      $("#modelFields").innerHTML =
        '<p class="notice">Enable this source before editing its model.</p>';
      $("#choiceForm button[type=submit]").disabled = true;
      return;
    }
    $("#choiceForm button[type=submit]").disabled = false;
    const ids = p.fixed_model ? [p.fixed_model] : catalog.models;
    const manual = !ids.length || Boolean(m.model && !ids.includes(m.model));
    const names = ids.map((k) => [k, k]);
    if (!p.fixed_model) names.push(["", "Enter an exact model ID"]);
    $("#modelFields").innerHTML = `<div class="stack tight">
      <label class="stack" ${!ids.length ? "hidden" : ""}>Model<select name="model" id="modelId">${options(names, manual ? "" : (m.model ?? ids[0]))}</select></label>
      <label class="stack" id="explicit" ${!manual ? "hidden" : ""}>Exact model ID<input type="text" id="exactId" maxlength="128" value="${esc(m.model || "")}" ${manual ? "required" : ""}></label>
      <small>${esc(ids.length ? (p.fixed_model ? "This host backend is pinned." : "The catalog does not establish quota or task support.") : p.discovery ? "Use an approved ID or run Check models from Connections." : "Your host provides model IDs.")}</small></div>
      <div class="policyGrid"><label class="stack">Reasoning effort<select id="effort">${options(
        p.efforts.map((e) => [e, cap(e)]),
        m.effort ?? p.efforts[0],
      )}</select></label>
      ${number("rate", "USD per million tokens", m.usd_per_million ?? (p.local ? 0 : ""))}</div>
      <small>Enter a conservative upper rate for all billable token types. Hosted models require a positive rate. No automatic price lookup.</small>
      <details><summary>Version and performance estimates</summary>
        <div class="stack"><label class="stack">Required reported revision (optional)<input type="text" id="modelRevision" maxlength="128" value="${esc(m.revision)}"></label>
          <div class="policyGrid">
          ${number("quality", "Quality (0–1)", m.quality ?? 0.5, 0, 1)}
          ${number("reliability", "Reliability (0–1)", m.reliability ?? 1, 0, 1)}
          ${number("latency", "Latency (ms)", m.latency_ms ?? 1000, 0, 3600000)}
          ${number("context", "Context tokens", m.context ?? 8192, 1, 10000000, 1)}
          </div>
          <small>Use comparable local measurements where available. Initial values are estimates, not benchmark results. Pin a reported snapshot if the requested model is an alias.</small>
        </div></details>`;
  }

  async function save(formId) {
    if (formId === "choiceForm") {
      const id = $("#account").value;
      const m = {
        provider: id,
        model: $("#modelId").value || $("#exactId").value.trim(),
        effort: $("#effort").value,
        revision: $("#modelRevision").value.trim(),
        usd_per_million: val("rate"),
        quality: val("quality"),
        reliability: val("reliability"),
        latency_ms: val("latency"),
        context: val("context"),
      };
      if (editing && ["model", "provider", "effort", "revision"].some((k) => editing[k] !== m[k]))
        allowChange(editingIndex);
      if (!m.model) throw new ApiError("Select or enter an approved model ID.");
      if (!provider(id)?.local && m.usd_per_million <= 0)
        throw new ApiError("Enter the hosted provider’s approved upper rate before continuing.");
      if (
        policy.models.some(
          (other, i) =>
            i !== editingIndex &&
            other.provider === id &&
            other.model === m.model &&
            other.effort === m.effort,
        )
      )
        throw new ApiError(
          "That model and effort are already listed. Choose a different model or effort.",
        );
      policy.models[editingIndex] = m;
      form();
      return;
    }
    if ($("#modelMode").value === "off") return off();
    capture();
    if (!policy.models.length) throw new ApiError("Select at least one approved model.");
    if (policy.tokens <= policy.output_tokens + 256)
      throw new ApiError(
        "Allow enough tokens for input and overhead as well as the requested output.",
      );
    if (policy.escalate && policy.mode === "auto" && (policy.calls < 2 || policy.models.length < 2))
      throw new ApiError(
        "A fallback requires two choices and at least two calls. Add both or disable escalation.",
      );
    if (policy.models.every((m) => !provider(m.provider)?.local) && policy.max_usd === 0)
      throw new ApiError(
        "The authorized list has only hosted models. Set a spending cap or leave model use off.",
      );
    return change("configure", { policy });
  }
  function off() {
    return change("off", {});
  }
  function field(el) {
    if (el.id === "modelMode") modeHint();
    if (["modelId", "effort", "exactId"].includes(el.id)) {
      // Model-specific terms and measurements do not transfer implicitly.
      const local = provider($("#account").value)?.local;
      $("#rate").value = local ? "0" : "";
      $("#modelRevision").value = "";
      $("#quality").value = "0.5";
      $("#reliability").value = "1";
      $("#latency").value = "1000";
      $("#context").value = "8192";
    }
    if (el.id === "account") modelFields(el.value);
    if (el.id === "modelId") {
      $("#explicit").hidden = Boolean(el.value);
      $("#exactId").required = !el.value;
    }
  }
  function command(name, id) {
    switch (name) {
      case "addConnection":
        return add();
      case "policy":
        return start();
      case "off":
        return off();
      case "useModel":
        return start(id);
      case "newModel":
        capture();
        return choose(policy.models.length);
      case "editModel":
        capture();
        return choose(Number(id));
      case "deleteModel":
        return reorder(Number(id), true);
      case "firstModel":
        return reorder(Number(id));
      case "policyBack":
        return form();
      case "removeConnection":
        return remove(id);
      case "add":
      case "check":
      case "remove":
      case "disable":
      case "enable":
        return change(name, { provider: id });
    }
  }
  return { refresh, save, field, command };
})();

/* Only receipt-bearing events in the selected prefix can establish model use. */
function isModelUse(value) {
  return (
    value?.schema === "librsi.model-use/v1" &&
    Array.isArray(value.attempts) &&
    value.attempts.every((a) => a && a.requested && typeof a.requested === "object")
  );
}
function modelIdentity(receipt, identity) {
  if (!identity) return "Not reported";
  const part = (value) =>
    value
      ? receipt.identity_format === "sha256"
        ? String(value).slice(0, 12) + "…"
        : value
      : "Unknown";
  return part(identity.provider) + " / " + part(identity.model);
}
function receiptView(receipt) {
  if (!isModelUse(receipt)) return "";
  const obscured = receipt.identity_format === "sha256";
  return `<section class="stack modelEvidence">
    <h3>Model receipt</h3>${dl([
      ["Role", cap(receipt.role)],
      ["Selection", cap(receipt.selection)],
      ["Eligible choices", receipt.eligibility?.eligible],
      ["Result", cap(receipt.status)],
      ["Publication", cap(receipt.publication)],
      ["Request digest", receipt.request_root],
      ["Receipt digest", receipt.receipt_root],
      ["Routing policy", receipt.policy],
    ])}
    ${obscured ? '<p class="notice info">Provider and model identifiers are SHA-256 digests. Match them with known identifiers in the host. The complete values are in the event record.</p>' : ""}
    ${receipt.attempts
      .map((a, i) => {
        const asked = a.requested,
          got = a.reported || {};
        const retained = a.token_source === "unknown" || a.cost_source === "unknown";
        return `<div class="receipt stack">
        <div class="between"><b>Attempt ${i + 1}${i ? " · Fallback" : ""}</b>${statusTag(a.status)}</div>
        ${dl([
          ["Requested provider / model", modelIdentity(receipt, asked)],
          ["Provider revision", asked.provider_revision],
          ["Model revision", asked.revision || "Unpinned"],
          ["Effort", asked.effort],
          ["Reported provider / model", modelIdentity(receipt, a.reported)],
          ["Reported revision", got.revision || "Unknown"],
          ["Reported effort", got.effort || "Unknown"],
          ["Reported tokens", a.tokens == null ? "Unknown" : fmt(a.tokens)],
          ["Output tokens", a.output_tokens == null ? "Unknown" : fmt(a.output_tokens)],
          ["Reported USD", money(a.cost_usd)],
          ["Ledger debit", fmt(a.charged_tokens) + " tokens · " + money(a.charged_usd)],
          ["Token source", cap(a.token_source)],
          ["Cost source", cap(a.cost_source)],
        ])}
        <small>${
          retained
            ? "A retained allowance can exceed the final bill. Reconcile with the owner."
            : a.cost_source === "estimated"
              ? "Ledger cost uses the configured upper rate."
              : "Usage comes from the provider. Verify the amount against the actual bill."
        }</small>
      </div>`;
      })
      .join("")}
  </section>`;
}
function modelUse(r) {
  const rows = r.events
    .filter((e) => isModelUse(e.evidence))
    .map((event) => ({ event, receipt: event.evidence }));
  // The optional goal reflection's terminal event repeats its routing record.
  // Keep distinct routing events even if two calls used identical settings.
  const terminal = r.outcome?.evidence?.model_receipt;
  if (isModelUse(terminal)) {
    if (!rows.length) rows.push({ event: r.events.at(-1), receipt: terminal });
    else if (terminal.publication === "withheld")
      rows.at(-1).receipt = { ...rows.at(-1).receipt, publication: "withheld" };
  }
  if (!rows.length) return null;
  const attempts = rows.flatMap((row) => row.receipt.attempts);
  const source = (field) =>
    !attempts.length || attempts.some((a) => !["measured", "estimated"].includes(a[field]))
      ? "unknown"
      : attempts.some((a) => a[field] === "estimated")
        ? "estimated"
        : "measured";
  return { rows, attempts, charges: source("cost_source"), tokens: source("token_source") };
}
function modelEffect(r, entry) {
  const { event, receipt } = entry;
  if (receipt.publication === "withheld") return "Output withheld. The charge may still apply.";
  if (receipt.status !== "answer") return "This receipt cannot establish a usable answer.";
  if (
    r.mode === "native" &&
    r.plan.key === "native-learning" &&
    receipt.identity_format === "sha256"
  ) {
    const step = r.events.find(
      (e) =>
        e.seq > event.seq &&
        e.evidence?.stage === receipt.role &&
        e.evidence.model_evidence &&
        e.evidence.request_root === receipt.request_root,
    );
    if (!step)
      return "A response was recorded. Host validation and measurements need their own evidence.";
    if (step.evidence.stage === "reflection")
      return r.events.some((e) => e.seq > step.seq && e.evidence?.uses_reflection)
        ? "Reflection informed a later proposal. The reviewer and measurements retain decision authority."
        : "Advisory reflection. No use in a subsequent proposal is visible at this step.";
    if (step.evidence.stage === "hypothesis-generation") {
      const roots = step.evidence.candidate_roots || [];
      const tested = new Set(
        r.events
          .filter(
            (e) =>
              e.seq > step.seq &&
              e.evidence?.stage === "training-scores" &&
              e.evidence.successful > 0 &&
              roots.includes(e.evidence.strategy_root),
          )
          .map((e) => e.evidence.strategy_root),
      );
      return (
        fmt(roots.length) +
        " validated candidate" +
        (roots.length === 1 ? "" : "s") +
        " · " +
        fmt(tested.size) +
        " with recorded training scores. Selection and approval are separate."
      );
    }
  }
  if (receipt.role === "reflection" && event.source === "Connections")
    return "Optional commentary after measurement. It cannot change the experimental result.";
  return "A provider response alone establishes neither evaluation nor approval.";
}
function modelPanel(r) {
  const use = modelUse(r);
  const unresolved = r.unconfirmed_model_use;
  const warning = unresolved
    ? '<p class="notice">No final receipt for the last request. Totals cover only previous work. Check the host before retrying.</p>'
    : "";
  if (!use) {
    const count = r.usage.model_calls;
    const scopes = r.events.filter(
      (e) => e.evidence?.stage === "hypothesis-generation" || e.evidence?.stage === "reflection",
    );
    if (
      r.events.some(
        (e) =>
          e.evidence?.intelligence ||
          e.evidence?.intelligence_incomplete ||
          (intelligenceView.known(e) && e.evidence.consultation),
      )
    )
      return `<section class="card stack"><h2>Model activity</h2>${warning}
      <p>Consultation receipts show reported usage and spending limits. A retained allowance can exceed the final bill. There is no separate model routing receipt in this history.</p></section>`;
    if (!unresolved && !scopes.length && !count) return "";
    return `<section class="card stack"><h2>${unresolved ? "Model use unconfirmed" : "Reasoning and inference"}</h2>${warning}
      ${count ? `<p>The host reported ${fmt(count)} model call${count === 1 ? "" : "s"} in its totals.</p>` : ""}
      <p>${teaching.lesson(r) ? "This example uses local rules. It has no model receipt in view." : "No provider receipt is visible. A reasoning backend may use rules or a model. Its role, actual provider and price cannot be inferred from a connection."}</p></section>`;
  }
  const { rows, attempts, charges, tokens } = use;
  const pending = charges === "unknown" || tokens === "unknown" || unresolved;
  const reportedCost = r.usage.cost_usd ?? r.usage.dollars;
  const aggregate = [
    ["Provider attempts", fmt(attempts.length)],
    [
      tokens === "unknown" ? "Tokens retained" : "Run tokens",
      r.usage.tokens == null ? "Unknown" : fmt(r.usage.tokens),
    ],
    [
      charges === "unknown"
        ? "Cost retained"
        : charges === "estimated"
          ? "Run cost · includes estimates"
          : "Recorded run cost",
      money(reportedCost),
    ],
  ];
  return `<section class="card stack modelEvidence"><div class="between">
      <h2>Model activity</h2>${pending ? tag("Check charges", "orange") : tag(fmt(rows.length) + " receipt" + (rows.length === 1 ? "" : "s"), "violet")}</div>
      ${warning}${dl(aggregate, "compact")}
      <small>The run totals already include the recorded attempts below. A role describes what the host requested. An answer can still fail its checks.</small>
      ${rows
        .map((entry) => {
          const { event, receipt } = entry;
          const text =
            receipt.publication !== "withheld" &&
            event.source === "Connections" &&
            r.outcome?.evidence?.model_proposal;
          return `<div class="stack line">
          <div class="between"><h3>${esc(cap(receipt.role))}</h3>${statusTag(receipt.status)}</div>
          ${event.captions?.receipt ? sub("Operator label", event.captions.receipt) : ""}
          <p>${esc(modelEffect(r, entry))}</p>
          ${text ? sub("Unverified suggestion", text) : ""}
          ${receipt.attempts
            .map(
              (a, i) => `<div class="receipt stack tight">
            <div class="between"><b>${i ? "Fallback " + i : "Attempt 1"}</b>${statusTag(a.status)}</div>
            <small>${receipt.identity_format === "sha256" ? "Identifier digests" : "Requested"} · ${esc(modelIdentity(receipt, a.requested))}</small>
            <small>${fmt(a.charged_tokens)} tokens (${esc(a.token_source)}) · ${money(a.charged_usd)} (${esc(a.cost_source)})</small>
          </div>`,
            )
            .join("")}
          ${btn("modelReceipt", "Inspect receipt · " + event.seq, "arrow", "link", event.seq)}
        </div>`;
        })
        .join("")}</section>`;
}
function allModelReceipts(r) {
  const use = modelUse(r);
  return use
    ? `<p>Each receipt describes work already counted above. An uncertain debit may be a retained allowance.</p>` +
        use.rows.map((entry) => receiptView(entry.receipt)).join("")
    : "";
}
