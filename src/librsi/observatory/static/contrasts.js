/* Use only the records available at the selected step of a matching demonstration.
 * A different source, charge schedule or plan must keep its original interpretation.
 */
"use strict";
const comparisonView = (() => {
  const names = {
    original: "Ordinary search · two probes",
    reinvest: "Extra search · three probes",
    expert: "Two supplied policies",
    leader: "Best past choice",
    pair: "Two best past choices",
    cover: "Best choice and its best complement",
    nearest: "Top pair in the nearest history",
    neighbors: "Complementary pair from three neighbors",
    neighbors3: "Three choices from three neighbors",
    unchanged: "Leave eviction unchanged",
  };
  const display = (v) => (Number.isFinite(v) ? fmt(v, 3) : "Unknown");
  const sign = (v) => (v > 0 ? "+" : "") + display(v);
  const prices = { nominal: "Recorded rates", stress: "Triple rates and slower clock" };
  const regimes = { ordinary: "Similar traffic", shifted: "Changed traffic" };
  const jobs = (r) =>
    r.events.filter(
      (e) =>
        e.source === "assess_reuse" &&
        e.evidence?.contrasts &&
        Object.hasOwn(regimes, e.evidence.regime),
    );
  const changeNote = "The observed histories are shared. Never add the traffic panels.";
  function bill(arm) {
    if (!arm) return "<small>Unchanged eviction has no incremental cost.</small>";
    return dl(
      [
        ["Evaluations", fmt(arm.calls) + " including " + fmt(arm.setup) + " setup"],
        ["Gross points per job", display(arm.gross)],
        ["Net · recorded rates", display(arm.net)],
        ["Charge · recorded rates", display(arm.cost)],
        ["Net · higher cost", display(arm.stress)],
        ...(arm.stress_cost != null ? [["Charge · higher cost", display(arm.stress_cost)]] : []),
        ["Recorded CPU time", display(arm.cpu_ns / 1e9) + " s"],
        ["Policy switches", fmt(arm.switches)],
        ["Lost in first window", fmt(arm.first_losses)],
        ["Restored on tie or loss", fmt(arm.restorations)],
      ],
      "compact",
    );
  }
  function speed(d) {
    const limit = d.zero_cost;
    if (!limit || !Number.isFinite(limit.upper?.cover)) return "";
    const gap = limit.upper.cover;
    const value = d.arms.cover.stress;
    return `<details class="sensitivity">
      <summary>Could lower costs alone change the decision?</summary>
      <p>Keep these choices fixed. Give learning every charge back, including trials and monitoring. Price the historical pair at the higher rate.</p>
      ${dl(
        [
          ["Learned gain before charges", display(d.arms.recursive.gross)],
          ["Historical pair after higher charges", display(value)],
          ["Maximum advantage per job", sign(gap)],
          ["Required advantage", "Above " + display(d.minimum_net_per_job)],
        ],
        "compact",
      )}
      <p>${
        limit.blockers.includes("cover")
          ? "Even free learning misses the target against the historical pair. Improving the choices would matter here."
          : "The price check leaves the question open."
      }</p>
      <small>Exploratory calculation on these observed means. It has no confidence interval and does not change the original decision.</small>
      </details>`;
  }
  function body(e, cost) {
    const d = e.evidence,
      primary = d.arms.recursive;
    const plan = cost === "stress" ? "stress" : "net";
    const threshold = d.minimum_net_per_job;
    const controls = Object.keys(names).filter((k) => d.contrasts[k]?.[cost]);
    const bounds = controls.flatMap((key) => {
      const c = d.contrasts[key][cost];
      return [c.upper, c.lower];
    });
    const hi = Math.max(...bounds, threshold + 1),
      lo = Math.min(...bounds, -1);
    const x = (value) => 6 + (288 * (value - lo)) / (hi - lo);
    const rows = controls
      .map((key) => {
        const c = d.contrasts[key][cost],
          alt = d.arms[key],
          diff = c.mean;
        const passes = c.lower > threshold;
        const verdict = passes ? "Cleared" : c.upper < 0 ? "Alternative won" : "Held";
        const role = passes ? "win" : c.upper < 0 ? "loss" : "uncertain";
        const altNet = key === "unchanged" ? 0 : alt[plan];
        return `<details class="forestRow ${role}">
        <summary><span><b>${esc(names[key])}</b><small>${fmt(alt?.calls ?? 0)} evaluations · ${display(altNet)} net</small></span>
        <svg viewBox="0 0 300 30" aria-hidden="true">
          <path class="range" d="M6 15H294"/>
          <path class="zero" d="M${x(0)} 1V29"/>
          <path class="floor" d="M${x(threshold)} 1V29"/>
          <path class="interval" d="M${x(c.lower)} 15H${x(c.upper)}"/>
          <circle cx="${x(diff)}" cy="15" r="5"/>
        </svg>
        <span class="forestScore"><b>${sign(diff)}</b> · ${verdict}<small>${display(c.lower)} to ${display(c.upper)}</small></span>${ico("right")}</summary>
        <div class="studySplit">
          <div class="stack"><h4>Learning vs this alternative</h4>
            ${dl(
              [
                ["Learned net", display(primary[plan])],
                ["Alternative net", display(altNet)],
                ["Advantage per job", sign(diff)],
                ["Adjusted bounds", display(c.lower) + " to " + display(c.upper)],
                ["Minimum to beat", display(threshold)],
                ...(Number.isFinite(d.zero_cost?.upper?.[key])
                  ? [
                      [
                        "Free learning minus higher-priced alternative",
                        sign(d.zero_cost.upper[key]),
                      ],
                    ]
                  : []),
                ["Matched histories", fmt(c.n)],
                ["Wins / ties / losses", [c.wins, c.ties, c.losses].join(" / ")],
              ],
              "compact",
            )}
          </div><div class="stack"><h4>${esc(names[key])}</h4>${bill(alt)}</div>
        </div>
        ${trace.open(e, "Source comparison")}
      </details>`;
      })
      .join("");
    return `<div class="between"><h3>${esc(regimes[d.regime])} · ${esc(prices[cost])}</h3>
      ${tag(display(primary[plan]) + " learned net per job", "violet")}</div>
      <small>Each dot shows learned net minus alternative net, in points per job. The line shows its adjusted interval. Positive values favor learning. Expand a row for the two scores and the alternative’s bill.</small>
      <div class="forestKey"><span>Range ${display(lo)} to ${display(hi)}</span><span>Solid mark at zero · dashed at ${display(threshold)}</span><span>Net gain · bounds</span></div>
      <div class="forest">${rows}</div>
      ${speed(d)}
      <details><summary>Learned policy costs and reversals</summary>${bill(primary)}</details>
      <small>${fmt(d.independent_streams)} independent histories · ${fmt(d.jobs)} jobs. The 95% intervals account for all 80 registered comparisons. Other analyses in the original study share that allowance.</small>`;
  }
  const options = (items, labels, current) =>
    items
      .map(
        (key) =>
          `<option value="${esc(key)}" ${current === key ? "selected" : ""}>${esc(labels[key])}</option>`,
      )
      .join("");
  function contrasts(r) {
    const all = jobs(r);
    if (!all.length) return "";
    const params = new URLSearchParams(location.hash.split("?")[1]);
    const selected = all.find((e) => e.evidence.regime === params.get("traffic")) || all[0];
    const cost = params.get("prices") === "stress" ? "stress" : "nominal";
    return trace.card(
      "Was learning worth the cost?",
      "chart",
      `<p>Learning must beat <b>every</b> alternative by more than ${display(selected.evidence.minimum_net_per_job)} points per job at the lower bound. Check both prices. A single failure blocks adoption.</p>
     <div class="studySplit">
       <label class="stack tight">Traffic<select id="traffic">${options(
         all.map((e) => e.evidence.regime),
         regimes,
         selected.evidence.regime,
       )}</select></label>
       <label class="stack tight">Costs<select id="prices">${options(Object.keys(prices), prices, cost)}</select></label>
     </div>
     <div id="contrasts" class="stack" aria-live="polite">${body(selected, cost)}</div>`,
    );
  }
  function changed(el, r) {
    if (!["prices", "traffic"].includes(el.id) || r?.plan.key !== "reuse" || !teaching.lesson(r))
      return;
    const cost = $("#prices").value;
    const current = jobs(r).find((e) => e.evidence.regime === $("#traffic").value);
    if (!current || !Object.hasOwn(prices, cost)) return;
    $("#contrasts").innerHTML = body(current, cost);
    const [base, search] = location.hash.split("?");
    const params = new URLSearchParams(search);
    params.set("prices", cost);
    params.set("traffic", current.evidence.regime);
    history.replaceState(null, "", base + "?" + params);
  }
  function reuse(r) {
    const history = r.events.find((e) => e.evidence?.setup_calls);
    const h = history?.evidence;
    const p = r.events.find((e) => e.evidence?.per_stream);
    const data = p?.evidence;
    const all = jobs(r);
    const readings = all.map((e) =>
      trace.line(regimes[e.evidence.regime], e.detail, trace.open(e, "Measurements")),
    );
    const outcome = r.outcome?.evidence;
    const audit = history
      ? trace.card(
          "Who paid for unsuccessful attempts?",
          "clock",
          `<p>${esc(history.detail)}</p>` +
            dl(
              [
                ["Historical proposals", fmt(h.proposal_attempts)],
                ["Setup evaluations", fmt(h.setup_calls)],
                ["Setup points", display(h.setup_points)],
                ["Declined histories", fmt(h.declined)],
                ["Their setup cost", display(h.declined_setup_points) + " points"],
              ],
              "compact",
            ) +
            `<small>Rejections stay in the totals. Direct rankings use the same saved history and pay for scoring it.</small>`,
          trace.open(history),
        )
      : "";
    const forecast = trace.card(
      "How to read the comparison",
      "guide",
      `<p>Each cache hit over least recently used eviction is worth one point. The learned rule selects two policies to try using previous searches. A tie or loss on the first serving window restores the original policy.</p>
       <p>Subtract setup, trials, monitoring, policy changes, restorations and CPU to get net points. The higher-cost scenario triples rates and uses the longer of elapsed and CPU time at each step.</p>
       <small>${changeNote} These observations come from the published synthetic study. The current run recomputes comparisons only.</small>` +
        (data ? raw("Study identifiers and prices", data) : ""),
    );
    const costs = readings.length
      ? trace.card("Changes and reversals", "layers", trace.rows(readings))
      : "";
    return {
      facts:
        (history
          ? trace.fact("Prior studies", h.streams, fmt(h.jobs) + " jobs per scenario") +
            trace.fact(
              "Used learned policy",
              h.adopted + " of " + h.streams,
              h.declined + " stayed on ordinary search",
            )
          : "") +
        trace.fact("Recomputed", all.length + " of 2", "Traffic scenarios") +
        trace.fact(
          "New evaluations",
          trace.state(r.usage?.evaluations),
          "Archived comparisons only",
        ),
      caution: outcome
        ? "The workload and prices are synthetic. The general benefit of recursion remains unresolved."
        : "",
      overview: contrasts(r) + `<div class="studySplit">${audit}${forecast}</div>` + costs,
      measure: contrasts(r) || forecast,
      cost: audit + costs + forecast,
    };
  }

  function recursion(r) {
    const histories = r.events.filter((e) => e.evidence?.memory);
    const study = r.events.filter((e) => e.evidence?.study && e.evidence?.opened);
    const revision = r.events.find((e) => e.evidence?.loaded_memory);
    const first = r.events.find((e) => e.evidence?.direct_control);
    const history = trace.card(
      "What the search learned",
      "layers",
      `<p>${esc(first?.detail || r.plan.objective)}</p>` +
        trace.rows(histories.map((e) => trace.item(e, e.title, e.detail))) +
        (revision
          ? `<p>${esc(revision.detail)}</p>${dl(
              [
                ["Historical gain", sign(revision.evidence.historical_gain)],
                ["Supporting tasks", revision.evidence.support],
                ["Frozen proposal", trace.short(revision.evidence.revision)],
              ],
              "compact",
            )}${trace.open(revision)}`
          : ""),
    );
    const controls = study.map((e) => {
      const d = e.evidence;
      const rows = Object.entries(d.opened).map(([stage, v]) => {
        const x = d[stage];
        return trace.line(
          cap(stage) + " · " + trace.count(v.checks, "check"),
          x
            ? "Gain " +
                sign(x.mean) +
                " · interval " +
                display(x.lower) +
                " to " +
                display(x.upper) +
                " · " +
                fmt(x.wins) +
                " wins in " +
                fmt(x.n) +
                " tasks"
            : "Comparison inputs fixed · " + trace.short(v.seal),
        );
      });
      const diff = d.development_differences;
      return trace.card(
        e.title,
        "target",
        `<p>${esc(e.detail)}</p>` +
          dl(
            [
              ["Expected uses", fmt(d.forecast_uses)],
              ["Predicted net", sign(d.forecast_net) + " units"],
              ["Actual checks", fmt(d.checks) + " of " + fmt(d.max_checks)],
              ["Illustrative charge", display(d.illustrative_cost) + " units"],
              ["Reason to stop", cap(d.stop)],
            ],
            "compact",
          ) +
          (diff
            ? `<h3>Development advantage per search</h3>
           ${dl(
             [
               ["Over grid search", sign(diff.grid)],
               ["Over a single check", sign(diff.first)],
               ["Over no change", sign(diff.unchanged)],
             ],
             "compact",
           )}`
            : "") +
          (rows.length ? trace.rows(rows) : "<small>No new comparison panel opened.</small>") +
          `<small>Proposal ${esc(trace.short(d.revision))} · Study ${esc(trace.short(d.study))}</small>`,
        trace.open(e, "Source"),
      );
    });
    const actual = trace.card(
      "Where the checks went",
      "clock",
      trace.rows(
        [...histories.filter((e) => e.evidence.searches), ...study].map((e) =>
          trace.line(e.title, null, tag(trace.count(e.evidence.checks, "check"))),
        ),
      ) +
        `<small>Count the original history once. Estimated future uses and net scores describe alternatives and cannot be added. No model service runs.</small>`,
    );
    const chain = controls.length ? controls.join("") : history;
    return {
      facts:
        trace.fact("Checks", trace.state(r.usage.evaluations), "Includes history") +
        trace.fact("Studies", study.length, "Different controls or conditions") +
        trace.fact(
          "Original panel",
          study.find((e) => e.evidence.confirmation)?.evidence.confirmation?.mean != null
            ? "Confirmed"
            : "No confirmation in view",
          "Against the starting selector",
        ) +
        trace.fact("Policy in use", r.outcome?.active || "Unconfirmed", "At completion"),
      caution: r.outcome
        ? "Winning against the incumbent alone cannot establish a benefit from recursion."
        : "",
      main: chain,
      side: (controls.length ? history : "") + actual,
      measure: `<div class="studySplit">${chain}</div>`,
      cost: actual,
    };
  }

  function cartons(r) {
    const plan = r.events.find((e) => e.evidence?.audit_orders);
    const start = r.events.find((e) => e.sample?.phase === "baseline");
    const rows = r.events.filter(
      (e) =>
        e.source === "Discovery · settled session" && e.evidence?.construction && e.evidence.usage,
    );
    const used = (e) => e.evidence.usage.compute_units;
    const routes = rows
      .map((e) => {
        const d = e.evidence;
        const construction = d.construction;
        const invoice = d.decision?.invoice?.by_stage;
        const tally = [
          ["Construction attempts", construction.attempts],
          ["Invalid", construction.invalid],
          ["Duplicates", construction.duplicates],
          ["Measured in preparation", construction.measured],
          construction.stages && ["Procedure", construction.stages.map(cap).join(" → ")],
          construction.undo_checked != null && [
            "Restoration checked",
            trace.state(construction.undo_checked),
          ],
          ["Evaluation charges", fmt(d.usage.evaluations)],
          ["Compute units", fmt(used(e))],
        ];
        return trace.card(
          e.sample.label,
          "layers",
          trace.bar(
            "Exact counts",
            e.sample.value,
            d.audit_count,
            d.decision?.audit_supported ? "win" : "hold",
          ) +
            `<p>${esc(e.detail)}</p>${dl(tally, "compact")}` +
            (invoice
              ? `<details><summary>What each stage cost</summary>${trace.rows(Object.entries(invoice).map(([stage, v]) => trace.line(cap(stage), trace.meters(v))))}
        <small>Stage charges are included in the total.</small></details>`
              : ""),
          trace.open(e),
        );
      })
      .join("");
    const compare = trace.card(
      "Work by method",
      "chart",
      `<p>Compare total compute units for each method. Lower is cheaper. Read the closing count separately.</p>` +
        trace.rows(
          rows.map((e) =>
            trace.item(
              e,
              e.sample.label,
              fmt(e.sample.value) + " of " + fmt(e.evidence.audit_count) + " exact",
              tag(fmt(used(e)) + " units", "violet"),
            ),
          ),
        ),
    );
    const data = plan?.evidence;
    const design = trace.card(
      "What the host supplied",
      "target",
      `<p>${esc(plan?.detail || r.plan.objective)}</p>` +
        (data
          ? dl(
              [
                ["Construction", data.construction_orders.join(" to ")],
                ["Trial", data.trial_orders.join(" to ")],
                ["Confirmation", data.confirmation_orders.join(" to ")],
                ["Verification", data.verification_orders.join(" to ")],
                ["Closing audit", data.audit_orders.join(" to ")],
              ],
              "compact",
            ) +
            `<small>Each range gives order sizes in items, including both endpoints. The input labels, operators, allowed edits, costs and success rule are fixed.</small>`
          : "") +
        (start ? trace.item(start, start.title, start.detail) : ""),
      trace.open(plan),
    );
    return {
      facts:
        trace.fact("Constructions", rows.length, "Completed comparisons") +
        trace.fact(
          "Audit supported",
          rows.filter((e) => e.evidence.decision?.audit_supported === true).length,
          "Independent closing check",
        ) +
        trace.fact("Compute units", trace.state(r.usage.compute_units), "Includes preparation") +
        trace.fact("Evaluations", trace.state(r.usage.evaluations), "Charged by the sessions"),
      main: routes || design,
      side: routes ? compare + design : "",
      cost: compare,
      measure: `<div class="studySplit">${routes || design}</div>`,
      caution: "This is a bounded construction task. The host prohibits deployment.",
    };
  }

  // Both applications use the same public records as a non-demo recipient.
  const pp = (v) => (Number.isFinite(v) ? (v > 0 ? "+" : "") + fmt(100 * v, 2) + " pp" : "Unknown");
  function recipient(e) {
    const d = e.evidence;
    const m = d.observed || d.study;
    const title =
      d.phase === "monitor"
        ? "B · Changed order mix"
        : d.phase === "trial"
          ? "B · Independent trial"
          : "A · Publisher check";
    return trace.card(
      title,
      "target",
      `<div class="between">
       <h3>Gain in share of optimal value</h3>${tag(pp(m.gain), m.gain > 0 ? "green" : "orange")}</div>
       <p>${esc(e.detail)}</p>` +
        dl(
          [
            ["Paired groups", fmt(m.groups)],
            ["Gain bounds", pp(d.lower) + " to " + pp(d.upper)],
            d.forecast_gain != null && ["Projected gain", pp(d.forecast_gain)],
            ["Breaches", m.breaches],
            ["Illustrative cost", money(m.cost)],
            d.status && ["Disposition", cap(d.status)],
            d.renewal_denied != null && ["Renewal denied", trace.state(d.renewal_denied)],
            d.reasons?.length && ["Reasons", d.reasons.map(cap).join(" · ")],
          ],
          "compact",
        ),
      trace.open(e, "Inspect result"),
    );
  }
  function network(r) {
    const data = r.events.filter((e) => e.evidence);
    const trials = data.filter(
      (e) => e.sample?.unit === "pp" && (e.evidence.observed || e.evidence.study?.groups),
    );
    const runs = data.filter((e) => e.source === "Sessions.replay · Discovery" && e.evidence.phase);
    const semantic = data.find((e) => e.evidence.changed_definition);
    const grant = data.find((e) => e.evidence.advice_permitted === true);
    const reports = data.filter((e) =>
      ["Client.replicate", "Client.get · assess", "Contribution.reconcile · Watch.poll"].includes(
        e.source,
      ),
    );
    const bill = data.filter((e) => e.source === "MeasurementProgress");
    const monitor = trials.find((e) => e.evidence.phase === "monitor");
    const admitted = trials.find((e) => e.evidence.phase === "trial");
    const status = monitor?.evidence.revoked
      ? "Withdrawn"
      : grant
        ? "Advice only"
        : "No grant in view";
    const criteria = trace.card(
      "What counts as an improvement?",
      "guide",
      `<p>Compare value per unit weight against choosing the most valuable item first. Measure the change in share of the optimal packed value, in percentage points. Higher is better.</p>
      <p>Local search uses a separate control, the original input order. A grant can change the next experiment. It cannot deploy a rule.</p>` +
        (semantic ? trace.item(semantic, semantic.title, semantic.detail) : "") +
        (grant ? trace.item(grant, grant.title, grant.detail) : ""),
    );
    const learning = runs.length
      ? trace.card(
          "What B tested first",
          "layers",
          trace.rows(
            runs.map((e) => {
              const d = e.evidence;
              return trace.item(
                e,
                cap(d.phase) +
                  " · " +
                  (d.method === "density"
                    ? "Value per weight"
                    : d.method === "value"
                      ? "Highest value"
                      : cap(d.method)),
                e.detail,
                tag(
                  d.exchange_advice ? "Used advice" : "Local order",
                  d.exchange_advice ? "violet" : "",
                ),
              );
            }),
          ),
        )
      : "";
    const disclosure = reports.length
      ? trace.card(
          "What went back to the publisher",
          "network",
          trace.rows(reports.map((e) => trace.item(e, e.title, e.detail))),
        )
      : "";
    const windows = bill.length
      ? trace.card(
          "Prepaid measurements",
          "clock",
          `<p>Each window prepays both methods once. These checkpoints are cumulative within that window. A returned callback can cover just one side of a pair.</p>` +
            trace.rows(
              bill.map((e) => {
                const m = e.evidence;
                return trace.item(
                  e,
                  cap(m.window) + " · " + cap(m.stage),
                  trace.count(m.returned, "return") +
                    " of " +
                    fmt(m.prepaid_evaluations) +
                    " · " +
                    fmt(m.failed) +
                    " failed · " +
                    fmt(m.suppressed) +
                    " suppressed · " +
                    fmt(m.outstanding) +
                    " outstanding",
                  tag(money(m.prepaid_scenario_usd) + " simulated"),
                );
              }),
            ),
        )
      : "";
    const panels = trials.map(recipient).join("");
    return {
      facts:
        trace.fact(
          "Independent trial",
          pp(admitted?.evidence.observed.gain),
          "Gain on B’s orders",
        ) +
        trace.fact("After the shift", pp(monitor?.evidence.observed.gain), "Same definition") +
        trace.fact("Permission", status, "Research only") +
        trace.fact(
          "Total evaluations",
          trace.state(r.usage.evaluations),
          money(r.usage.scenario_usd) + " simulated",
        ),
      caution:
        "Two local applications, a loopback registry and generated orders. These results cannot establish transfer between independent organizations.",
      overview:
        networkView.trace(r) +
        `<div class="traceSplit"><div class="stack loose">${panels}${learning}</div><div class="stack loose">${criteria}${disclosure}${r.outcome ? trace.decisionFacts(r) : ""}</div></div>`,
      measure: `<div class="traceSplit"><div class="stack loose">${panels || criteria}</div><div class="stack loose">${windows}${learning}</div></div>`,
      cost: windows + learning,
    };
  }
  return { reuse, recursion, cartons, network, changed };
})();
