/* Host-selected intelligence. Preserve the recorded order and never infer a
 * price, an approval or a new decision from rounded values in a snapshot.
 */
"use strict";

const intelligenceView = (() => {
  const kinds = {
    local: "Local reasoning",
    model: "Model",
    computation: "Computation",
    knowledge: "Retrieved knowledge",
    license: "Licensed knowledge",
    advice: "External advice",
    research: "Delegated research",
    experiment: "Local experiment",
    combined: "Combined sources",
  };
  const reasons = {
    expected_net_benefit: "The host ranked eligible options by expected net benefit.",
    no_eligible_offer: "No option met the host’s constraints.",
    low_value: "No eligible option cleared the required return.",
    insufficient_information: "The host lacked a sufficient value estimate.",
    learned: "An approved research policy advised this choice.",
    learned_stop: "The research policy recommended stopping.",
  };
  const exclusions = {
    "cap:dollars": "Over budget",
    "cap:delay": "Exceeds time limit",
    restricted: "Owner or route restriction",
    low_value: "Insufficient return",
    insufficient_information: "Missing estimate",
  };
  const verdicts = {
    supported: "The encoded conditions hold for these inputs. Value still needs a local check.",
    refuted: "The local observations contradict a requirement.",
    out_of_scope: "The claim does not apply to this situation.",
    unresolved: "Some premises or their meaning still need review.",
    stale: "The evidence needs a freshness check.",
    conflict: "The observations disagree.",
    forecast: "The claim depends on a forecast.",
  };
  const known = (e) => {
    const d = e.evidence;
    return (
      e.kind === "decision" &&
      e.source === "librsi.intelligence" &&
      d?.schema === "librsi.intelligence-review/v1" &&
      typeof d.panel === "string" &&
      typeof d.selection_root === "string" &&
      Object.hasOwn(reasons, d.reason) &&
      typeof d.policy?.changed === "boolean" &&
      typeof d.policy.status === "string" &&
      Number.isInteger(d.eligible) &&
      d.count >= d.eligible &&
      d.exclusions &&
      typeof d.exclusions === "object" &&
      Array.isArray(d.options) &&
      d.options.every(
        (a) =>
          a &&
          Object.hasOwn(kinds, a.kind) &&
          Array.isArray(a.reasons) &&
          a.reasons.every((r) => Object.hasOwn(exclusions, r)) &&
          (a.rank === null || Number.isInteger(a.rank)),
      ) &&
      [d.choice, d.default].every(
        (rank) => rank === null || d.options.some((a) => a.rank === rank),
      ) &&
      (!d.consultation ||
        (typeof d.consultation.stage === "string" &&
          typeof d.consultation.used === "boolean" &&
          typeof d.consultation.dispatched === "boolean")) &&
      (!d.review || Object.hasOwn(verdicts, d.review.verdict)) &&
      (!d.assessment || typeof d.assessment.measured === "boolean") &&
      e.disposition ===
        (d.assessment?.disposition ??
          d.review?.verdict ??
          d.consultation?.status ??
          (d.choice ? "selected" : "stopped"))
    );
  };
  const option = (d, rank = d.choice) =>
    rank == null ? null : d.options.find((a) => a.rank === rank);
  const route = (a) => (a ? kinds[a.kind] : "No action");
  const field = (a, k) => (a.ratios?.[k] ? "≈ " : "") + money(a[k]);
  const projection = (d) => (option(d) ? field(option(d), "net") : money(0));
  const result = (a) => (a.measured ? "Measured net" : "Projected net");
  const basis = (d) =>
    reasons[d.reason] +
    (d.policy.changed
      ? " Without the policy the host would choose " +
        route(option(d, d.default)).toLowerCase() +
        "."
      : "");

  function facts(d) {
    const c = d.consultation,
      r = d.review,
      a = d.assessment;
    return (
      trace.fact(
        "Selected source",
        route(option(d)),
        exact(d.eligible) + " of " + exact(d.count) + " eligible",
      ) +
      trace.fact("Expected net", projection(d), "At selection") +
      (c
        ? trace.fact(
            "Consultation",
            cap(c.status),
            !c.dispatched
              ? "No dispatch"
              : c.actual
                ? money(c.actual.cost_usd) + " reported"
                : "Charge unknown",
          )
        : trace.fact("Consultation", "No receipt", "In this step")) +
      (a
        ? trace.fact(result(a), money(a.net), "Local decision · " + a.disposition)
        : r
          ? trace.fact("Condition check", cap(r.verdict), "Local review")
          : trace.fact("Available", money(d.available), "Before this choice"))
    );
  }
  function row(e) {
    const d = e.evidence,
      c = d.consultation;
    const step = d.assessment
      ? "Local decision"
      : d.review
        ? d.review.previous
          ? "Recheck conditions"
          : "Check conditions"
        : c
          ? cap(c.stage)
          : "Choose a source";
    const signal =
      d.review && !d.assessment
        ? tag(cap(d.review.verdict), d.review.verdict === "supported" ? "violet" : "orange")
        : statusTag(e.disposition);
    return trace.item(e, step, d.panel + " · " + route(option(d)), signal);
  }

  function forecast(d, a) {
    const history = a.history;
    const amounts = ["total", "delay_cost", "benefit", "net"]
      .filter((k) => Array.isArray(a.ratios?.[k]))
      .map((k) => ["Exact " + k.replace("_", " "), a.ratios[k].join("/")]);
    const flags = [
      a.rank != null && a.rank === d.choice && "Selected",
      a.rank != null && a.rank === d.default && d.policy.changed && "Default",
      ...a.reasons.map((k) => exclusions[k]),
    ].filter(Boolean);
    return `<details><summary>${esc((a.rank == null ? "" : "#" + a.rank + " · ") + route(a))} · ${esc(field(a, "net"))} expected net${flags.length ? " · " + esc(flags.join(" · ")) : ""}</summary>
      ${dl(
        [
          ["Estimated benefit", money(a.gross)],
          ["Risk discount", exact(a.risk) + " of upside"],
          ["Uncertainty deduction", money(a.uncertainty)],
          ["Adjusted benefit", field(a, "benefit")],
          ["Acquisition cap", money(a.cost)],
          ["Verification", money(a.verification)],
          ["Implementation", money(a.implementation)],
          ["Total outlay", field(a, "total")],
          ["Expected delay", exact(a.delay) + " s"],
          ["Delay cost", field(a, "delay_cost")],
          ...amounts,
        ],
        "compact",
      )}
      ${
        history
          ? `<h4>Evidence used by the policy</h4>${dl(
              [
                ["Attempts", exact(history.attempts)],
                ["Supporting groups", exact(history.support)],
                ["Failures", exact(history.failures)],
                ["Missing outcomes", exact(history.missing)],
                ["Previous cost", money(history.historical_cost)],
                ["Policy cost estimate", money(history.cost)],
                ["Estimate", money(history.estimate)],
                ["Uncertainty", money(history.uncertainty)],
                ["Policy score", exact(history.score)],
              ],
              "compact",
            )}`
          : ""
      }
      </details>`;
  }
  function receipt(c) {
    if (!c) return "";
    return `<section class="stack tight panelMetric">
      <div class="between"><h3>${esc(cap(c.stage))}</h3>${statusTag(c.status)}</div>
      <p>${!c.dispatched ? "The host made no request." : c.used ? "The host received an answer. Its effect requires a separate test." : "The host did not receive a usable answer."}</p>
      ${dl(
        [
          ["Proposed ceiling", trace.meters(c.maximum)],
          ["Reported usage", trace.meters(c.actual)],
          ["Elapsed", exact(c.elapsed) + " s"],
        ],
        "compact",
      )}
      ${!c.actual ? '<p class="warning">The charge is unknown. Reconcile it before retrying.</p>' : c.covered === false ? '<p class="warning">The recorded debit falls short of the receipt. Reconcile the host account.</p>' : !c.used && c.actual.cost_usd > 0 ? "<small>The source reported a charge even though its answer was withheld.</small>" : ""}
      </section>`;
  }
  function review(r) {
    if (!r) return "";
    const kinds = {
      portable: "Standalone graph",
      attached: "Release-linked graph",
      published: "Published graph",
      scoped: "Scoped claim",
    };
    return `<section class="stack tight panelMetric">
      <div class="between"><h3>${r.previous ? "Recheck conditions" : "Condition check"}</h3>${tag(cap(r.verdict), r.verdict === "supported" ? "violet" : "orange")}</div>
      <p>${esc(verdicts[r.verdict])}</p>
      ${dl(
        [
          ["Representation", obj(kinds, r.kind, "Unknown")],
          ["Conclusions", exact(r.conclusions)],
          r.previous && ["Claims with changed inputs or results", exact(r.changed)],
          r.missing > 0 && ["Missing inputs", exact(r.missing)],
          r.counterexamples > 0 && ["Counterexamples", exact(r.counterexamples)],
          r.conflicts > 0 && ["Conflicts", exact(r.conflicts)],
          r.omissions > 0 && ["Omitted meanings", exact(r.omissions)],
        ],
        "compact",
      )}</section>`;
  }
  function assessment(d) {
    const a = d.assessment;
    if (!a) return "";
    return `<section class="stack tight panelMetric">
      <div class="between"><h3>Local decision</h3>${statusTag(a.disposition)}</div>
      <div class="panelGains">
        <div><small>Expected net</small><b>${esc(projection(d))}</b><span>At selection</span></div>
        <div><small>${result(a)}</small><b>${esc(money(a.net))}</b><span>After total costs</span></div>
      </div>
      ${dl(
        [
          [a.measured ? "Measured benefit" : "Projected benefit", money(a.benefit)],
          ["Total cost", money(a.cost)],
          ["Uncertainty", money(a.uncertainty)],
          ["Comparison", a.comparison_root ? trace.short(a.comparison_root) : "No reference"],
        ],
        "compact",
      )}
      <small>The host owns the decision. Check deployment separately.</small></section>`;
  }
  function panel(e, events) {
    const d = e.evidence;
    const previous =
      d.review?.previous &&
      events.findLast(
        (p) => p.seq < e.seq && known(p) && p.evidence.review?.root === d.review.previous,
      );
    const comparison =
      d.assessment?.comparison_root &&
      events.findLast(
        (p) =>
          p.seq < e.seq &&
          p.evidence.schema === "librsi.paired-comparison/v1" &&
          p.evidence.assessment === d.assessment.comparison_root,
      );
    const counts = Object.entries(exclusions)
      .filter(([k]) => d.exclusions[k])
      .map(([k, v]) => v + " " + exact(d.exclusions[k]));
    return trace.card(
      d.panel,
      "connections",
      `<div class="between"><b>${esc(route(option(d)))}</b>${tag("Expected net " + projection(d), "violet")}</div>
      <p>${esc(basis(d))}</p>
      ${assessment(d)}${trace.open(comparison, "Inspect local comparison")}${review(d.review)}${trace.open(previous, "Inspect previous review")}${receipt(d.consultation)}
      <section class="stack tight panelMetric">
      <h3>Options at selection</h3>
      <small>${esc(exact(d.eligible) + " of " + exact(d.count))} eligible. Stopping has zero expected net.${d.count > d.options.length ? " Showing " + d.options.length + " options." : ""}</small>
      ${counts.length ? `<small>${esc(counts.join(" · "))}. Reasons can overlap.</small>` : ""}
      ${d.options.map((a) => forecast(d, a)).join("")}</section>`,
      trace.open(e, "Inspect choice"),
      "comparisonPanel intelligencePanel",
    );
  }
  function bills(e) {
    const d = e.evidence,
      selected = option(d),
      a = d.assessment;
    return trace.card(
      d.panel + " · Step " + e.seq,
      "coin",
      dl(
        [
          ["Selected source", route(selected)],
          ["Available at selection", money(d.available)],
          ["Planned outlay", selected ? field(selected, "total") : money(0)],
          d.policy.status !== "unconfigured" && [
            "Prior policy training",
            money(d.policy.training_cost),
          ],
          a && ["Host total cost", money(a.cost)],
        ],
        "compact",
      ) +
        receipt(d.consultation) +
        "<small>Each step is a snapshot. Repeated references can describe the same charge. The run totals come from the host.</small>",
      trace.open(e, "Inspect choice"),
    );
  }
  function details(e) {
    if (!known(e)) return "";
    const d = e.evidence,
      c = d.consultation,
      r = d.review,
      a = d.assessment;
    return `<section class="stack panelProof"><h3>Source selection</h3>
      <p>${esc(basis(d))}</p>
      ${dl(
        [
          ["Selected", route(option(d))],
          ["Default", route(option(d, d.default))],
          ["Research policy", cap(d.policy.status)],
          ["Required return", money(d.margin)],
          ["Price per second", money(d.delay_price)],
          ["Time limit", d.max_delay == null ? "No limit stated" : exact(d.max_delay) + " s"],
          ["Selection", d.selection_root],
          ["Consultation", c?.root],
          ["Operation", c?.operation],
          ["Owner grant", c?.grant_root],
          ["Request", c?.request_root],
          ["Answer", c?.answer_root],
          ["Previous review", r?.previous],
          ["Review", r?.root],
          ["Comparison", a?.comparison_root],
          ["Local assessment", a?.root],
        ],
        "compact",
      )}
      ${assessment(d)}${review(r)}${receipt(c)}
      <small>Use verify_intelligence with the host’s retained records to check this projection. Verify the observations separately.</small>
      </section>`;
  }
  function nativeNote(e) {
    const d = e.evidence,
      c = d.intelligence;
    if (d.intelligence_incomplete) return "Consultation incomplete · Reconcile with the host";
    if (c?.schema !== "librsi.intelligence-use/v1") return "";
    const fee = !c.dispatched
      ? "No dispatch"
      : !c.actual || !c.covered
        ? "Charge unresolved"
        : money(c.actual.cost_usd) + " reported";
    return [route(c.kind ? c : null), cap(c.status), fee].join(" · ");
  }
  function nativeDetails(e) {
    const d = e.evidence,
      c = d.intelligence;
    if (c?.schema !== "librsi.intelligence-use/v1") return "";
    return `<section class="stack panelProof"><h3>Intelligence consultation</h3>
      <p>${esc(reasons[c.reason])}</p>
      ${dl(
        [
          ["Selected source", route(c.kind ? c : null)],
          ["Eligible", exact(c.eligible) + " of " + exact(c.count)],
          ["Host validation", d.action_status === "succeeded" ? "Proposal admitted" : "Withheld"],
          [
            c.actual ? "Ledger covers reported usage" : "Full hold retained",
            trace.state(c.covered),
          ],
        ],
        "compact",
      )}
      ${receipt(c)}
      ${dl(
        [
          ["Reasoning request", c.request_root],
          ["Selection", c.selection_root],
          ["Operation", c.operation],
          ["Owner grant", c.grant_root],
          ["Question", c.question_root],
          ["Answer", c.answer_root],
          ["Consultation", c.consultation_root],
          ["Action binding", c.receipt_root],
        ],
        "compact",
      )}
      <small>Use verify_consultation with the original action, request and retained receipt. The local experiment tests the proposal.</small>
      </section>`;
  }
  return { known, facts, row, panel, bills, details, nativeNote, nativeDetails };
})();
