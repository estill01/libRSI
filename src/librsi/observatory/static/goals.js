/* The preview comes from GroundedIntake. No client-side approval rules. */
"use strict";

const goalsView = (() => {
  let catalog, settings, draft, approved;
  function registerInfo() {
    return `<details class="note"><summary>Connect your own application</summary>
      <p>At startup, point to your own trusted target registration or inspect an authorized project.</p>
      <pre>librsi observe --factory my_app.targets:register
librsi observe --project ./my-project
librsi observe --watch ./my-profile</pre>
      <p>A target supplies a measured baseline, alternatives, a scorer and separate evaluation cases. Directory inspection can identify leads. Only a supported, tested selector can run directly. A watched profile is read only.</p></details>`;
  }
  function projectSummary() {
    const inv = catalog.project;
    return !inv
      ? ""
      : `<details class="note" open><summary>Project inspection · ${inv.opportunities} possible measurement site${inv.opportunities === 1 ? "" : "s"}</summary>
      ${inv.notes.map((n) => `<p>${esc(n)}</p>`).join("")}
      ${inv.suggestions.length ? list(inv.suggestions.map((s) => (s.line ? "Line " + s.line + " · " : "") + s.reason + " Measure " + s.unit + ".")) : ""}</details>`;
  }
  async function open(example = false) {
    const version = generation;
    const [directory, connections] = await Promise.all([
      api("/api/goals"),
      info.features.connections ? api("/api/connections").catch(() => null) : null,
    ]);
    if (version !== generation) return;
    catalog = {
      ...directory,
      targets: directory.targets.filter((t) => t.mode === (example ? "demo" : "live")),
    };
    if (!catalog.targets.length) return workspace.connect();
    settings = connections;
    const chosen = catalog.targets.find((t) => t.mode === "live") || catalog.targets[0];
    form(chosen.id);
  }
  function form(id, prior = null) {
    approved = null;
    const target = catalog.targets.find((t) => t.id === id);
    const canOffer = settings?.policy.mode && settings.policy.mode !== "off" && target.reflect;
    show(
      target.mode === "demo" ? "Example investigation" : "New investigation",
      `<form id="goalForm" class="stack loose" autocomplete="off">
      <div class="stack tight">
      <label for="target">What should libRSI investigate?</label>
      <select id="target" name="target">${catalog.targets.map((t) => `<option value="${esc(t.id)}" ${t === target ? "selected" : ""}>${esc(t.title)} · ${t.mode === "live" ? "Application" : "Example"}</option>`).join("")}</select>
      <small>${esc(target.summary)}</small></div>
      ${target.id === "project" ? projectSummary() : ""}
      <div class="stack tight">
        <label for="objective">What would you like to improve?</label>
        <textarea id="objective" name="goal" rows="3" autofocus required maxlength="1000" placeholder="Describe a measurable outcome and what must stay the same.">${esc(prior?.goal ?? target.example)}</textarea>
        <div class="between"><small>Describe the goal without sensitive inputs.</small>${btn("suggest", "Use suggested goal", "", "link", target.id)}</div>
      </div>
      <div class="pair goalLimit"><div class="grow"><label for="limit">Maximum local ${target.id === "project" ? "panels" : "scores"}</label><small>Up to ${fmt(target.max_units)} approved by this target. Failed attempts count.</small></div>
        <input type="number" name="limit" id="limit" required min="1" step="1" max="${target.max_units}" value="${prior?.max_units ?? target.max_units}"></div>
      ${
        canOffer
          ? `<label class="pair top"><input id="reflect" type="checkbox" ${prior?.reflect ? "checked" : ""}><span>Ask a model for a follow-up suggestion
        <small>Optional after measurement. Discloses decision and check aggregates. Charges may apply.</small></span></label>`
          : `<div class="pair note">${ico("shield")}No model will be used. ${!target.reflect ? "Only local scoring is authorized." : info.features.connections ? go("connections", "Model settings", "", "link") : ""}</div>`
      }
      ${target.mode === "live" ? registerInfo() : ""}
      <div class="actions foot"><small class="grow">Preview runs locally. No scores, inference or deployment.</small>
      <button class="btn primary" type="submit">Preview plan ${ico("arrow")}</button></div>
      </form>`,
    );
  }
  async function preview(e) {
    const form = e.target;
    if (form.dataset.busy) return;
    form.dataset.busy = "true";
    const send = form.querySelector('[type="submit"]');
    send.disabled = true;
    const reflect = $("#reflect")?.checked || false;
    draft = {
      target: $("#target").value,
      goal: $("#objective").value.trim(),
      max_units: Number($("#limit").value),
      reflect,
    };
    if (reflect) draft.revision = settings.revision;
    try {
      const plan = await api("/api/goals/preview", draft);
      if (!dialog.open || !form.isConnected) return;
      if (!plan.ready) {
        $("#modalError").innerHTML = "<b>More information needed</b>" + list(plan.questions);
        $("#modalError").hidden = false;
        $("#objective").focus({ preventScroll: true });
        dialog.scrollTop = 0;
        return;
      }
      approved = { ...draft, root: plan.root };
      const caps = plan.limits;
      const amount = `${fmt(caps.evaluations)} ${plan.target === "project" ? "panels" : "scores"} · ${fmt(caps.compute_units)} compute units`;
      const modelName = (index) => {
        const m = settings.policy.models[index];
        return (
          m.provider +
          " / " +
          m.model +
          " · " +
          m.effort +
          (m.revision ? " · " + m.revision : " · No revision pin")
        );
      };
      const check = plan.model_check;
      const model = plan.reflect
        ? `<div class="notice stack tight"><b>Optional model use · charges possible</b>
        <span>Up to ${fmt(caps.model_calls)} calls, ${fmt(caps.tokens)} tokens and ${money(caps.cost_usd)} per investigation.</span>
        <span>${esc(cap(check.selection))} · ${esc(modelName(check.primary))}</span>
        <span>${check.fallback != null ? "Conditional fallback · " + esc(modelName(check.fallback)) : "No fallback"}</span>
        <span>${fmt(check.choices.length)} eligible for a representative request of ${fmt(check.token_ceiling)} tokens. The host rechecks the actual input.</span>
        ${check.choices.length > 1 ? `<details><summary>Approved scope for this task</summary>${list(check.choices.map(modelName))}</details>` : ""}
        <small>Only a suggestion can result. No new investigation will start.</small></div>`
        : "";
      show(
        "Review investigation",
        `<div class="row">${tag(plan.title, "violet", "target")}${tag(plan.mode === "demo" ? "Example" : "Registered target")}</div>
        <div class="stack tight"><h3>${esc(plan.goal)}</h3><p>${esc(plan.objective)}</p></div>
        <div class="stack tight"><h4>What stays protected</h4>${list(plan.constraints)}</div>
        ${dl([
          ["Measurements", plan.measurements.join(" · ")],
          ["Alternatives", plan.alternatives.join(" · ")],
          ["Cases", plan.workload],
          ["Ceiling", amount],
        ])}
        ${sub("How it will decide", plan.strategy)}
        <div class="stack tight"><h4>Authorized work</h4>${list(plan.permissions)}</div>
        ${model || '<p class="notice info">No inference or deployment. Current settings stay in place.</p>'}
        <div class="actions foot reviewFoot">${btn("editGoal", "Edit goal", "back")}${btn("startGoal", plan.reflect ? "Start with model access" : "Start investigation", "play", "primary")}</div>`,
      );
    } finally {
      delete form.dataset.busy;
      send.disabled = false;
    }
  }
  function edit() {
    form(draft.target, draft);
  }
  function start() {
    if (approved) return submit({ goal: approved });
  }
  function suggest(id) {
    $("#objective").value = catalog.targets.find((t) => t.id === id).example;
    $("#objective").focus();
  }
  return { open, preview, form, edit, start, suggest };
})();
