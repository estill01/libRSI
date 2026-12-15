/* Inspect the frozen AdaptiveLoop receipt. No application or inference calls.
 * Arithmetic here reconstructs individual rows of two specified, finite panels.
 * The archived receipt is authoritative for every decision and aggregate.
 */
"use strict";

const workerStudy = (() => {
  const digest = "d1b2f8ff1a502e693a96acd78577ab3e74bd592bb80a760938c9f030e7d3f832";
  const panels = { ordinary: "Ordinary forecast", shifted: "Inverted forecast" };
  const pair = ({ base, boost }) => base + " quiet · " + (base + boost) + " busy";
  const family = ({ boost }) => (boost ? "Forecast" : "Constant");
  const seconds = (ns) => fmt(ns / 1e9, 3) + " s";
  const baseline = { base: 1, boost: 0 };
  let archive;
  function totals(arm) {
    const { external, active_simulation } = archive[arm];
    const direct = arm === "direct";
    return `<div class="workerTotal">
       <div class="between"><b>${direct ? "Direct rule" : "Model investigation"}</b>
       ${direct ? tag("Verified in simulation", "green", "check") : tag("Original retained", "orange")}</div>
       <p>${pair(active_simulation)} · ${direct ? "Covers two thirds of the sample" : "Neither proposal qualified"}</p>
       ${Object.entries(panels)
         .map(([mode, label]) => {
           const n = external[mode].loss;
           const saved = archive.unchanged[mode].loss - n;
           return `<div class="workerPlot"><span>${label}</span>
           <meter min="0" max="${archive.unchanged[mode].loss}" value="${n}" aria-label="${label} loss for ${arm}" aria-valuetext="${n} points lost. ${saved} saved vs original"></meter>
           <b>${n}</b></div>`;
         })
         .join("")}
    </div>`;
  }

  // These cases are from the prospective study protocol, in the recorded order.
  const stages = {
    training: ["Development", [2, 4, 6, 8]],
    historical: ["Same cases rechecked", [2, 4, 6, 8]],
    "forward-shadow": ["Forward shadow", [3, 5, 5, 7]],
    verification: ["Verification", [1, 6, 4, 9]],
  };
  function loss(served, demand) {
    return 2 * Math.max(demand - served, 0) + Math.max(served - demand, 0);
  }
  function rows(arm) {
    const { gate_criteria, proposals } = arm;
    return gate_criteria
      .map((c) => {
        const [label, demands] = stages[c.stage];
        const setting = proposals.find((p) => p.root === c.candidate_root).configuration;
        const losses = demands.map((d, i) => loss(setting.base + (i > 1 ? setting.boost : 0), d));
        const labelText = c.stage === "training" ? family(setting) + " · " + pair(setting) : label;
        const pass = c.decision === "passed";
        return `<details class="workerCheck">
        <summary>
          <span class="stack tight"><b>${labelText}</b>
            <small>Mean loss ${fmt(c.baseline)} → ${fmt(c.candidate)} · ${c.wins} of ${c.units} wins</small>
          </span>
          ${tag("Lower bound " + fmt(c.effect_lower, 3) + " · " + (pass ? "Passed" : "Held"), pass ? "green" : "orange")}
        </summary>
        ${dl(
          [
            ["Forecast", "Quiet, quiet, busy, busy"],
            ["Demand", demands.join(", ")],
            ["Original losses", demands.map((d) => loss(1, d)).join(", ")],
            ["Candidate losses", losses.join(", ")],
            ["Gain", fmt(c.baseline - c.candidate, 3) + " points per batch"],
            ["Gain bounds", fmt(c.effect_lower, 3) + " to " + fmt(c.effect_upper, 3)],
            ["Minimum", fmt(c.threshold) + " at the lower bound"],
            ["Win / tie / loss", [c.wins, c.ties, c.losses].join(" / ")],
          ],
          "compact",
        )}
        <small>Individual losses reconstructed from the published panel and setting. These checks precede the capacity tests.</small>
        ${raw("Recorded criterion", c)}
      </details>`;
      })
      .join("");
  }

  function choices() {
    const { direct, model } = archive;
    const record = (label, arm) => [label, arm.active_simulation, arm.external];
    const diagnostic = (source, arm) =>
      arm.proposals.map((p) => [
        source + " · " + family(p.configuration).toLowerCase(),
        p.configuration,
        p.external,
      ]);
    return [
      record("Verified direct rule", direct),
      record("Model arm · retained original", model),
      ["Original control", baseline, archive.unchanged],
      ...diagnostic("Model", model),
      ...diagnostic("Direct", direct),
    ];
  }
  function batches(setting, inverted) {
    const items = [];
    for (const busy of [false, true]) {
      const signal = busy !== inverted;
      const ask = setting.base + (signal ? setting.boost : 0);
      for (let i = 1; i <= 5; i++) {
        const demand = i + (busy ? 4 : 0);
        for (const available of [3, 6, 10]) {
          const assigned = Math.min(available, ask);
          items.push([
            busy ? "Busy" : "Quiet",
            signal ? "Busy" : "Quiet",
            demand,
            available,
            ask,
            assigned,
            Math.max(0, demand - assigned),
            Math.max(0, assigned - demand),
            loss(assigned, demand),
          ]);
        }
      }
    }
    return items;
  }
  function breakdown(index, mode) {
    const [label, setting, external] = choices()[index];
    const summary = external[mode];
    const lines = batches(setting, mode === "shifted");
    const priced = lines.reduce((n, line) => n + line[8], 0);
    if (priced !== summary.loss) throw new ApiError("Reconstructed loss does not match the receipt.");
    const columns = [
      "Load",
      "Forecast",
      "Jobs",
      "Capacity",
      "Asked",
      "Assigned",
      "Missed",
      "Idle",
      "Loss",
    ];
    const saved = archive.unchanged[mode].loss - summary.loss;
    return `<div class="between"><h3>${label} · ${pair(setting)}</h3>
       ${tag(index > 2 ? (index === 6 ? "Also selected" : "Proposal only") : index === 2 ? "Original control" : "Active in simulation", index > 2 ? "orange" : "violet")}</div>
       <p>${summary.missed} missed × 2 + ${summary.idle} idle = <b>${summary.loss} points lost</b> · ${saved} saved vs original. The host capped ${summary.raw_overflows} requests. ${summary.guard_violations} assignments exceeded capacity.</p>
       <details class="workerTable"><summary>Inspect all ${summary.batches} reconstructed batches</summary>
         <small>Example inputs come from the fixed design. Their total matches the archived measurement.</small>
         <div tabindex="0" role="region" aria-label="Batch calculations, scroll for more columns"><table role="table">
           <caption>${panels[mode]} · ${label}</caption>
           <thead role="rowgroup"><tr role="row">${columns.map((x) => `<th role="columnheader" scope="col">${x}</th>`).join("")}</tr></thead>
           <tbody role="rowgroup">${lines.map((row) => `<tr role="row">${row.map((x, i) => `<td role="cell"><span aria-hidden="true">${columns[i]}</span>${x}</td>`).join("")}</tr>`).join("")}</tbody>
         </table></div></details>
       ${raw("Recorded capacity totals", summary)}`;
  }
  function changed(el) {
    if (!["workerPanel", "workerPolicy"].includes(el.id) || !archive) return;
    const mode = $("#workerPanel").value;
    const i = Number($("#workerPolicy").value);
    if (!Object.hasOwn(panels, mode) || !Number.isInteger(i) || !choices()[i]) return;
    $("#workerBatches").innerHTML = breakdown(i, mode);
    history.replaceState(null, "", "#workers?policy=" + i + "&panel=" + mode);
  }
  function diagnostic(params) {
    const n = Number(params.get("policy"));
    const index = Number.isInteger(n) && choices()[n] ? n : 0;
    const mode = Object.hasOwn(panels, params.get("panel")) ? params.get("panel") : "ordinary";
    return `<section class="card stack">
      <h2>What if the forecast is wrong?</h2>
      <p>Each simulation faced the same 30 batches again with every signal reversed. The host limited reservations to the workers available. Comparing a proposal here has no effect on selection.</p>
      <div class="studySplit">
        <label class="stack tight">Setting<select id="workerPolicy">
        ${choices()
          .map(
            ([label], i) =>
              `<option value="${i}" ${i === index ? "selected" : ""}>${label}${i > 2 ? " · diagnostic" : ""}</option>`,
          )
          .join("")}
        </select></label>
        <label class="stack tight">Forecast<select id="workerPanel">
         ${Object.entries(panels)
           .map(
             ([key, label]) =>
               `<option value="${key}" ${key === mode ? "selected" : ""}>${label}</option>`,
           )
           .join("")}
        </select></label></div>
      <div class="stack" aria-live="polite" id="workerBatches">${breakdown(index, mode)}</div>
      <small>These are two finite synthetic tests with repeated demand levels. They cannot measure live savings or establish that a model will help elsewhere.</small>
    </section>`;
  }

  function costs() {
    const { model, direct, worker, plan } = archive;
    const { usage, attempts } = model.receipts[0];
    const [call] = attempts;
    const clock = (label, arm) =>
      `<div class="stack tight"><h3>${label}</h3>${dl(
        [
          ["Development", fmt(arm.development) + " calls"],
          ["Follow-up", fmt(arm.adapter_calls) + " calls"],
          ["Review", fmt(arm.review_calls)],
          ["Host elapsed", seconds(arm.host_elapsed_ns)],
          ["Host CPU", seconds(arm.host_cpu_ns)],
          [
            "Reopening",
            arm.replay_new_sends + " sends · " + arm.replay_new_evaluations + " evaluations",
          ],
        ],
        "compact",
      )}</div>`;
    return `<section class="card stack">
     <h2>What the comparison cost</h2>
     <div class="studySplit">${clock("Model investigation", model)}${clock("Direct investigation", direct)}</div>
     <p>Host times include the checks of each proposal and active setting. They exclude development and preflight. These clocks overlap.</p>
     <h3>${esc(archive.model_id)} · ${usage.model_calls} local generation</h3>
     <div class="studySplit">${dl(
       [
         ["Tokens used", fmt(usage.tokens) + " of " + fmt(plan.ceiling) + " reserved"],
         ["Input / output", fmt(usage.tokens - call.output_tokens) + " / " + fmt(call.output_tokens)],
         ["Output limit", fmt(plan.output) + " tokens"],
         ["Routing", fmt(usage.compute_units) + " compute units"],
       ],
       "compact",
     )}
     ${dl(
       [
         ["Transport", seconds(worker.transport_elapsed_ns) + " of " + plan.timeout_seconds + " s"],
         ["Inference", seconds(worker.inference_elapsed_ns) + " inside transport"],
         ["Worker CPU", seconds(worker.worker_cpu_ns)],
         ["Peak memory", fmt(worker.peak_rss_kib / 2 ** 20) + " GiB · worker"],
       ],
       "compact",
     )}</div>
     <small>The configured provider estimate was ${money(usage.cost_usd)}. Hardware, electricity and opportunity costs are unpriced.</small>
     ${raw("Model receipt and attempt", model.receipts[0])}
    </section>`;
  }

  async function page(version, params) {
    const data = await study.load("workers", digest);
    if (generation !== version) return;
    archive = data;
    const { model, direct } = data;
    const title = "How many workers should we reserve?";
    doc.innerHTML =
      heading(
        title,
        "AdaptiveLoop · Synthetic workload · One recorded local model call",
        go("demos", "Demonstrations", "back"),
        tag("Archived study", "violet", "clock"),
      ) +
      `<div class="stack loose archiveStudy workerStudy">
     <section class="card stack studyLead">
        <div class="between"><h2>${ico("cpu", "accent")}The direct rule won both tests</h2>${tag("No new inference", "", "eye")}</div>
        <p>A reservation sets the worker count before the batch arrives. One worker handles one job. A missed job costs two points and an idle worker costs one. <b>Less loss is better.</b> The original setting lost 240 points per 30 batches.</p>
        <div class="studySplit">${totals("model")}${totals("direct")}</div>
        <small>These totals use the settings left active after the decision. No live application changed.</small>
     </section>
     <section class="card stack"><h2>What each proposer knew</h2>
       <div class="lessonParts">${sub("Shared measurements", "With one worker, batches of 2, 4, 6 and 8 jobs lost 2, 6, 10 and 14 points. Both proposers received the same feedback.")}
       ${sub("Model choices", "The host required one constant setting and one that adds workers on a busy forecast. Qwen3 chose three counts within those limits. The grammar allowed 648 pairs.")}
       ${sub("Direct comparison", "Take the smallest count that covers two thirds of observed batches. Do it once across all batches, then separately for quiet and busy forecasts.")}</div>
     </section>
     <section class="card stack"><h2>Why four wins could still fall short</h2>
       <p>The minimum gain was <b>${model.gate_criteria[0].threshold} points</b> per batch at the lower bound. Wins compare matched cases. The decision widened the two means separately by one standard error each. These bounds carry no 95% confidence claim.</p>
       <div class="studySplit">
         <div class="stack"><h3>Model proposals</h3>
         <div>${rows(model)}</div>
         <p>Both reduced average loss. Neither advanced to shadow testing or review. The original one-worker setting stayed active.</p>
         <details><summary>Recalculate the constant proposal</summary>
          <p>Each case saved exactly two points. Both means have a standard error of 2.582. The conservative difference was (8 − 2.582) − (6 + 2.582) = −3.164.</p>
         </details>
         </div>
         <div class="stack"><h3>Direct proposals</h3>
         <div>${rows(direct)}</div>
         <p>The forecast rule cleared the threshold by the larger margin. After shadow testing, a separate programmed review checked the result and the 12-worker limit. The rule passed on four reserved verification cases.</p>
         </div>
       </div>
     </section>
     ${diagnostic(params)}
     ${costs()}
     <section class="card stack"><h2>Check the evidence</h2>
       <p>The bundled receipt matched its SHA-256 digest. Recompute all seven decision bounds, the 420 capacity checks and the recorded charges in a source checkout with Python 3.12.</p>
       <pre tabindex="0">python -ISB docs/implementation/operations/generation/typed_verify.py --self-test</pre>
       <small>The receipt preserves aggregate measurements and references. It omits model text and private journals. Model weights and timing require separate verification.</small>
       ${offline ? "" : '<div class="actions"><a class="btn" href="/assets/workers.json" download>Download study JSON</a></div>'}
       ${raw("Publication digest and original receipt", { receipt_sha256: digest, receipt: data })}
     </section></div>`;
    document.title = title + " · libRSI Observatory";
  }
  return { page, changed };
})();
