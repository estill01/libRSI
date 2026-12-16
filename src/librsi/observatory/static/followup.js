/* A host can attach a later, governed comparison to an immutable recommendation. */
"use strict";
const followupView = (() => {
  const { card, rows, line, fact, open, meters, count, num, signed, state } = trace;
  const { partial, complete, unit, comparison, control, panel, tagDecision } = trialView;
  const source = "librsi.tuning.FollowUp";
  const why = new Map([
    [
      "supported",
      "All recorded controls cleared the later gates and the host supplied a final account.",
    ],
    [
      "hold",
      "At least one check kept the recommendation on hold. Inspect each control and the cost of the investigation.",
    ],
    ["unpriced", "A native result exists. The host has yet to settle the broader costs."],
    ["pending", "The host captured a pending comparison. A call could still be in flight."],
    [
      "denied",
      "The host denied use at capture. Older favorable evidence cannot authorize a new use.",
    ],
    [
      "cancelled",
      "The host recorded cancellation. The remaining authority must be checked separately.",
    ],
    ["stale", "The original conditions changed. This result is historical only."],
    ["budget", "The host stopped the comparison at its resource boundary."],
    [
      "interrupted",
      "Work stopped early. Reconcile partial use and outstanding charges with the host.",
    ],
    ["unconfirmed", "The host could not confirm current eligibility at capture."],
  ]);
  function reference(ref) {
    const link =
      !applicationCopy && /^live-[a-f0-9]{32}$/.test(ref.run) && /^[a-f0-9]{64}$/.test(ref.revision)
        ? go(
            urlFor(ref.run) + "?revision=" + ref.revision,
            "Original recommendation",
            "back",
            "link",
          )
        : "";
    return card(
      "Source record",
      "layers",
      `<p>${applicationCopy ? "Use the original workspace to check the linked comparison." : "Open the original comparison at the revision the host linked."} The publication itself runs no new trial.</p>
      ${link}${dl(
        [
          ["Run", ref.run],
          ["Revision", ref.revision],
          ["Host decision", ref.decision_root],
          ["Original result", ref.result_root],
        ],
        "compact",
      )}`,
    );
  }
  function label(x) {
    if (x.kind === "baseline") return "Baseline";
    if (x.original_control != null) return "Original control " + num(x.original_control);
    return (
      (x.kind === "function" ? "Added function" : "Added setting") + " · " + control(x.control)
    );
  }
  function read(r) {
    const plan = r.events.find((e) => e.source === source && e.evidence?.followup_source);
    if (!plan) return null;
    const referenceData = plan.evidence.followup_source;
    const ref = reference(referenceData);
    const d = r.outcome?.source === source ? r.outcome.evidence?.decision : null;
    if (!d)
      return {
        main: ref,
        side: card(
          "Publication",
          "activity",
          "<p>Only the source and previously disclosed pages are available at this step. No overall judgment has been published here.</p>",
          open(plan),
        ),
        caution: "The host retains authority. The linked trial has a separate account.",
        measure: card(
          "Published observations",
          "chart",
          rows(r.events.filter((e) => e.source === source).map((e) => itemFor(e))),
        ),
        cost: card(
          "Account status",
          "coin",
          "<p>The host’s final account is unavailable at this step.</p>",
        ),
      };
    if (
      d.workflow !== "followup" ||
      d.schema !== "librsi.tuning-followup/v1" ||
      d.source_run !== referenceData.run ||
      d.source_revision !== referenceData.revision ||
      d.source_root !== referenceData.result_root ||
      d.decision_root !== referenceData.decision_root ||
      !d.forecast ||
      !d.original ||
      !d.followup
    )
      return null;
    const { original, followup: f, account: a, forecast, comparison_count: total } = d;
    const pages = r.events
      .filter((e) => e.source === source)
      .map((e) => e.evidence?.followup_page)
      .filter((p) => p && p.root === d.root);
    const { entries: checks, partial: incomplete } = complete(d.comparisons, total, pages);
    const limiting = a?.worst;
    const tight =
      limiting && checks.find((x) => x.control === limiting.control && x.panel === limiting.panel);
    const initial = original.worst;
    const gates = card(
      "How the evidence changed",
      "trend",
      rows([
        line(
          "Selection estimate",
          "Operation " +
            num(forecast.ordinal) +
            " · " +
            count(forecast.future_uses, "forecast use") +
            " · estimated next cost " +
            num(forecast.next_cost),
          `<b>${signed(forecast.expected_net)} ${unit(forecast.unit)}</b>`,
        ),
        line(
          "Original lower bound",
          initial
            ? panel(initial) + " · " + count(initial.uses, "assumed use")
            : "No earlier priced panel",
          `<b>${initial ? signed(initial.net_lower) : "Unknown"}</b>`,
        ),
        line(
          "Later lower bound",
          tight
            ? "Panel " +
                num(tight.panel) +
                " · " +
                label(tight) +
                " · " +
                count(f.uses, "assumed use")
            : "No final host account",
          `<b>${signed(limiting?.lower)}</b>`,
        ),
      ]) +
        (tight
          ? `<p>Against ${esc(label(tight).toLowerCase())}, the challenger changed ${unit(original.primary)} from ${num(tight.baseline)} to ${num(tight.candidate)} across ${count(tight.n, "group")}. ${a.first_passing_use != null ? "This comparison first clears the net requirement at " + count(a.first_passing_use, "use") + "." : "No passing volume was reported for this comparison."}</p>`
          : "") +
        "<small>Ranking uses a forecast. Each later bound depends on its own comparator, volume and host prices. A difference between these figures cannot establish realized impact.</small>",
    );
    const usage = card(
      "Inclusive cost at host rates",
      "coin",
      `<p>Read from top to bottom. Each total already includes the applicable earlier costs. No calls were made to repeat a measurement here.</p>` +
        dl(
          [
            ["Original trial", original.total_cost ?? "No priced panel"],
            ["Prior adjustment in plan", f.extra_cost],
            ["Carried cost", f.prior_cost],
            ["Additional trial cost", f.additional_cost],
            ["Subtotal", f.total_cost],
            ["Added fixed cost", a?.extra_cost],
            ["Added elapsed cost", a?.extra_elapsed_cost],
            ["Final total", a ? num(a.total_cost) : "No final account"],
            ["Price per compute unit", f.compute_unit_cost],
            ["Price per second", f.cost_per_second],
            ["Setup", f.setup_cost],
            ["Value per unit", f.value_per_unit],
            ["Base cost per use", f.per_use_cost],
            ["Extra per use", a?.extra_per_use_cost],
            ["Minimum net", f.minimum_net],
            ["Charged seconds", a?.charged_seconds],
            ["Inclusive clock (s)", a?.followup_seconds],
          ],
          "compact",
        ) +
        sub("Original ledger", meters(original.usage)) +
        sub(d.censored ? "Partial or unconfirmed usage" : "Later ledger", meters(f.usage)) +
        `<small>The supervisor’s publication usage excludes both historical ledgers. Per-use charges enter the net projection at the stated volume.</small>`,
    );
    const authority = card(
      "Evidence and authority",
      "shield",
      sub(cap(d.reason), why.get(d.reason) || "Check the host record.") +
        dl(
          [
            ["Host capture", cap(d.state)],
            ["Freshness", cap(d.freshness)],
            ["Verification", cap(d.verification)],
            ["Partial comparison", state(d.censored)],
            ["Native result", state(f.accepted)],
            ["After host charges", state(a?.accepted)],
            ["Deployment authorized", state(d.deployment_authorized)],
            ["Realized impact", state(d.realized_impact)],
          ],
          "compact",
        ) +
        `<small>${d.verification === "recomputed" ? "The host recomputed the comparison from retained evidence." : "Recomputation from retained measurements is unavailable."} Authority may have changed since capture.</small>`,
    );
    const history = card(
      "How the recommendation was checked",
      "activity",
      dl(
        [
          ["Advice mode", state(d.mode)],
          ["Planned requests", f.requests],
          ["Sampling groups", f.groups],
          ["Repeated checks", f.repeats],
          ["Regression cases", f.regression_cases],
          ["Call ceiling", f.maximum_calls],
          ["Advice lookups", state(f.lookups)],
          ["Lookup time (ns)", state(f.advice_ns)],
          ["Comparisons", total],
        ],
        "compact",
      ) +
        `<small>Lookups and call limits describe the host’s comparison. Assumed volume belongs to the projection.</small>`,
      open(plan, "Source"),
    );
    const comparisons = card(
      "Later comparisons",
      "chart",
      (incomplete ? partial(checks.length, total) : "") +
        (checks.length
          ? `<p>Each pair compares the challenger to one registered control. Positive gain favors the challenger. ${a ? "Net includes the host’s final charges." : "Only the native projection is available. Additional costs are unconfirmed."}</p>` +
            trace.table(
              "comparison",
              checks,
              (x) =>
                comparison(
                  x,
                  original,
                  "Panel " + num(x.panel) + " · " + label(x),
                  x.priced || x.projection,
                  x.priced ? "After host charges" : "Native only",
                ),
              rows,
              tight,
            )
          : "<p>No completed paired comparison was recorded.</p>"),
      a ? tagDecision(a.accepted, "Gates passed", "Gates held") : tag("Unconfirmed"),
    );
    const roots = card(
      "Host references",
      "layers",
      dl(
        [
          ["Original summary", d.summary_root],
          ["Original plan", d.source_plan],
          ["Original projection", d.original_root],
          ["Later plan", d.plan_root],
          ["Later report", d.report_root],
          ["Final account", d.account_root],
          ["Publication", d.root],
        ],
        "compact",
      ),
    );
    return {
      facts:
        fact("Host evidence", cap(d.reason), cap(d.freshness)) +
        fact(
          "Later advice",
          Number.isFinite(f.lookups) ? count(f.lookups, "lookup") : "Unreported",
          count(f.requests, "planned request"),
        ) +
        fact("Inclusive cost", a ? num(a.total_cost) : "Unconfirmed", "At host rates") +
        fact(
          "Lowest net bound",
          signed(limiting?.lower),
          a ? count(f.uses, "assumed use") : "No final account",
        ),
      caution:
        "This is a historical check. No deployment was authorized. Realized impact is unknown.",
      main: gates + history,
      side: authority + ref,
      showFacts: false,
      measure: `<div class="traceSplit"><div class="stack loose">${comparisons}</div><div class="stack loose">${usage}${roots}</div></div>`,
      cost: usage + roots,
    };
  }
  const itemFor = (e) => trace.item(e, e.title, e.detail);
  return { read };
})();
