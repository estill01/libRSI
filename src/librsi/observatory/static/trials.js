/* An operation number is scoped to one private register. A lead grants no authority. */
"use strict";
const trialView = (() => {
  const { num, signed, card, rows, line, fact, count, state, item, meters, open, short } = trace;
  const source = "librsi.tuning.TrialDecision";
  const unit = (v) => (v === "elapsed_ns" ? "ns" : v === "work" ? "work units" : "host units");
  const metric = (d) =>
    unit(d.primary) +
    " · " +
    (d.direction === "minimize"
      ? "lower is better"
      : d.direction === "maximize"
        ? "higher is better"
        : "direction unknown");
  const control = (v) => (v === 0 ? "Baseline" : "Control " + num(v));
  const reason = (v) =>
    ({
      net: "Net return too low",
      "additional-cost": "Added charges exceeded the margin",
      "case-loss": "Excess loss on a case",
      constraint: "Protected limit",
      "invalid-control": "Unusable control",
      "request-mix": "Request mix check failed",
      "insufficient-effect": "Insufficient gain",
    })[v] || cap(v);
  const band = (lower, upper) => "[" + signed(lower) + ", " + signed(upper) + "]";
  const tagDecision = (v, yes = "Passed", no = "Held") =>
    v === true ? tag(yes, "green", "check") : v === false ? tag(no, "amber") : tag("Unknown");
  const isRows = (rows) =>
    Array.isArray(rows) && rows.every((row) => row && typeof row === "object" && !Array.isArray(row));
  // Never combine a partial set of pages with the preview or consult a later step.
  function complete(preview, total, pages) {
    if (!isRows(preview)) return { entries: [], partial: true };
    if (total === undefined || preview.length === total) return { entries: preview, partial: false };
    const list = [];
    for (const page of pages) {
      if (
        page.offset !== list.length ||
        page.total !== total ||
        !isRows(page.rows) ||
        page.rows.length > total - list.length
      )
        break;
      for (const row of page.rows) list.push(row);
    }
    if (list.length === total) return { entries: list, partial: false };
    return { entries: preview, partial: true };
  }
  const partial = (n, total) =>
    `<p class="notice">Showing ${num(n)} of ${num(total)} rows. A complete page sequence is unavailable at this step.</p>`;
  const label = (v) => "Operation " + num(v);
  function operation(row, d) {
    const { ordinal, decision, share, signal, signal_total: total, ranking_net: net } = row;
    const current = ordinal === d.selected;
    const traffic = [
      Number.isFinite(row.calls) ? count(row.calls, "outer call") : "",
      Number.isFinite(share)
        ? fmt(100 * share) +
          "% of " +
          (signal === "time" ? "elapsed time" : signal) +
          " (" +
          num(total) +
          " total)"
        : "",
      row.reference_calls != null ? num(row.reference_calls) + " reference calls" : "",
    ].filter(Boolean);
    const note =
      row.decision === "not-permitted"
        ? "No grant"
        : row.decision === "outside-target"
          ? "Outside target"
          : cap(decision);
    const forecast = Number.isFinite(net) ? `<b>${signed(net)}</b><small>ranking net</small>` : "";
    return `<div class="trialEntry${current ? " selected" : ""}">
      ${line(label(ordinal), traffic.join(" · "), `<div class="row">${forecast ? `<span class="trialNet">${forecast}</span>` : ""}${tag(note, current ? "green" : decision === "alternative" ? "" : "amber")}</div>`)}
      ${Number.isFinite(row.expected_net) ? `<p>Current ${signed(row.expected_net)} at ${count(row.future_uses, "use")}${Number.isFinite(row.reference_net) ? " · Reference " + signed(row.reference_net) + " at " + count(row.reference_future_uses, "use") : ""}</p>` : ""}
      <details><summary>Demand, permissions &amp; estimate</summary>
      ${dl(
        [
          ["Measurement allowed", state(row.permitted)],
          ["Activity rank", row.activity_rank],
          ["Outer calls", row.calls],
          ["Work", row.work],
          ["Elapsed (ns)", row.elapsed_ns],
          ["Failures", row.failed],
          ["p95 floor (ns)", row.p95_floor_ns],
          ["Dropped", row.dropped],
          ["Reference exclusion", row.reference_reason && cap(row.reference_reason)],
          ["Objective", row.primary && metric(row)],
          ["Search", cap(row.search)],
          ["Protected constraints", row.constraints],
          ["Development cases", row.splits?.development],
          ["Qualification cases", row.splits?.qualification],
          ["Fresh cases", row.splits?.verification],
          ["Call ceiling", row.maximum_calls],
          ["Remaining gain per use", row.remaining_gain_per_use],
          ["Marginal gain per use", row.marginal_gain_per_use],
          ["Prior returns", row.prior_returns],
          ["Historical cost", row.historical_cost],
          ["Next cost", row.next_cost],
          ["Depth", row.depth],
        ],
        "compact",
      )}
      ${row.capture ? raw("Capture counts", row.capture) : ""}${row.pricing ? raw("Price inputs", row.pricing) : ""}
      </details></div>`;
  }
  function comparison(x, m, title, projection, mode = "") {
    const reasons = Array.isArray(x.reasons) ? x.reasons.map(reason) : [];
    const gains = signed(x.mean) + " " + band(x.lower, x.upper);
    const cost = projection;
    const metricText = metric(m);
    const score = num(x.baseline) + " → " + num(x.candidate);
    const price = cost
      ? `<div class="trialProjection">
       ${fact("Projected net", signed(cost.net), band(cost.lower, cost.upper))}
       ${fact("Assumed volume", count(cost.uses, "use"), cost.first_passing_use != null ? "First clears at " + num(cost.first_passing_use) : "No passing volume reported")}
       ${tagDecision(cost.clears_net, "Net clears", "Net held")}</div>`
      : "";
    return `<section class="stack tight trialPair">
       ${line(title, metricText, tagDecision(x.accepted, "Metric passed", "Metric held"))}
       <div class="traceSplitMetrics">${fact("Control → challenger", score, count(x.n, "group"))}${fact("Gain and interval", signed(x.mean), band(x.lower, x.upper))}</div>
       ${price}
       ${reasons.length ? `<p class="notice">${esc(reasons.join(" · "))}</p>` : ""}
       <details><summary>Comparison details</summary>${dl(
         [
           ["Direction-adjusted gain", gains],
           ["Gain threshold", x.threshold],
           ["Alpha", x.alpha],
           ["Worst gain", x.worst_gain],
           ["Wins · ties · losses", [x.wins, x.ties, x.losses].map(num).join(" · ")],
           ["Challenger violations", x.violations],
           ["Control violations", x.control_violations],
           ["Projection", mode],
         ],
         "compact",
       )}</details>
      </section>`;
  }
  const projectionOf = (row) => ({ ...row, lower: row.net_lower, upper: row.net_upper });
  const panel = (row) => "Panel " + num(row.panel) + " · " + control(row.control);
  function rationale(d) {
    if (d.selected == null)
      return "This screen selected no main trial. Check the reason for each exclusion.";
    if (d.mode === "explicit")
      return "The host named " + label(d.target) + ". Other operations are outside this request.";
    if (d.paired_windows)
      return "Rank eligible operations by the lower of their current and reference net estimates. A larger share of traffic alone cannot win.";
    if (d.cost_source === "pilot-screen")
      return "An earlier host pilot informed the ranking. Its observations cannot qualify the finalist.";
    return (
      "Rank eligible operations by estimated net value in " +
      unit(d.unit) +
      ". A tie favors lower next cost, then activity rank."
    );
  }
  function read(r) {
    const start = r.events.find(
      (e) => e.source === source && e.evidence?.decision?.schema === "librsi.opportunity-summary/v1",
    );
    if (!start) return null;
    const final = r.outcome?.source === source ? r.outcome.evidence : null;
    const d = final?.decision || start.evidence.decision;
    if (
      d.workflow !== "opportunity" ||
      d.schema !== "librsi.opportunity-summary/v1" ||
      d.decision_root !== start.evidence.decision.decision_root
    )
      return null;
    const pages = r.events
      .filter(
        (e) => e.source === source && e.evidence?.opportunity_page?.decision_root === d.decision_root,
      )
      .map((e) => e.evidence.opportunity_page);
    const resolve = (field, preview, total) =>
      complete(
        preview,
        total,
        pages.filter((p) => p.field === field),
      );
    const ops = start.evidence.page_counts?.candidates;
    const { entries: choices, partial: cut } = resolve(
      "candidates",
      start.evidence.decision.candidates,
      ops,
    );
    const chosen = choices.find((row) => row.ordinal === d.selected);
    const stages = r.events.filter((e) => e.source === source && e.evidence?.progress);
    const progress = stages.at(-1)?.evidence.progress;
    const known = progress?.native_usage_known === true;
    const result = d.result;
    const impact = result?.impact;
    const qualify = result?.qualification;
    const total = final?.page_counts?.comparisons;
    const { entries: checks, partial: incomplete } = resolve(
      "comparisons",
      impact?.comparisons || [],
      total,
    );
    const lowest = incomplete
      ? null
      : checks
          .filter((x) => Number.isFinite(x.net_lower))
          .reduce((a, b) => (a && a.net_lower <= b.net_lower ? a : b), null);
    const calls = d.application_calls ?? progress?.application_calls;
    const led = d.mode === "explicit" ? "Explicit target" : "Autonomous";
    const pilot = d.pilot_usage;
    const currency = unit(d.unit);
    const authority = chosen ? "Local trial only" : "No trial selected";
    const demand = card(
      "How the target was chosen",
      "target",
      `<p>${esc(rationale(d))}</p>${cut ? partial(choices.length, ops) : ""}
       <div class="stack">${
         trace.table(
           "operation",
           choices,
           (row) => operation(row, d),
           (items) => items.join(""),
           chosen,
         ) || "<p>No operations were registered.</p>"
       }</div>
       <small>Estimates use ${currency}. Operation numbers refer to the host’s private register for this decision.</small>`,
      open(start, "Inspect ranking"),
    );
    const controls = card(
      "Conditions and authority",
      "shield",
      dl(
        [
          ["Choice", led],
          ["Scope", authority],
          ["Deployment", state(d.deployment_authorized)],
          ["Revision guard", state(d.revision_guard)],
          ["Minimum calls", d.minimum_calls],
          ["Call ceiling", d.maximum_calls],
          ["Paired windows", state(d.paired_windows)],
          ["Comparison budget", num(d.available) + " " + currency],
          ["Minimum net", d.minimum_net],
          ["Forecast periods", d.periods],
          ["Initial gain fraction", d.initial_fraction],
          ["Depth discount", d.depth_discount],
          ["Time coverage", d.time_coverage],
          ["Reference coverage", d.reference_time_coverage],
        ],
        "compact",
      ),
    );
    const path = stages.length
      ? card("What ran", "activity", rows(stages.map((e) => item(e, e.title, e.detail))))
      : "";
    const detail = qualify
      ? card("Qualification", "baseline", comparison(qualify, result, "Against the baseline"))
      : "";
    const comparisons = impact
      ? card(
          "Fresh comparisons",
          "chart",
          `<p>${checks.length && !incomplete ? count(checks.length, "comparison") + " · " : ""}Positive gain favors the challenger. Projected net uses the host’s prices and assumed volume. The lower bound must exceed ${num(impact.minimum_net)}.</p>${incomplete ? partial(checks.length, total) : ""}${trace.table("comparison", checks, (row) => comparison(row, result, panel(row), projectionOf(row), "Host rates"), rows, lowest)}`,
          tagDecision(impact.accepted, "Passed all gates", "Held"),
        )
      : "";
    const verdict = lowest
      ? card(
          "The tightest economic comparison",
          "trend",
          line(
            panel(lowest),
            "Lowest projected lower bound · " + count(lowest.n, "group"),
            tagDecision(lowest.clears_net, "Net clears", "Net held"),
          ) +
            `<p>The challenger moved the result from ${num(lowest.baseline)} to ${num(lowest.candidate)} ${unit(result.primary)}. The projected net at ${count(lowest.uses, "use")} is <b>${signed(lowest.net)}</b> ${band(lowest.net_lower, lowest.net_upper)} at host rates. ${lowest.first_passing_use != null ? "The lower bound first clears the net requirement at " + count(lowest.first_passing_use, "use") + "." : "No passing volume was reported."}</p>
      ${impact?.accepted === false ? `<p class="notice">${esc([...new Set(checks.flatMap((x) => (Array.isArray(x.reasons) ? x.reasons.map(reason) : [])))].join(" · ") || "The fresh comparison was held.")}</p>` : ""}<small>Check all panels and protected limits in Measurements.</small>`,
        )
      : "";
    const costs = card(
      "Measurement account",
      "coin",
      `<p>${known ? "The native ledger may include prior work. Callbacks count only this dispatch." : d.selected == null ? "The screen ended without a main trial. Earlier observations have a separate account." : "Only the host can confirm a missing invoice. A checkpoint counts callbacks started by that point."}</p>` +
        dl(
          [
            ["Application callbacks", calls == null ? "Unreported" : num(calls)],
            ["Current stage", progress && cap(progress.phase)],
            [
              "Ledger",
              known
                ? state(progress.usage_scope)
                : d.selected == null
                  ? "No main trial"
                  : "Unconfirmed",
            ],
            ["Historical cost", chosen?.historical_cost],
            ["Estimated next cost", chosen && num(chosen.next_cost) + " " + currency],
            ["Native usage", known ? meters(result?.usage || r.usage) : null],
            ["Setup cost", impact?.setup_cost],
            ["Price per compute unit", impact?.compute_unit_cost],
            ["Price per second", impact?.cost_per_second],
            ["Value per unit", impact?.value_per_unit],
            ["Cost per future use", impact?.per_use_cost],
            ["Total cost at host rates", impact?.total_cost],
          ],
          "compact",
        ) +
        (pilot
          ? sub(
              "Earlier pilot outside the supervised trial",
              meters(pilot) +
                " · Quote " +
                num(d.pilot_quote) +
                " " +
                currency +
                ". Check the host’s invoice for any carried charges.",
            )
          : "") +
        (impact
          ? "<small>Net equals uses times (value of the gain less serving cost), less total investigation cost. Prices are set by the host. A forecast is conditional.</small>"
          : ""),
    );
    const evidence = card(
      "Evidence references",
      "layers",
      dl(
        [
          ["Decision", d.decision_root],
          ["Native result", result?.result_root],
          ["Summary", d.root],
        ],
        "compact",
      ),
    );
    const missing = card(
      "Measurement status",
      "chart",
      `<p>${d.selected == null ? "No main comparison was selected." : result ? "No qualification or fresh comparison was reported." : "No qualification result is available at this step."}</p>` +
        rows(
          r.events
            .filter((e) => e.source === source && e.sample)
            .map((e) => item(e, e.title, num(e.sample.value) + " " + unit(e.sample.metric))),
        ),
    );
    return {
      facts:
        fact("Selection", chosen ? label(chosen.ordinal) : "None", led) +
        fact("Ranking estimate", chosen ? signed(chosen.ranking_net) : "No selection", currency) +
        fact(
          known ? "Dispatch calls" : "Calls at checkpoint",
          calls == null ? "Unreported" : num(calls),
          known ? "Native bill recorded" : d.selected == null ? "No main trial" : "Usage unconfirmed",
        ) +
        (lowest
          ? fact(
              "Lowest projected net bound",
              signed(lowest.net_lower),
              control(lowest.control) + " · " + count(lowest.uses, "use"),
            )
          : fact(
              "Fresh evidence",
              impact ? state(impact.accepted) : "Unavailable",
              "Realized benefit unknown",
            )),
      caution:
        !known && d.selected != null
          ? "Usage is unconfirmed. Check the host ledger before any retry."
          : "No deployment. Any projected return still requires confirmation in use.",
      main: verdict + demand + path,
      side: controls,
      showFacts: false,
      measure: `<div class="traceSplit"><div class="stack loose">${detail || missing}${comparisons}</div><div class="stack loose">${costs}${evidence}</div></div>`,
      cost: costs + evidence,
    };
  }
  return { read, complete, partial, comparison, projectionOf, control, panel, unit, tagDecision };
})();
